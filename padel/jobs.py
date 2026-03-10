import datetime as dt
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set

from .clients import PadelClient, WhatsAppClient
from .mailer import SMTPMailer
from .models import Reservation
from .parsing import build_poll_options, find_candidate_reservations, normalize_reservation


TARGET_WEEKDAYS = {1, 5, 6}  # Tue, Sat, Sun according to datetime.weekday() (Mon=0)


def fetch_reservations(client: PadelClient) -> List[Reservation]:
    facility_id, user_id = client.discover_context()
    raw = client.get_upcoming_activity(facility_id=facility_id, user_id=user_id)
    candidates = find_candidate_reservations(raw)
    return [normalize_reservation(item) for item in candidates]


def _next_sunday(from_date: dt.date) -> dt.date:
    days_until_sunday = (6 - from_date.weekday()) % 7
    return from_date + dt.timedelta(days=days_until_sunday if days_until_sunday else 7)


def weekly_window(today: Optional[dt.date] = None) -> tuple[dt.date, dt.date]:
    base = today or dt.date.today()
    start = _next_sunday(base)
    end = start + dt.timedelta(days=6)
    return start, end


def reservations_in_window(reservations: Iterable[Reservation], start: dt.date, end: dt.date) -> List[Reservation]:
    return [r for r in reservations if r.date and start <= r.date <= end]


def send_weekly_poll(
    client: PadelClient,
    wa_client: WhatsAppClient,
    group_id: str,
    title: str,
    today: Optional[dt.date] = None,
) -> Dict[str, Any]:
    start, end = weekly_window(today)
    reservations = reservations_in_window(fetch_reservations(client), start, end)
    options = build_poll_options(reservations)
    if not options:
        return {"sent": False, "reason": "No reservations found in weekly window", "start": start.isoformat(), "end": end.isoformat()}

    result = wa_client.send_poll(chat_id=group_id, title=title, options=options)
    return {
        "sent": True,
        "count": len(options),
        "start": start.isoformat(),
        "end": end.isoformat(),
        "message_id": result.get("idMessage"),
    }


def _collect_court_ids(node: Any) -> List[int]:
    out: List[int] = []

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            if "id" in value and isinstance(value.get("id"), int):
                out.append(value["id"])
            if "court_id" in value and isinstance(value.get("court_id"), int):
                out.append(value["court_id"])
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)

    walk(node)
    # preserve order but remove duplicates
    seen: Set[int] = set()
    ordered = []
    for item in out:
        if item not in seen:
            seen.add(item)
            ordered.append(item)
    return ordered


def _target_dates(today: dt.date, days_ahead: int) -> List[dt.date]:
    return [today + dt.timedelta(days=offset) for offset in range(days_ahead + 1)]


def auto_book_targets(
    client: PadelClient,
    start_hour: str,
    end_hour: str,
    days_ahead: int,
    players: Sequence[str],
    invite_email: str,
    mailer: Optional[SMTPMailer],
) -> Dict[str, Any]:
    reservations = fetch_reservations(client)
    existing = {(r.date.isoformat(), r.start, r.end) for r in reservations if r.date}

    facility_id, _ = client.discover_context()
    today = dt.date.today()

    created: List[Dict[str, Any]] = []
    skipped_existing: List[str] = []
    skipped_no_court: List[str] = []

    for day in _target_dates(today, days_ahead):
        if day.weekday() not in TARGET_WEEKDAYS:
            continue

        key = (day.isoformat(), start_hour, end_hour)
        if key in existing:
            skipped_existing.append(day.isoformat())
            continue

        available = client.get_available_courts(
            facility_id=facility_id,
            date=day.isoformat(),
            start_hour=start_hour,
            hour_end=end_hour,
            sport="padel",
            kind="reservation",
        )
        court_ids = _collect_court_ids(available)
        if not court_ids:
            skipped_no_court.append(day.isoformat())
            continue

        users_payload = [{"name": name} for name in players]
        booking_result = client.book_court(
            facility_id=facility_id,
            date=day.isoformat(),
            start_hour=start_hour,
            hour_end=end_hour,
            court_id=court_ids[0],
            number_of_players=len(players) + 1,
            users=users_payload,
            payment_method="at_counter",
            dry_run=False,
        )

        created_item = {
            "date": day.isoformat(),
            "start": start_hour,
            "end": end_hour,
            "court_id": court_ids[0],
            "booking": booking_result,
        }
        created.append(created_item)

        if mailer:
            subject = f"Padel booking invitation: {day.isoformat()} {start_hour}-{end_hour}"
            body = (
                "A new padel reservation was created.\n\n"
                f"Date: {day.isoformat()}\n"
                f"Time: {start_hour}-{end_hour}\n"
                f"Court: {court_ids[0]}\n"
                f"Players: {', '.join(players)}\n"
            )
            mailer.send(invite_email, subject, body)

    return {
        "created_count": len(created),
        "created": created,
        "skipped_existing": skipped_existing,
        "skipped_no_court": skipped_no_court,
    }
