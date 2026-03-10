from dataclasses import dataclass
import datetime as dt
from typing import Optional


@dataclass(frozen=True)
class Reservation:
    date_label: str
    start: str
    end: str
    court: str
    status: str
    date: Optional[dt.date] = None

    def key(self) -> tuple[str, str, str]:
        return (self.date.isoformat() if self.date else self.date_label, self.start, self.end)
