"""Time, always with a zone. Scheduler times are kept as UTC text so they sort correctly."""

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_ZONE = "Asia/Kolkata"


def zone(name=None) -> ZoneInfo:
    """The named time zone, or India's when the name is missing or unknown."""
    try:
        return ZoneInfo(name or DEFAULT_ZONE)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo(DEFAULT_ZONE)


def valid_zone(name: str) -> bool:
    try:
        return bool(name) and bool(ZoneInfo(name))
    except (ZoneInfoNotFoundError, ValueError):
        return False


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def to_utc_text(moment: datetime) -> str:
    """'2026-12-31T02:30:00+00:00': fixed width, so text order is time order."""
    return moment.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def from_text(text: str) -> datetime:
    return datetime.fromisoformat(text)


def local_moment(day: str, hhmm: str, tz: str) -> datetime:
    """The moment a patient's clock shows `hhmm` on `day`."""
    h, m = map(int, hhmm.split(":"))
    return datetime.combine(date.fromisoformat(day), time(h, m), tzinfo=zone(tz))


def local_day(moment: datetime, tz: str) -> str:
    return moment.astimezone(zone(tz)).date().isoformat()


def local_text(moment: datetime, tz: str) -> str:
    """With the patient's real offset, as stored on entries: '2026-12-31T08:00:00+05:30'."""
    return moment.astimezone(zone(tz)).replace(microsecond=0).isoformat()


def hhmm(moment: datetime, tz: str) -> str:
    return moment.astimezone(zone(tz)).strftime("%H:%M")


def day_before(day: str, n: int = 1) -> str:
    return (date.fromisoformat(day) - timedelta(days=n)).isoformat()
