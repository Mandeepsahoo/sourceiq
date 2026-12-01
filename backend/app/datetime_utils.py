import re
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


DEFAULT_BUSINESS_TIMEZONE = "Asia/Kolkata"
DEFAULT_DEADLINE_HOUR = 17
_DATE_ONLY_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _business_timezone(timezone_name: str) -> tzinfo:
    try:
        return ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError as error:
        if timezone_name == DEFAULT_BUSINESS_TIMEZONE:
            return timezone(timedelta(minutes=330), name=DEFAULT_BUSINESS_TIMEZONE)
        raise ValueError(f"Unknown business timezone: {timezone_name}.") from error


def validate_business_timezone(timezone_name: str) -> str:
    _business_timezone(timezone_name)
    return timezone_name


def is_date_only(value: str | date | datetime | None) -> bool:
    if isinstance(value, datetime):
        return False
    if isinstance(value, date):
        return True
    return bool(value and _DATE_ONLY_PATTERN.fullmatch(value.strip()))


def normalize_calendar_date(
    value: str | date | datetime | None,
    timezone_name: str = DEFAULT_BUSINESS_TIMEZONE,
) -> date | None:
    if value is None:
        return None
    business_timezone = _business_timezone(timezone_name)
    if isinstance(value, datetime):
        normalized = value
        if normalized.tzinfo is None or normalized.utcoffset() is None:
            normalized = normalized.replace(tzinfo=business_timezone)
        else:
            normalized = normalized.astimezone(business_timezone)
        return normalized.date()
    if isinstance(value, date):
        return value
    candidate = value.strip()
    if _DATE_ONLY_PATTERN.fullmatch(candidate):
        try:
            return date.fromisoformat(candidate)
        except ValueError as error:
            raise ValueError("Date must use the ISO 8601 YYYY-MM-DD format.") from error
    try:
        parsed = datetime.fromisoformat(candidate.replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError) as error:
        raise ValueError("Date must use the ISO 8601 YYYY-MM-DD format.") from error
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        parsed = parsed.replace(tzinfo=business_timezone)
    else:
        parsed = parsed.astimezone(business_timezone)
    return parsed.date()


def normalize_datetime_utc(
    value: str | date | datetime | None,
    timezone_name: str = DEFAULT_BUSINESS_TIMEZONE,
    date_only_hour: int = DEFAULT_DEADLINE_HOUR,
) -> datetime | None:
    if value is None:
        return None
    if not 0 <= date_only_hour <= 23:
        raise ValueError("Date-only deadline hour must be between 0 and 23.")

    business_timezone = _business_timezone(timezone_name)
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, date):
        parsed = datetime.combine(value, time(hour=date_only_hour))
    elif isinstance(value, str):
        candidate = value.strip()
        if _DATE_ONLY_PATTERN.fullmatch(candidate):
            try:
                date_value = date.fromisoformat(candidate)
            except ValueError as error:
                raise ValueError("Date must use the ISO 8601 YYYY-MM-DD format.") from error
            parsed = datetime.combine(date_value, time(hour=date_only_hour))
        else:
            try:
                parsed = datetime.fromisoformat(candidate.replace("Z", "+00:00"))
            except ValueError as error:
                raise ValueError(
                    "Datetime must use the ISO 8601 date/time format."
                ) from error
    else:
        raise ValueError("Datetime must be an ISO 8601 string, date, datetime, or null.")

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        parsed = parsed.replace(tzinfo=business_timezone)
    return parsed.astimezone(timezone.utc)
