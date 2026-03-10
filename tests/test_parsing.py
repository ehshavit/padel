import datetime as dt

from padel.parsing import build_poll_options, find_candidate_reservations, normalize_reservation


def test_find_candidate_reservations_handles_activity_schema() -> None:
    raw = [
        {
            "reservation_id": "R1",
            "desciption_title": "Tue, Mar 10 Court 3",
            "desciption_body": "09:30 PM - 10:30 PM",
            "type": "Reservation",
        }
    ]
    candidates = find_candidate_reservations(raw)
    assert len(candidates) == 1


def test_normalize_reservation_activity_item() -> None:
    item = {
        "reservation_id": "R1",
        "desciption_title": "Tue, Mar 10 Court 3",
        "desciption_body": "09:30 PM - 10:30 PM",
        "type": "Reservation",
    }
    reservation = normalize_reservation(item)
    assert reservation.date_label == "Tue, Mar 10"
    assert reservation.start == "21:30"
    assert reservation.end == "22:30"
    assert reservation.court == "3"


def test_build_poll_options_uses_12h_format() -> None:
    from padel.models import Reservation

    rows = [
        Reservation(date_label="Tue, Mar 10", start="21:30", end="22:30", court="3", status="Reservation", date=dt.date(2026, 3, 10))
    ]
    options = build_poll_options(rows)
    assert options == ["Tue, Mar 10 09:30 PM - 10:30 PM"]
