"""UTC timestamps and durations stored as integer microseconds."""

from __future__ import annotations

from datetime import UTC, datetime

US = 1_000_000


def parse_time(value: str) -> datetime:
    text = value.strip()
    if not text:
        raise ValueError("empty timestamp")
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def delta_us(start: datetime, end: datetime) -> int:
    d = end - start
    return d.days * 86_400 * US + d.seconds * US + d.microseconds


def fmt_duration(us: int, *, hebrew: bool = False) -> str:
    """Human duration. Milliseconds are kept so adjacent stages still add up."""
    sign = "-" if us < 0 else ""
    us = abs(int(us))
    ms_total, rem = divmod(us, 1000)
    if rem >= 500:
        ms_total += 1
    seconds, ms = divmod(ms_total, 1000)
    minutes, sec = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    days, hours = divmod(hours, 24)
    d, h, m = ("י", "ש", "ד") if hebrew else ("d", "h", "m")
    parts: list[str] = []
    if days:
        parts.append(f"{days}{d}")
    if days or hours:
        parts.append(f"{hours}{h}")
    if days or hours or minutes:
        parts.append(f"{minutes}{m}")
    if ms:
        parts.append(f"{sec}.{ms:03d}s")
    else:
        parts.append(f"{sec}s")
    return sign + " ".join(parts)


def fmt_seconds_exact(us: int) -> str:
    """Decimal seconds with millisecond resolution (input timestamps are ms)."""
    sign = "-" if us < 0 else ""
    us = abs(int(us))
    ms_total, rem = divmod(us, 1000)
    if rem >= 500:
        ms_total += 1
    seconds, ms = divmod(ms_total, 1000)
    return f"{sign}{seconds}.{ms:03d}"
