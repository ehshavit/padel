import datetime as dt

from padel.jobs import reservations_in_window, weekly_window
from padel.models import Reservation


def test_weekly_window_from_saturday_points_to_next_week() -> None:
    start, end = weekly_window(dt.date(2026, 3, 14))  # Saturday
    assert start == dt.date(2026, 3, 15)
    assert end == dt.date(2026, 3, 21)


def test_reservations_in_window_filters_correctly() -> None:
    reservations = [
        Reservation("Sun, Mar 15", "21:30", "22:30", "2", "Reservation", dt.date(2026, 3, 15)),
        Reservation("Tue, Mar 24", "21:30", "22:30", "4", "Reservation", dt.date(2026, 3, 24)),
    ]
    start = dt.date(2026, 3, 15)
    end = dt.date(2026, 3, 21)
    filtered = reservations_in_window(reservations, start, end)
    assert len(filtered) == 1
    assert filtered[0].date == dt.date(2026, 3, 15)
