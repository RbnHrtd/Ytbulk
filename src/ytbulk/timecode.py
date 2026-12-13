import re


def clock(ms: int) -> str:
    minutes, tenths = divmod(round(ms / 100), 600)
    return f"{minutes}:{tenths / 10:04.1f}"


def parse_time(text: str) -> int | None:
    """Milliseconds from "s", "m:ss" or "h:mm:ss" (decimals allowed), else None."""
    match = re.fullmatch(r"(?:(?:(\d+):)?(\d+):)?(\d+(?:[.,]\d+)?)", text.strip())
    if not match:
        return None
    hours, minutes, seconds = match.groups()
    value = float(seconds.replace(",", "."))
    if (minutes and value >= 60) or (hours and int(minutes) >= 60):
        return None
    return round((int(hours or 0) * 3600 + int(minutes or 0) * 60 + value) * 1000)
