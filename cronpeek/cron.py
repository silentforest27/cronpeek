"""Core cron parsing and scheduling logic for cronpeek."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Callable, Optional


MAX_SEARCH_MINUTES = 10 * 366 * 24 * 60

SPECIAL_STRINGS = {
    "@yearly": "0 0 1 1 *",
    "@annually": "0 0 1 1 *",
    "@monthly": "0 0 1 * *",
    "@weekly": "0 0 * * 0",
    "@daily": "0 0 * * *",
    "@midnight": "0 0 * * *",
    "@hourly": "0 * * * *",
}

MONTH_NAMES = {
    "JAN": 1, "JANUARY": 1,
    "FEB": 2, "FEBRUARY": 2,
    "MAR": 3, "MARCH": 3,
    "APR": 4, "APRIL": 4,
    "MAY": 5,
    "JUN": 6, "JUNE": 6,
    "JUL": 7, "JULY": 7,
    "AUG": 8, "AUGUST": 8,
    "SEP": 9, "SEPTEMBER": 9,
    "OCT": 10, "OCTOBER": 10,
    "NOV": 11, "NOVEMBER": 11,
    "DEC": 12, "DECEMBER": 12,
}

DAY_NAMES = {
    "SUN": 0, "SUNDAY": 0,
    "MON": 1, "MONDAY": 1,
    "TUE": 2, "TUESDAY": 2,
    "WED": 3, "WEDNESDAY": 3,
    "THU": 4, "THURSDAY": 4,
    "FRI": 5, "FRIDAY": 5,
    "SAT": 6, "SATURDAY": 6,
}


def _month_max_day(month: int) -> int:
    """Return the last calendar day possible for a month.

    February uses 29 because leap years can contain that day.  Months with
    fewer than 31 days use their usual maximum.  Unknown month values return
    0 so callers can treat them as impossible instead of raising.
    """
    if isinstance(month, bool) or not isinstance(month, int):
        return 0
    if month == 2:
        return 29
    if month in (4, 6, 9, 11):
        return 30
    if month in (1, 3, 5, 7, 8, 10, 12):
        return 31
    return 0


def _is_int(value: object) -> bool:
    """Return whether value is a genuine integer, excluding bools."""
    return isinstance(value, int) and not isinstance(value, bool)


def _parse_decimal_int(text: str) -> int:
    """Parse a non-negative decimal integer without int()'s lenient forms."""
    if (
        not isinstance(text, str)
        or not text
        or not text.isascii()
        or not text.isdigit()
    ):
        raise ValueError(f"invalid integer: {text!r}")
    try:
        return int(text)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid integer: {text!r}") from exc


def _has_possible_days(cron: "Cron") -> bool:
    """Return whether the day constraints can ever match a real date.

    If day-of-month is unrestricted, or day-of-week is restricted, Vixie
    OR semantics make a match possible whenever the month set is non-empty.
    Otherwise, at least one configured day-of-month must fit in at least one
    configured month (February 29 is possible in leap years).
    """
    if not isinstance(cron, Cron):
        raise ValueError("cron must be a Cron instance")
    if not any(_is_int(value) and 0 <= value <= 59 for value in cron.minute.values):
        return False
    if not any(_is_int(value) and 0 <= value <= 23 for value in cron.hour.values):
        return False
    if not any(_is_int(value) and 0 <= value <= 7 for value in cron.day_of_week.values):
        return False
    if not any(_is_int(value) and 1 <= value <= 31 for value in cron.day_of_month.values):
        return False

    valid_months = [
        month
        for month in cron.month.values
        if _is_int(month) and 1 <= month <= 12
    ]
    if not valid_months:
        return False
    if cron.day_of_week.restricted:
        return True
    if not cron.day_of_month.restricted:
        return True
    return any(
        _is_int(day) and 1 <= day <= _month_max_day(month)
        for month in valid_months
        for day in cron.day_of_month.values
    )


class CronField:
    """A parsed cron field."""

    def __init__(self, values, raw, restricted):
        if isinstance(values, (str, bytes, bytearray)):
            raise ValueError("cron field values must be an iterable of integers")
        try:
            value_iterator = iter(values)
        except TypeError:
            raise ValueError("cron field values must be an iterable of integers")

        normalized_values = set()
        try:
            for value in value_iterator:
                if isinstance(value, bool) or not isinstance(value, int):
                    raise ValueError("cron field values must be integers")
                normalized_values.add(value)
        except TypeError as exc:
            raise ValueError("cron field values must be an iterable of integers") from exc
        values = normalized_values

        if not values:
            raise ValueError("cron field values must not be empty")
        if not isinstance(raw, str):
            raise ValueError("cron field raw text must be a string")
        if not isinstance(restricted, bool):
            raise ValueError("restricted must be a boolean")

        self.values = values
        self.raw = raw
        self.restricted = restricted

    def __repr__(self) -> str:
        values = "{" + ", ".join(repr(value) for value in sorted(self.values)) + "}"
        return f"CronField({values}, {self.raw!r}, {self.restricted!r})"

    def __str__(self) -> str:
        return self.raw

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, CronField):
            return NotImplemented
        return (
            self.values == other.values
            and self.raw == other.raw
            and self.restricted == other.restricted
        )

    def __hash__(self) -> int:
        return hash((frozenset(self.values), self.raw, self.restricted))

    def __contains__(self, value: object) -> bool:
        """Return whether value is one of the field's allowed values."""
        return _is_int(value) and value in self.values

    def __iter__(self):
        """Iterate over the field's allowed values in ascending order."""
        return iter(sorted(self.values))

    def __len__(self) -> int:
        """Return the number of allowed values in the field."""
        return len(self.values)


class Cron:
    """A parsed cron expression."""

    def __init__(self, expression: str, fields: list[CronField]):
        if not isinstance(expression, str):
            raise ValueError("cron expression must be a string")
        if not expression.strip():
            raise ValueError("cron expression must not be empty")
        if isinstance(fields, (str, bytes, bytearray)):
            raise ValueError("cron fields must be an iterable of CronField instances")
        try:
            fields = list(fields)
        except TypeError:
            raise ValueError("cron fields must be an iterable of CronField instances")
        if len(fields) != 5:
            raise ValueError("cron must have exactly 5 fields")
        if not all(isinstance(field, CronField) for field in fields):
            raise ValueError("cron fields must be CronField instances")

        self.expression = expression
        self.fields = list(fields)
        self.minute = fields[0]
        self.hour = fields[1]
        self.day_of_month = fields[2]
        self.month = fields[3]
        self.day_of_week = fields[4]

    def __repr__(self) -> str:
        return f"Cron({self.expression!r})"

    def __str__(self) -> str:
        return self.expression

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Cron):
            return NotImplemented
        return (
            self.expression == other.expression
            and self.fields == other.fields
        )

    def __hash__(self) -> int:
        return hash((self.expression, tuple(self.fields)))

    def __iter__(self):
        """Iterate over the cron's five fields."""
        return iter(self.fields)

    def __len__(self) -> int:
        """Return the number of fields in the cron expression."""
        return len(self.fields)

    def __contains__(self, dt: object) -> bool:
        """Return whether dt matches this cron expression."""
        return self.matches(dt)  # type: ignore[arg-type]

    @property
    def possible(self) -> bool:
        """Return whether this expression can ever match a real date."""
        return _has_possible_days(self)

    def matches(self, dt: datetime) -> bool:
        if not isinstance(dt, datetime):
            raise ValueError("dt must be a datetime")
        if dt.minute not in self.minute.values:
            return False
        if dt.hour not in self.hour.values:
            return False
        if dt.month not in self.month.values:
            return False
        if dt.day not in self.day_of_month.values:
            dom_match = False
        else:
            dom_match = True

        # cron uses 0=Sunday..6=Saturday; 7 is also accepted as Sunday.
        cron_dow = (dt.weekday() + 1) % 7
        dow_match = (
            cron_dow in self.day_of_week.values
            or (cron_dow == 0 and 7 in self.day_of_week.values)
        )

        if self.day_of_month.restricted and self.day_of_week.restricted:
            day_ok = dom_match or dow_match
        else:
            day_ok = dom_match and dow_match
        return day_ok

    def _matches(self, dt: datetime) -> bool:
        return self.matches(dt)

    def next(self, start: Optional[datetime] = None, count: int = 5) -> list[datetime]:
        if isinstance(count, bool) or not isinstance(count, int):
            raise ValueError("count must be an integer")
        if start is not None and not isinstance(start, datetime):
            raise ValueError("start must be a datetime")
        if count < 0:
            raise ValueError("count must not be negative")
        if count == 0:
            return []
        if not _has_possible_days(self):
            return []
        if start is None:
            start = datetime.now()

        result: list[datetime] = []
        try:
            candidate = start.replace(second=0, microsecond=0)
        except (OverflowError, ValueError):
            return result
        try:
            if candidate <= start:
                candidate = candidate + timedelta(minutes=1)
        except (OverflowError, ValueError):
            return result

        gap = 0
        while len(result) < count:
            if self._matches(candidate):
                result.append(candidate)
                gap = 0
            try:
                candidate = candidate + timedelta(minutes=1)
            except (OverflowError, ValueError):
                break
            gap += 1
            if gap > MAX_SEARCH_MINUTES:
                break
        return result

    def previous(self, start: Optional[datetime] = None, count: int = 5) -> list[datetime]:
        if isinstance(count, bool) or not isinstance(count, int):
            raise ValueError("count must be an integer")
        if start is not None and not isinstance(start, datetime):
            raise ValueError("start must be a datetime")
        if count < 0:
            raise ValueError("count must not be negative")
        if count == 0:
            return []
        if not _has_possible_days(self):
            return []
        if start is None:
            start = datetime.now()

        result: list[datetime] = []
        try:
            candidate = start.replace(second=0, microsecond=0)
        except (OverflowError, ValueError):
            return result
        try:
            if candidate >= start:
                candidate = candidate - timedelta(minutes=1)
        except (OverflowError, ValueError):
            return result

        gap = 0
        while len(result) < count:
            if self._matches(candidate):
                result.append(candidate)
                gap = 0
            try:
                candidate = candidate - timedelta(minutes=1)
            except (OverflowError, ValueError):
                break
            gap += 1
            if gap > MAX_SEARCH_MINUTES:
                break
        return result

    def between(
        self,
        start: datetime,
        end: datetime,
        inclusive: bool = True,
    ) -> list[datetime]:
        if not isinstance(start, datetime) or not isinstance(end, datetime):
            raise ValueError("start and end must be datetime instances")
        if start > end:
            raise ValueError("start must not be after end")
        if (start.tzinfo is None) != (end.tzinfo is None):
            raise ValueError("start and end must both be naive or both be aware")
        if not isinstance(inclusive, bool):
            raise ValueError("inclusive must be a boolean")
        if not _has_possible_days(self):
            return []

        result: list[datetime] = []
        try:
            candidate = start.replace(second=0, microsecond=0)
        except (OverflowError, ValueError):
            return result
        try:
            if candidate < start:
                candidate = candidate + timedelta(minutes=1)
        except (OverflowError, ValueError):
            return result
        while candidate <= end:
            if self._matches(candidate):
                if inclusive or candidate < end:
                    result.append(candidate)
            try:
                candidate = candidate + timedelta(minutes=1)
            except (OverflowError, ValueError):
                break
        return result


def _to_number(
    token: str,
    names: Optional[dict[str, int]],
    min_val: int,
    max_val: int,
) -> int:
    if not isinstance(token, str):
        raise ValueError(f"invalid value: {token!r}")
    if isinstance(min_val, bool) or not isinstance(min_val, int):
        raise ValueError("minimum value must be an integer")
    if isinstance(max_val, bool) or not isinstance(max_val, int):
        raise ValueError("maximum value must be an integer")
    if min_val > max_val:
        raise ValueError("invalid field range")
    if names is not None:
        if not isinstance(names, dict):
            raise ValueError("names must be a dictionary")
        for key, value in names.items():
            if not isinstance(key, str):
                raise ValueError("names must use string keys")
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError("names must map to integers")

    token = token.strip()
    if names is not None and token.upper() in names:
        value = names[token.upper()]
    else:
        try:
            value = _parse_decimal_int(token)
        except ValueError:
            raise ValueError(f"invalid value: {token!r}")
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"invalid value: {token!r}")
    if value < min_val or value > max_val:
        raise ValueError(f"value out of range: {value}")
    return value


def _parse_field(
    text: str,
    min_val: int,
    max_val: int,
    names: Optional[dict[str, int]] = None,
    normalize: Optional[Callable[[int], int]] = None,
) -> CronField:
    if not isinstance(text, str):
        raise ValueError("cron field must be a string")
    if isinstance(min_val, bool) or not isinstance(min_val, int):
        raise ValueError("minimum value must be an integer")
    if isinstance(max_val, bool) or not isinstance(max_val, int):
        raise ValueError("maximum value must be an integer")
    if names is not None:
        if not isinstance(names, dict):
            raise ValueError("names must be a dictionary")
        for key, value in names.items():
            if not isinstance(key, str):
                raise ValueError("names must use string keys")
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError("names must map to integers")
    if normalize is not None and not callable(normalize):
        raise ValueError("normalize must be callable")
    if min_val > max_val:
        raise ValueError("invalid field range")
    text = text.strip()
    if not text:
        raise ValueError("empty cron field")

    restricted = text not in ("*", "?")
    values: set[int] = set()

    for part in text.split(","):
        part = part.strip()
        if not part:
            raise ValueError("empty list item in cron field")

        step = 1
        base = part
        if "/" in part:
            base, step_str = part.split("/", 1)
            base = base.strip()
            try:
                step = _parse_decimal_int(step_str.strip())
            except ValueError:
                raise ValueError(f"invalid step: {step_str!r}")
            if step <= 0:
                raise ValueError("step must be positive")

        if base == "*":
            lo, hi = min_val, max_val
        elif base == "?":
            lo, hi = min_val, max_val
        elif "-" in base:
            left, right = base.split("-", 1)
            lo = _to_number(left, names, min_val, max_val)
            hi = _to_number(right, names, min_val, max_val)
            if lo > hi:
                raise ValueError(f"invalid range: {base!r}")
        else:
            value = _to_number(base, names, min_val, max_val)
            if "/" in part and step > 1:
                lo, hi = value, max_val
            else:
                lo = hi = value

        for value in range(lo, hi + 1, step):
            if value < min_val or value > max_val:
                continue
            if normalize is not None:
                value = normalize(value)
                if isinstance(value, bool) or not isinstance(value, int):
                    raise ValueError("normalized cron value must be an integer")
                if value < min_val or value > max_val:
                    raise ValueError(f"normalized value out of range: {value}")
            values.add(value)

    if not values:
        raise ValueError("cron field has no values")
    return CronField(values, text, restricted)


def parse(expression: str) -> Cron:
    if not isinstance(expression, str):
        raise ValueError("cron expression must be a string")
    expr = expression.strip()
    if not expr:
        raise ValueError("empty cron expression")

    lowered = expr.lower()
    if lowered == "@reboot":
        raise ValueError("@reboot is not supported")
    if lowered in SPECIAL_STRINGS:
        expr = SPECIAL_STRINGS[lowered]

    tokens = expr.split()
    if len(tokens) != 5:
        raise ValueError("cron expression must have exactly 5 fields")

    minute = _parse_field(tokens[0], 0, 59)
    hour = _parse_field(tokens[1], 0, 23)
    day_of_month = _parse_field(tokens[2], 1, 31)
    month = _parse_field(tokens[3], 1, 12, MONTH_NAMES)
    day_of_week = _parse_field(
        tokens[4],
        0,
        7,
        DAY_NAMES,
        normalize=lambda value: 0 if value == 7 else value,
    )

    normalized = " ".join(tokens)
    return Cron(normalized, [minute, hour, day_of_month, month, day_of_week])


def validate(expression: str) -> bool:
    if not isinstance(expression, str):
        raise ValueError("cron expression must be a string")
    parse(expression)
    return True


def explain(cron: Cron) -> str:
    if not isinstance(cron, Cron):
        raise ValueError("cron must be a Cron instance")
    names = ["minute", "hour", "day of month", "month", "day of week"]
    lines = [f"expression: {cron.expression}"]
    for name, field in zip(names, cron.fields):
        lines.append(f"{name}: {field.raw}")
    return "\n".join(lines)
