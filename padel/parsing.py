import datetime as dt
import re
from typing import Any, Dict, Iterable, List, Optional

from .models import Reservation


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
    for fmt in ("%H:%M:%S", "%H:%M", "%I:%M %p", "%I:%M%p"):
        try:
            t = dt.datetime.strptime(s, fmt).time()
            return t.strftime("%H:%M")
        except ValueError:
            pass
    return s


def _parse_activity_date(title: str) -> tuple[str, Optional[dt.date]]:
    date_match = re.search(r"^(.+?)\s+Court\s+\d+", title)
    date_str = date_match.group(1).strip() if date_match else title.strip()
    parsed: Optional[dt.date] = None
    try:
        parsed = dt.datetime.strptime(date_str, "%a, %b %d").replace(year=dt.date.today().year).date()
    except ValueError:
        parsed = None
    return date_str, parsed


def normalize_reservation(item: Dict[str, Any]) -> Reservation:
    date_val = str(item.get("date") or item.get("day") or item.get("start_date") or "?")
    start = to_24h_time(item.get("hour_start") or item.get("start_hour") or item.get("start_time"))
    end = to_24h_time(item.get("hour_end") or item.get("end_hour") or item.get("end_time"))

    title = str(item.get("desciption_title") or item.get("description_title") or "")
    body = str(item.get("desciption_body") or item.get("description_body") or "")

    parsed_date: Optional[dt.date] = None
    if (date_val == "?" or "," in date_val) and title:
        date_val, parsed_date = _parse_activity_date(title)

    if (start == "?" or end == "?") and body:
        time_match = re.search(r"(\d{1,2}:\d{2}\s*[AP]M)\s*-\s*(\d{1,2}:\d{2}\s*[AP]M)", body)
        if time_match:
            start = to_24h_time(time_match.group(1))
            end = to_24h_time(time_match.group(2))

    if parsed_date is None and re.match(r"^\d{4}-\d{2}-\d{2}$", date_val):
        parsed_date = dt.date.fromisoformat(date_val)

    court = "?"
    if isinstance(item.get("court"), dict):
        court = str(item["court"].get("name") or item["court"].get("id") or "?")
    elif "court_id" in item:
        court = str(item.get("court_id"))
    elif title:
        court_match = re.search(r"Court\s+(\d+)", title)
        if court_match:
            court = court_match.group(1)

    status = str(item.get("status") or item.get("state") or item.get("reference") or item.get("type") or "")
    return Reservation(date_label=date_val, start=start, end=end, court=court, status=status, date=parsed_date)


def build_poll_options(reservations: Iterable[Reservation]) -> List[str]:
    return [f"{r.date_label} {dt.datetime.strptime(r.start, '%H:%M').strftime('%I:%M %p')} - {dt.datetime.strptime(r.end, '%H:%M').strftime('%I:%M %p')}" for r in reservations]


def print_upcoming_table(reservations: Iterable[Reservation]) -> None:
    rows = list(reservations)
    if not rows:
        print("No upcoming reservations found.")
        return

    print("DATE         START  END    COURT   STATUS")
    print("-" * 48)
    for r in rows:
        print(f"{r.date_label:<12} {r.start:<6} {r.end:<6} {r.court:<7} {r.status}")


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
