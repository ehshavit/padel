import argparse
import base64
import json
import os
import sys
from typing import Any, List

from .clients import DEFAULT_BASE_URL, DEFAULT_CLUB_SLUG, PadelClient, WhatsAppClient, print_wa_groups
from .jobs import auto_book_targets, fetch_reservations, send_weekly_poll
from .mailer import SMTPMailer
from .parsing import build_poll_options, normalize_reservation, print_facilities_table, print_upcoming_table, find_candidate_reservations


def _require_session(client: PadelClient) -> None:
    if not client.load_cookies():
        raise RuntimeError("No saved session found. Run: python padel_cli.py login ...")


def _credentials_from_args(args: argparse.Namespace) -> tuple[str, str]:
    email = (getattr(args, "email", None) or os.environ.get("PADEL_EMAIL") or "").strip()
    password = (getattr(args, "password", None) or os.environ.get("PADEL_PASSWORD") or "").strip()
    return email, password


def _wa_from_args(args: argparse.Namespace) -> tuple[WhatsAppClient, str]:
    instance_id = (getattr(args, "instance_id", None) or os.environ.get("GREENAPI_INSTANCE_ID") or "").strip()
    token = (getattr(args, "token", None) or os.environ.get("GREENAPI_TOKEN") or "").strip()
    group_id = (getattr(args, "group_id", None) or os.environ.get("GREENAPI_GROUP_ID") or "").strip()

    if not instance_id or not token:
        raise RuntimeError(
            "Provide WhatsApp credentials via --instance-id/--token or env vars GREENAPI_INSTANCE_ID/GREENAPI_TOKEN."
        )
    return WhatsAppClient(instance_id=instance_id, token=token), group_id


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Padel booking and automation CLI (PlayByPoint-compatible)")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--club-slug", default=DEFAULT_CLUB_SLUG)

    sub = parser.add_subparsers(dest="command", required=True)

    login = sub.add_parser("login", help="Log in and save session cookies")
    login.add_argument("--email", required=False)
    login.add_argument("--password", required=False)

    clubs = sub.add_parser("clubs", help="List clubs and discover club slugs")
    clubs.add_argument("--query", required=False, help="Filter by club name/city/slug")

    sub.add_parser("upcoming", help="Print upcoming reservations")

    wa_groups = sub.add_parser("wa-groups", help="List WhatsApp groups")
    wa_groups.add_argument("--instance-id", required=False)
    wa_groups.add_argument("--token", required=False)

    wa_poll = sub.add_parser("wa-poll", help="Send upcoming reservations as WhatsApp poll")
    wa_poll.add_argument("--instance-id", required=False)
    wa_poll.add_argument("--token", required=False)
    wa_poll.add_argument("--group-id", required=False)
    wa_poll.add_argument("--title", default="Padel")
    wa_poll.add_argument("--dry-run", action="store_true")

    avail = sub.add_parser("availability", help="Show available courts for a time window")
    avail.add_argument("--date", required=True, help="YYYY-MM-DD")
    avail.add_argument("--start", required=True, help="HH:MM")
    avail.add_argument("--end", required=True, help="HH:MM")
    avail.add_argument("--sport", default="padel")
    avail.add_argument("--kind", default="reservation")

    book = sub.add_parser("book", help="Attempt to book a court")
    book.add_argument("--date", required=True, help="YYYY-MM-DD")
    book.add_argument("--start", required=True, help="HH:MM")
    book.add_argument("--end", required=True, help="HH:MM")
    book.add_argument("--court-id", required=True, type=int)
    book.add_argument("--players", default=4, type=int)
    book.add_argument("--payment-method", default="at_counter")
    book.add_argument("--dry-run", action="store_true")

    export_cookies = sub.add_parser(
        "export-cookies",
        help="Log in and print base64 cookies for PADEL_SESSION_COOKIES GitHub Secret",
    )
    export_cookies.add_argument("--email", required=False)
    export_cookies.add_argument("--password", required=False)

    weekly = sub.add_parser("job-weekly-poll", help="Saturday job: send next week reservations as WhatsApp poll")
    weekly.add_argument("--instance-id", required=False)
    weekly.add_argument("--token", required=False)
    weekly.add_argument("--group-id", required=False)
    weekly.add_argument("--title", default="Padel next week")
    weekly.add_argument("--email", required=False)
    weekly.add_argument("--password", required=False)

    autobook = sub.add_parser("job-auto-book", help="Daily job: auto-book Sun/Tue/Sat 21:30-22:30 for next 2 weeks")
    autobook.add_argument("--email", required=False)
    autobook.add_argument("--password", required=False)
    autobook.add_argument("--days-ahead", type=int, default=14)
    autobook.add_argument("--start", default="21:30")
    autobook.add_argument("--end", default="22:30")
    autobook.add_argument(
        "--players",
        default="Sivan Shavit,Sonia Buchshtab,Dany Buchshtab",
        help="Comma-separated player names",
    )
    autobook.add_argument("--invite-email", default="elik@mrpinv.com")

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    client = PadelClient(base_url=args.base_url, club_slug=args.club_slug)

    try:
        if args.command == "export-cookies":
            email, password = _credentials_from_args(args)
            if not email or not password:
                raise RuntimeError("Provide --email/--password or PADEL_EMAIL/PADEL_PASSWORD env vars.")
            client.login(email=email, password=password)
            client.save_cookies()
            cookies_json = json.dumps(dict(client.session.cookies))
            b64 = base64.b64encode(cookies_json.encode()).decode()
            print(b64)
            print("^ Copy the line above and save it as the GitHub Secret: PADEL_SESSION_COOKIES", file=sys.stderr)
            return 0

        if args.command == "login":
            email, password = _credentials_from_args(args)
            if not email or not password:
                raise RuntimeError("Provide --email/--password or PADEL_EMAIL/PADEL_PASSWORD env vars.")
            client.login(email=email, password=password)
            client.save_cookies()
            print("Login successful. Session saved.")
            return 0

        if args.command == "clubs":
            facilities = client.list_facilities()
            query = (args.query or "").strip().lower()
            if query:
                facilities = [
                    item
                    for item in facilities
                    if query in str(item.get("name", "")).lower()
                    or query in str(item.get("city", "")).lower()
                    or query in str(item.get("book_url", "")).lower()
                ]
            print_facilities_table(facilities)
            return 0

        if args.command == "wa-groups":
            wa_client, _ = _wa_from_args(args)
            print_wa_groups(wa_client.get_groups())
            return 0

        if args.command == "wa-poll":
            wa_client, group_id = _wa_from_args(args)
            if not group_id:
                raise RuntimeError("Provide --group-id or GREENAPI_GROUP_ID.")
            _require_session(client)
            reservations = fetch_reservations(client)
            options = build_poll_options(reservations)
            if not options:
                print("No upcoming reservations to send.")
                return 0
            print(f"Poll title : {args.title}")
            for i, item in enumerate(options, 1):
                print(f"  {i}. {item}")
            if args.dry_run:
                print("\n[dry-run] Poll not sent.")
                return 0
            result = wa_client.send_poll(chat_id=group_id, title=args.title, options=options)
            print(f"Poll sent! id={result.get('idMessage', result)}")
            return 0

        if args.command == "job-weekly-poll":
            wa_client, group_id = _wa_from_args(args)
            if not group_id:
                raise RuntimeError("Provide --group-id or GREENAPI_GROUP_ID.")
            email, password = _credentials_from_args(args)
            client.ensure_authenticated(email=email, password=password)
            result = send_weekly_poll(client=client, wa_client=wa_client, group_id=group_id, title=args.title)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0

        if args.command == "job-auto-book":
            email, password = _credentials_from_args(args)
            client.ensure_authenticated(email=email, password=password)
            players: List[str] = [item.strip() for item in args.players.split(",") if item.strip()]
            mailer = SMTPMailer.from_env()
            result = auto_book_targets(
                client=client,
                start_hour=args.start,
                end_hour=args.end,
                days_ahead=args.days_ahead,
                players=players,
                invite_email=args.invite_email,
                mailer=mailer,
            )
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0

        _require_session(client)
        facility_id, user_id = client.discover_context()

        if args.command == "upcoming":
            raw = client.get_upcoming_activity(facility_id=facility_id, user_id=user_id)
            candidates = find_candidate_reservations(raw)
            reservations = [normalize_reservation(item) for item in candidates]
            print_upcoming_table(reservations)
            return 0

        if args.command == "availability":
            result = client.get_available_courts(
                facility_id=facility_id,
                date=args.date,
                start_hour=args.start,
                hour_end=args.end,
                sport=args.sport,
                kind=args.kind,
            )
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0

        if args.command == "book":
            result = client.book_court(
                facility_id=facility_id,
                date=args.date,
                start_hour=args.start,
                hour_end=args.end,
                court_id=args.court_id,
                number_of_players=args.players,
                payment_method=args.payment_method,
                dry_run=args.dry_run,
            )
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0

        parser.print_help()
        return 1

    except Exception as e:
        response = getattr(e, "response", None)
        if response is not None:
            status = getattr(response, "status_code", "?")
            body = (getattr(response, "text", "") or "")[:500]
            print(f"HTTP error ({status}): {body}", file=sys.stderr)
            return 2
        print(f"Error: {e}", file=sys.stderr)
        return 3
