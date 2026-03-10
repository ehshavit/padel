import argparse
import datetime as dt
import html
import json
import os
import re
import sys
from typing import Any, Dict, Iterable, List, Optional, Tuple

import requests


DEFAULT_BASE_URL = "https://book.padelstore.co.il"
DEFAULT_CLUB_SLUG = "hamacabiahramatgan"
COOKIE_FILE = ".session_cookies.json"


class PadelClient:
    def __init__(self, base_url: str, club_slug: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.club_slug = club_slug
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/123.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        })

    def _url(self, path: str) -> str:
        return f"{self.base_url}{path}"

    def load_cookies(self, path: str = COOKIE_FILE) -> bool:
        if not os.path.exists(path):
            return False
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        self.session.cookies = requests.utils.cookiejar_from_dict(raw)
        return True

    def save_cookies(self, path: str = COOKIE_FILE) -> None:
        raw = requests.utils.dict_from_cookiejar(self.session.cookies)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(raw, f, indent=2)

    def _extract_csrf_token(self, html_text: str) -> str:
        m = re.search(r'name="csrf-token" content="([^"]+)"', html_text)
        if not m:
            raise RuntimeError("Could not find CSRF token on sign-in page.")
        return m.group(1)

    def login(self, email: str, password: str) -> None:
        sign_in_url = self._url("/users/sign_in")
        r = self.session.get(sign_in_url, timeout=30)
        r.raise_for_status()
        csrf = self._extract_csrf_token(r.text)

        payload = {
            "authenticity_token": csrf,
            "user[email]": email,
            "user[password]": password,
            "user[remember_me]": "1",
            "commit": "LOGIN",
        }
        headers = {
            "Referer": sign_in_url,
            "X-CSRF-Token": csrf,
            "Content-Type": "application/x-www-form-urlencoded",
        }

        post = self.session.post(sign_in_url, data=payload, headers=headers, timeout=30)
        post.raise_for_status()

        if "/users/sign_in" in post.url:
            raise RuntimeError("Login failed (still on sign-in page). Check email/password.")

    def discover_context(self) -> Tuple[int, int]:
        r = self.session.get(self._url(f"/book/{self.club_slug}"), timeout=30)
        r.raise_for_status()
        if "/account/verify_account" in r.url:
            raise RuntimeError(
                "Your account requires verification on this host. "
                f"Open {self.base_url}/account/verify_account in a browser, "
                "complete verification, then run login and upcoming again."
            )
        # Some PlayByPoint hosts HTML-escape React props (e.g., &quot;facility_id&quot;).
        # Unescape first so the same regex can parse both formats.
        text = html.unescape(r.text)

        facility_match = re.search(r'"facility_id"\s*:\s*(\d+)', text)
        user_match = re.search(r'"current_user"\s*:\s*\{[^\}]*"id"\s*:\s*(\d+)', text)

        if not facility_match:
            raise RuntimeError("Could not detect facility_id from booking page.")
        facility_id = int(facility_match.group(1))

        if not user_match:
            raise RuntimeError(
                "Could not detect logged-in user id from booking page. Ensure you are logged in."
            )
        user_id = int(user_match.group(1))
        if user_id == 0:
            raise RuntimeError("Session appears unauthenticated (user id = 0).")

        return facility_id, user_id

    def get_upcoming_activity(self, facility_id: int, user_id: int) -> Any:
        params = {"user_id": user_id, "facility_id": facility_id}
        r = self.session.get(self._url("/api/users/activity"), params=params, timeout=30)
        r.raise_for_status()
        return r.json()

    def get_available_courts(
            self,
        facility_id: int,
        date: str,
        start_hour: str,
        hour_end: str,
        sport: str = "padel",
        kind: str = "reservation",
    ) -> Any:
        params = {
            "date": date,
            "start_hour": start_hour,
            "hour_end": hour_end,
            "sport": sport,
            "kind": kind,
        }
        r = self.session.get(
            self._url(f"/api/facilities/{facility_id}/available_courts"),
            params=params,
            timeout=30,
        )
        r.raise_for_status()
        return r.json()

    def list_facilities(self) -> List[Dict[str, Any]]:
        r = self.session.get(self._url("/api/facilities"), timeout=30)
        r.raise_for_status()
        data = r.json()
        if isinstance(data, dict) and isinstance(data.get("facilities"), list):
            return data["facilities"]
        if isinstance(data, list):
            return data
        raise RuntimeError("Unexpected facilities response format.")

    def book_court(
        self,
        facility_id: int,
        date: str,
        start_hour: str,
        hour_end: str,
        court_id: int,
        number_of_players: int,
        payment_method: str = "at_counter",
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        reservation = {
            "date": date,
            "hour_start": start_hour,
            "hour_end": hour_end,
            "number_of_players": number_of_players,
            "kind": "reservation",
            "court_id": court_id,
        }

        candidates = [
            (
                "/api/reservations",
                {"booking": {"reservation": reservation, "users": [], "payment": {"payment_method": payment_method}}},
            ),
            (
                f"/api/facilities/{facility_id}/reservations",
                {"booking": {"reservation": reservation, "users": [], "payment": {"payment_method": payment_method}}},
            ),
            ("/api/reservations", {"reservation": reservation}),
        ]

        if dry_run:
            return {
                "dry_run": True,
                "candidates": [{"url": c[0], "payload": c[1]} for c in candidates],
            }

        errors: List[Dict[str, Any]] = []
        for path, payload in candidates:
            r = self.session.post(
                self._url(path),
                data=json.dumps(payload),
                headers={"Content-Type": "application/json"},
                timeout=30,
            )
            if 200 <= r.status_code < 300:
                try:
                    return {"endpoint": path, "response": r.json()}
                except ValueError:
                    return {"endpoint": path, "response_text": r.text}

            body = r.text
            errors.append(
                {
                    "endpoint": path,
                    "status": r.status_code,
                    "body": body[:350],
                }
            )

        raise RuntimeError(
            "Booking failed on all known endpoints. The club may require a slightly different payload.\n"
            + json.dumps(errors, indent=2)
        )


def find_candidate_reservations(data: Any) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            keys = set(node.keys())
            looks_like_res = bool(
                {"date", "hour_start", "hour_end"}.issubset(keys)
                or "reservation" in keys
                or "court" in keys
                or (
                    "reservation_id" in keys
                    and (
                        "desciption_title" in keys
                        or "description_title" in keys
                        or "desciption_body" in keys
                        or "description_body" in keys
                    )
                )
            )
            if looks_like_res:
                out.append(node)
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(data)
    return out


def to_24h_time(value: Any) -> str:
    if value is None:
        return "?"
    s = str(value)
    try:
        t = dt.datetime.strptime(s, "%H:%M:%S").time()
        return t.strftime("%H:%M")
    except ValueError:
        pass
    try:
        t = dt.datetime.strptime(s, "%H:%M").time()
        return t.strftime("%H:%M")
    except ValueError:
        return s


def print_upcoming_table(items: Iterable[Dict[str, Any]]) -> None:
    rows = []
    for it in items:
        date_val = it.get("date") or it.get("day") or it.get("start_date") or "?"
        start = to_24h_time(it.get("hour_start") or it.get("start_hour") or it.get("start_time"))
        end = to_24h_time(it.get("hour_end") or it.get("end_hour") or it.get("end_time"))

        # PlayByPoint activity items often include reservation text fields instead of structured times.
        title = str(it.get("desciption_title") or it.get("description_title") or "")
        body = str(it.get("desciption_body") or it.get("description_body") or "")

        if date_val == "?" and title:
            date_match = re.search(r"^(.+?)\s+Court\s+\d+", title)
            if date_match:
                date_val = date_match.group(1).strip()
            else:
                date_val = title.strip()

        if (start == "?" or end == "?") and body:
            time_match = re.search(r"(\d{1,2}:\d{2}\s*[AP]M)\s*-\s*(\d{1,2}:\d{2}\s*[AP]M)", body)
            if time_match:
                try:
                    start = dt.datetime.strptime(time_match.group(1).replace(" ", ""), "%I:%M%p").strftime("%H:%M")
                    end = dt.datetime.strptime(time_match.group(2).replace(" ", ""), "%I:%M%p").strftime("%H:%M")
                except ValueError:
                    start = time_match.group(1)
                    end = time_match.group(2)

        court = "?"
        if isinstance(it.get("court"), dict):
            court = str(it["court"].get("name") or it["court"].get("id") or "?")
        elif "court_id" in it:
            court = str(it.get("court_id"))
        elif title:
            court_match = re.search(r"Court\s+(\d+)", title)
            if court_match:
                court = court_match.group(1)

        status = str(it.get("status") or it.get("state") or it.get("reference") or it.get("type") or "")
        rows.append((str(date_val), start, end, court, status))

    if not rows:
        print("No upcoming reservations found.")
        return

    print("DATE         START  END    COURT   STATUS")
    print("-" * 48)
    for r in rows:
        print(f"{r[0]:<12} {r[1]:<6} {r[2]:<6} {r[3]:<7} {r[4]}")


# ---------------------------------------------------------------------------
# WhatsApp integration via green-api.com
# ---------------------------------------------------------------------------

GREEN_API_BASE = "https://api.greenapi.com"


class WhatsAppClient:
    """Thin wrapper around green-api.com REST API for sending WhatsApp polls."""

    def __init__(self, instance_id: str, token: str) -> None:
        self.instance_id = instance_id
        self.token = token

    def _url(self, method: str) -> str:
        return f"{GREEN_API_BASE}/waInstance{self.instance_id}/{method}/{self.token}"

    def get_groups(self) -> List[Dict[str, Any]]:
        r = requests.get(self._url("getChats"), timeout=30)
        r.raise_for_status()
        chats = r.json()
        return [c for c in chats if str(c.get("id", "")).endswith("@g.us")]

    def send_poll(
        self,
        chat_id: str,
        title: str,
        options: List[str],
        multiple_answers: bool = True,
    ) -> Dict[str, Any]:
        if not chat_id.endswith("@g.us"):
            chat_id = f"{chat_id}@g.us"
        payload = {
            "chatId": chat_id,
            "message": title,
            "options": [{"optionName": o} for o in options[:12]],  # WhatsApp max 12
            "multipleAnswers": multiple_answers,
        }
        r = requests.post(
            self._url("sendPoll"),
            json=payload,
            timeout=30,
        )
        r.raise_for_status()
        return r.json()


def _build_poll_options(items: List[Dict[str, Any]]) -> List[str]:
    """Format reservation items as WhatsApp poll option strings."""
    options: List[str] = []
    for it in items:
        title = str(it.get("desciption_title") or it.get("description_title") or "")
        body = str(it.get("desciption_body") or it.get("description_body") or "")

        # Prefer the raw body time (e.g. "09:30 PM - 10:30 PM") as-is
        if title and body:
            date_match = re.search(r"^(.+?)\s+Court\s+\d+", title)
            date_str = date_match.group(1).strip() if date_match else title.strip()
            options.append(f"{date_str} {body}")
        elif title:
            options.append(title)
    return options


def print_wa_groups(groups: List[Dict[str, Any]]) -> None:
    if not groups:
        print("No WhatsApp groups found.")
        return
    print(f"{'ID':<35} NAME")
    print("-" * 70)
    for g in groups:
        gid = str(g.get("id", "")).replace("@g.us", "")
        name = str(g.get("name") or g.get("chatName") or "(unnamed)")
        print(f"{gid:<35} {name}")


def print_facilities_table(items: Iterable[Dict[str, Any]]) -> None:
    rows = []
    for it in items:
        name = str(it.get("name") or "?")
        city = str(it.get("city") or "")
        book_url = str(it.get("book_url") or "")
        slug = ""
        if book_url.startswith("/book/"):
            slug = book_url[len("/book/") :]
        rows.append((name, city, slug))

    if not rows:
        print("No matching clubs found.")
        return

    print("NAME                                 CITY                 CLUB SLUG")
    print("-" * 78)
    for name, city, slug in rows:
        print(f"{name[:35]:<35} {city[:20]:<20} {slug}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Padel booking CLI (PlayByPoint-compatible)")
    p.add_argument("--base-url", default=DEFAULT_BASE_URL)
    p.add_argument("--club-slug", default=DEFAULT_CLUB_SLUG)

    sub = p.add_subparsers(dest="command", required=True)

    login = sub.add_parser("login", help="Log in and save session cookies")
    login.add_argument("--email", required=False)
    login.add_argument("--password", required=False)

    clubs = sub.add_parser("clubs", help="List clubs and discover club slugs")
    clubs.add_argument("--query", required=False, help="Filter by club name/city/slug")

    sub.add_parser("upcoming", help="Print upcoming reservations")

    wa_groups = sub.add_parser("wa-groups", help="List WhatsApp groups to find your group ID")
    wa_groups.add_argument("--instance-id", required=False, help="green-api.com instance ID (or GREENAPI_INSTANCE_ID env var)")
    wa_groups.add_argument("--token", required=False, help="green-api.com API token (or GREENAPI_TOKEN env var)")

    wa_poll = sub.add_parser("wa-poll", help="Send upcoming reservations as a WhatsApp poll")
    wa_poll.add_argument("--group-id", required=False, help="WhatsApp group ID (digits only, or GREENAPI_GROUP_ID env var)")
    wa_poll.add_argument("--instance-id", required=False, help="green-api.com instance ID (or GREENAPI_INSTANCE_ID env var)")
    wa_poll.add_argument("--token", required=False, help="green-api.com API token (or GREENAPI_TOKEN env var)")
    wa_poll.add_argument("--title", default="Padel", help="Poll title (default: Padel)")
    wa_poll.add_argument("--dry-run", action="store_true", help="Print poll options without sending")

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

    return p


def require_session(client: PadelClient) -> None:
    if not client.load_cookies():
        raise RuntimeError("No saved session found. Run: python padel_cli.py login ...")


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    client = PadelClient(base_url=args.base_url, club_slug=args.club_slug)

    try:
        if args.command in ("wa-groups", "wa-poll"):
            instance_id = (getattr(args, "instance_id", None) or os.environ.get("GREENAPI_INSTANCE_ID") or "").strip()
            api_token = (getattr(args, "token", None) or os.environ.get("GREENAPI_TOKEN") or "").strip()
            if not instance_id or not api_token:
                raise RuntimeError(
                    "WhatsApp requires a green-api.com account. "
                    "Provide --instance-id / --token or set "
                    "GREENAPI_INSTANCE_ID / GREENAPI_TOKEN env vars.\n"
                    "Sign up free at https://green-api.com, create an instance, "
                    "and scan the QR code with your WhatsApp."
                )
            wa = WhatsAppClient(instance_id=instance_id, token=api_token)

            if args.command == "wa-groups":
                groups = wa.get_groups()
                print_wa_groups(groups)
                return 0

            # wa-poll: fetch reservations then send
            require_session(client)
            facility_id, user_id = client.discover_context()
            raw = client.get_upcoming_activity(facility_id=facility_id, user_id=user_id)
            candidates = find_candidate_reservations(raw)
            options = _build_poll_options(candidates)
            if not options:
                print("No upcoming reservations to send.")
                return 0

            print(f"Poll title : {args.title}")
            print("Poll options:")
            for i, o in enumerate(options, 1):
                print(f"  {i}. {o}")

            if args.dry_run:
                print("\n[dry-run] Poll not sent.")
                return 0

            group_id = (args.group_id or os.environ.get("GREENAPI_GROUP_ID") or "").strip()
            if not group_id:
                raise RuntimeError(
                    "Provide --group-id or set GREENAPI_GROUP_ID env var. "
                    "Run 'wa-groups' to find your group ID."
                )

            result = wa.send_poll(
                chat_id=group_id,
                title=args.title,
                options=options,
            )
            print(f"\nPoll sent! id={result.get('idMessage', result)}")
            return 0

        if args.command == "clubs":
            facilities = client.list_facilities()
            query = (args.query or "").strip().lower()
            if query:
                facilities = [
                    f
                    for f in facilities
                    if query in str(f.get("name", "")).lower()
                    or query in str(f.get("city", "")).lower()
                    or query in str(f.get("book_url", "")).lower()
                ]
            print_facilities_table(facilities)
            return 0

        if args.command == "login":
            email = args.email or os.environ.get("PADEL_EMAIL")
            password = args.password or os.environ.get("PADEL_PASSWORD")
            if not email or not password:
                raise RuntimeError("Provide --email/--password or PADEL_EMAIL/PADEL_PASSWORD env vars.")
            client.login(email=email, password=password)
            client.save_cookies()
            print("Login successful. Session saved.")
            return 0

        require_session(client)
        facility_id, user_id = client.discover_context()

        if args.command == "upcoming":
            raw = client.get_upcoming_activity(facility_id=facility_id, user_id=user_id)
            candidates = find_candidate_reservations(raw)
            print_upcoming_table(candidates)
            return 0

        if args.command == "availability":
            res = client.get_available_courts(
                facility_id=facility_id,
                date=args.date,
                start_hour=args.start,
                hour_end=args.end,
                sport=args.sport,
                kind=args.kind,
            )
            print(json.dumps(res, indent=2, ensure_ascii=False))
            return 0

        if args.command == "book":
            res = client.book_court(
                facility_id=facility_id,
                date=args.date,
                start_hour=args.start,
                hour_end=args.end,
                court_id=args.court_id,
                number_of_players=args.players,
                payment_method=args.payment_method,
                dry_run=args.dry_run,
            )
            print(json.dumps(res, indent=2, ensure_ascii=False))
            return 0

        parser.print_help()
        return 1

    except requests.HTTPError as e:
        status = e.response.status_code if e.response is not None else "?"
        body = e.response.text[:500] if e.response is not None else str(e)
        print(f"HTTP error ({status}): {body}", file=sys.stderr)
        return 2
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
