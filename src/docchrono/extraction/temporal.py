from __future__ import annotations

import bisect
import calendar
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import dateparser

from docchrono.domain import Document, TemporalExpression, TemporalPrecision
from docchrono.extraction.contracts import TemporalCandidate

_MONTH = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
)
_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_WEEKDAY = "|".join(_WEEKDAYS)
_DAY = (
    rf"(?:\d{{4}}-\d{{2}}-\d{{2}}|{_MONTH}[ \t]+\d{{1,2}}(?:st|nd|rd|th)?,?[ \t]+\d{{4}}|"
    rf"\d{{1,2}}(?:st|nd|rd|th)?[ \t]+{_MONTH},?[ \t]+\d{{4}})"
)
_NUMBERS = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
_RELATIVE_PERIOD = re.compile(rf"\b(last|next|this)[ \t]+({_WEEKDAY}|week|month|year)\b", re.I)
_RELATIVE_DURATION = re.compile(
    rf"\b({'|'.join(_NUMBERS)}|\d+)[ \t]+(day|week|month|year)s?[ \t]+(ago|later|before|after)\b",
    re.I,
)
_OFFSET = r"(?:[Zz]|[+-]\d{2}:?\d{2}|(?-i:[A-Z]{2,5}))"
_CLOCK = r"\d{1,2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?"
_CLOCK_ZONE = re.compile(rf"(?<=\d)[ \t]*(?P<offset>{_OFFSET})$")
_ISO_INSTANT = re.compile(rf"\b\d{{4}}-\d{{2}}-\d{{2}}[T ]{_CLOCK}(?:[ \t]*{_OFFSET})?\b")
_RFC_INSTANT = re.compile(
    rf"\b(?:(?:{_WEEKDAY}|Mon|Tue|Wed|Thu|Fri|Sat|Sun),?[ \t]+)?"
    rf"\d{{1,2}}[ \t]+{_MONTH}[ \t]+\d{{4}}[ \t]+{_CLOCK}(?:[ \t]*{_OFFSET})?\b",
    re.I,
)
_DOCUMENT_DATE = re.compile(r"^[ \t]*(?:document[ \t]+)?(?:date|dated)[ \t]*:[ \t]*$", re.I)
_FORWARDED = re.compile(
    r"^[ \t]*(?:[- ]*(?:begin forwarded message|forwarded message|original message)[ \t:-]*"
    r"|on .+ wrote:[ \t]*)$",
    re.I,
)
_QUOTED = re.compile(r"^[ \t]*(?:>|(?:from|to|cc|bcc|sent|subject)[ \t]*:)", re.I)
_PASTED_HEADER = r"[ \t]*(?:from|to|cc|bcc|date|sent|subject)[ \t]*:[^\n]*"
_PASTED_HEADERS = re.compile(rf"^{_PASTED_HEADER}(?:\n{_PASTED_HEADER})+", re.I | re.M)

# Candidate detection is intentionally finite. dateparser never scans arbitrary
# document text; it only normalizes spans accepted by one of these patterns.
_TEMPORAL_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "range",
        re.compile(
            rf"\b{_DAY}[ \t]+(?:to|through|until|\u2013|\u2014)[ \t]+{_DAY}\b",
            re.IGNORECASE,
        ),
    ),
    ("instant", _ISO_INSTANT),
    ("instant", _RFC_INSTANT),
    (
        "ordering_constraint",
        re.compile(rf"\b(?:before|after)[ \t]+(?:{_DAY}|{_MONTH}[ \t]+\d{{4}})\b", re.I),
    ),
    ("day", re.compile(rf"\b{_DAY}\b", re.I)),
    ("month", re.compile(rf"\b{_MONTH}[ \t]+\d{{4}}\b", re.I)),
    ("relative", re.compile(r"\b(?:today|yesterday|tomorrow)\b", re.IGNORECASE)),
    ("relative", _RELATIVE_PERIOD),
    ("relative", _RELATIVE_DURATION),
    (
        "missing_event_anchor",
        re.compile(
            r"\b(?:before|after)[ \t]+(?:the[ \t]+)?(?:approval|payment|filing|signature)\b", re.I
        ),
    ),
    (
        "ambiguous_numeric_date",
        re.compile(
            r"(?<![\w#/-])(?:\d{1,2}/\d{1,2}(?:/\d{2,4})?|\d{1,2}[.-]\d{1,2}[.-]\d{2,4})"
            r"(?![\w/-])"
        ),
    ),
    ("missing_year", re.compile(rf"\b{_MONTH}[ \t]+\d{{1,2}}(?:st|nd|rd|th)?\b", re.I)),
    ("missing_year", re.compile(rf"\b(?:(?<=during )|(?<=in )){_MONTH}\b", re.I)),
    ("year", re.compile(r"(?<![\w#\-/])(?:19|20)\d{2}(?![\w\-/])")),
)

_DETERMINISTIC_PARSE_BASE = datetime(2000, 1, 1)


def normalized_field_ranges(document: Document, field: str) -> tuple[tuple[int, int], ...]:
    mapping = document.normalized_to_raw
    return tuple(
        (
            bisect.bisect_left(mapping, segment.raw_start),
            bisect.bisect_left(mapping, segment.raw_end),
        )
        for segment in document.segments
        if segment.kind == "field" and segment.field == field
    )


def source_text_ranges(document: Document) -> tuple[tuple[int, int], ...]:
    text = document.normalized_text
    bodies = (
        normalized_field_ranges(document, "body")
        if document.media_type == "message/rfc822" or "headers" in document.metadata
        else ((0, len(text)),)
    )
    ranges: list[tuple[int, int]] = []
    for start, end in bodies:
        if copied_headers := _PASTED_HEADERS.search(text, start, end):
            end = copied_headers.start()
        for line in text[start:end].splitlines(keepends=True):
            content = line.rstrip()
            if _FORWARDED.fullmatch(content):
                break
            if content.strip() and not _QUOTED.match(content):
                ranges.append((start, start + len(content)))
            start += len(line)
    return tuple(ranges)


@dataclass(frozen=True, slots=True)
class _Anchor:
    day: date
    source: str
    text: str
    raw_span: tuple[int, int] | None = None


class TemporalNormalizer:
    name = "docchrono.temporal"
    version = "2"

    def find(
        self, document: Document, *, default_timezone: str | None = None
    ) -> tuple[TemporalCandidate, ...]:
        candidates: list[tuple[int, int, str]] = []
        for kind, pattern in _TEMPORAL_PATTERNS:
            for match in pattern.finditer(document.normalized_text):
                candidates.append((match.start(), match.end(), kind))

        date_fields = normalized_field_ranges(document, "date")
        source_ranges = source_text_ranges(document)
        anchor = self._reference_date(document, date_fields)
        text = document.normalized_text
        results: list[TemporalCandidate] = []
        last_end = 0
        for start, end, kind in sorted(
            candidates, key=lambda item: (item[0], -(item[1] - item[0]))
        ):
            if start < last_end:
                continue
            last_end = end
            raw_start, raw_end = document.normalized_to_raw[start], document.normalized_to_raw[end]
            original = document.raw_text[raw_start:raw_end]
            index = bisect.bisect_right(source_ranges, (start, len(text) + 1)) - 1
            direct = index >= 0 and end <= source_ranges[index][1]
            expression = self._normalize(
                original,
                kind=kind,
                anchor=anchor if direct else None,
                default_timezone=default_timezone,
            )
            line_start = text.rfind("\n", 0, start) + 1
            if any(left <= start and end <= right for left, right in date_fields) or (
                direct and _DOCUMENT_DATE.fullmatch(text[line_start:start])
            ):
                expression = expression.model_copy(update={"time_role": "DOCUMENT"})
            score = 0.98 if expression.resolved and kind != "year" else 0.92
            if not expression.resolved:
                score = 0.65
            results.append(
                TemporalCandidate(
                    normalized_start=start,
                    normalized_end=end,
                    expression=expression,
                    score=score,
                )
            )
        return tuple(results)

    def _normalize(
        self,
        original: str,
        *,
        kind: str,
        anchor: _Anchor | None,
        default_timezone: str | None,
    ) -> TemporalExpression:
        if kind == "relative":
            duration = _RELATIVE_DURATION.fullmatch(original)
            if duration and duration[3].casefold() != "ago":
                return self._unresolved(original, "missing_event_anchor", relative=True)
            if anchor is None:
                return self._unresolved(original, "missing_document_anchor", relative=True)
            try:
                start, end, precision = self._relative_bounds(original, anchor.day)
            except (OverflowError, ValueError):
                return self._unresolved(original, "date_out_of_range", relative=True)
            return TemporalExpression(
                original_text=original,
                start=start.isoformat(),
                end=end.isoformat(),
                precision=precision,
                is_relative=True,
                resolved=True,
                anchor_source=anchor.source,
                anchor_text=anchor.text,
                anchor_raw_span=anchor.raw_span,
            )

        if kind == "range":
            parts = re.split(
                r"\s+(?:to|through|until|\u2013|\u2014)\s+",
                original,
                maxsplit=1,
                flags=re.I,
            )
            if len(parts) == 2:
                left, right = (self._parse(part) for part in parts)
                if left is not None and right is not None and left <= right:
                    return TemporalExpression(
                        original_text=original,
                        start=left.date().isoformat(),
                        end=right.date().isoformat(),
                        precision=TemporalPrecision.RANGE,
                        resolved=True,
                    )
            return self._unresolved(original, "invalid_date_range")

        if kind == "instant":
            offset_match = _CLOCK_ZONE.search(original)
            source_offset = offset_match["offset"] if offset_match else None
            local = original[: offset_match.start()] if offset_match else original
            parsed = self._parse(local)
            if parsed is None:
                return self._unresolved(original, "invalid_calendar_date", offset=source_offset)
            zoned, reason = self._apply_timezone(parsed, source_offset, default_timezone)
            if zoned is None:
                return self._unresolved(original, reason, offset=source_offset)
            return TemporalExpression(
                original_text=original,
                start=zoned.isoformat(),
                end=zoned.isoformat(),
                precision=TemporalPrecision.INSTANT,
                timezone=default_timezone if source_offset is None else zoned.tzname(),
                source_offset=source_offset,
                resolved=True,
            )
        if kind not in {"day", "month", "year"}:
            return self._unresolved(
                original, kind, relative=kind in {"missing_event_anchor", "ordering_constraint"}
            )
        parsed = self._parse(original, strict=kind == "day")
        if parsed is None:
            return self._unresolved(original, "invalid_calendar_date")

        precision = {
            "day": TemporalPrecision.DAY,
            "month": TemporalPrecision.MONTH,
            "year": TemporalPrecision.YEAR,
        }[kind]
        start, end = self.calendar_bounds(parsed.date(), precision)
        return TemporalExpression(
            original_text=original,
            start=start,
            end=end,
            precision=precision,
            resolved=True,
        )

    @staticmethod
    def _unresolved(
        text: str, reason: str, *, relative: bool = False, offset: str | None = None
    ) -> TemporalExpression:
        return TemporalExpression(
            original_text=text, is_relative=relative, unresolved_reason=reason, source_offset=offset
        )

    @staticmethod
    def _parse(text: str, *, strict: bool = True) -> datetime | None:
        if re.match(r"^\d{4}-\d{2}-\d{2}(?:[T ]|$)", text):
            try:
                return datetime.fromisoformat(text)
            except ValueError:
                return None
        settings: dict[str, Any] = {
            "DATE_ORDER": "MDY",
            "PREFER_DAY_OF_MONTH": "first",
            "RELATIVE_BASE": _DETERMINISTIC_PARSE_BASE,
            "STRICT_PARSING": strict,
        }
        return dateparser.parse(text, languages=["en"], settings=settings)

    @classmethod
    def _reference_date(
        cls, document: Document, date_fields: tuple[tuple[int, int], ...]
    ) -> _Anchor | None:
        for key in ("reference_datetime", "document_datetime"):
            value = document.metadata.get(key)
            if isinstance(value, datetime | date):
                value = value.isoformat()
            if isinstance(value, str):
                parsed = cls._anchor_day(value)
                if parsed is not None:
                    return _Anchor(parsed, key, value)
        if len(date_fields) != 1:
            return None
        start, end = date_fields[0]
        raw_start, raw_end = document.normalized_to_raw[start], document.normalized_to_raw[end]
        original = document.raw_text[raw_start:raw_end]
        day = cls._anchor_day(original)
        return _Anchor(day, "headers.date", original, (raw_start, raw_end)) if day else None

    @classmethod
    def _anchor_day(cls, original: str) -> date | None:
        value = original.strip()
        offset = _CLOCK_ZONE.search(value)
        if any(pattern.fullmatch(value) for pattern in (_ISO_INSTANT, _RFC_INSTANT)):
            value = value[: offset.start()] if offset else value
        elif not re.fullmatch(_DAY, value, re.I):
            return None
        parsed = cls._parse(value)
        return parsed.date() if parsed is not None else None

    @staticmethod
    def _apply_timezone(
        value: datetime, offset: str | None, default_timezone: str | None
    ) -> tuple[datetime | None, str]:
        if offset in {"Z", "z", "UTC", "GMT", "+00:00", "+0000"}:
            return value.replace(tzinfo=UTC), ""
        if offset in {"-00:00", "-0000"}:
            return None, "unknown_source_offset"
        if offset:
            if offset[0] not in "+-":
                return None, "ambiguous_timezone"
            compact = offset.replace(":", "")
            hours, minutes = int(compact[1:3]), int(compact[3:])
            if hours > 23 or minutes > 59:
                return None, "invalid_source_offset"
            delta = timedelta(hours=hours, minutes=minutes)
            return value.replace(tzinfo=timezone(delta if compact[0] == "+" else -delta)), ""
        if not default_timezone:
            return None, "missing_timezone"
        try:
            zoned = value.replace(tzinfo=ZoneInfo(default_timezone))
        except (ValueError, ZoneInfoNotFoundError):
            return None, "unknown_configured_timezone"
        if zoned.utcoffset() != zoned.replace(fold=1).utcoffset():
            return None, "ambiguous_local_time"
        return zoned, ""

    @classmethod
    def _relative_bounds(cls, text: str, anchor: date) -> tuple[date, date, TemporalPrecision]:
        text = text.casefold()
        if duration := _RELATIVE_DURATION.fullmatch(text):
            number, unit, _ = duration.groups()
            count = int(number) if number.isdigit() else _NUMBERS.index(number) + 1
            day = (
                cls._shift_months(anchor, -count * (12 if unit == "year" else 1))
                if unit in {"month", "year"}
                else anchor - timedelta(days=count * (7 if unit == "week" else 1))
            )
            return day, day, TemporalPrecision.DAY
        if period := _RELATIVE_PERIOD.fullmatch(text):
            direction, unit = period.groups()
            step = {"last": -1, "this": 0, "next": 1}[direction]
            if unit == "month":
                value = cls._shift_months(anchor, step)
                last = calendar.monthrange(value.year, value.month)[1]
                return value.replace(day=1), value.replace(day=last), TemporalPrecision.MONTH
            if unit == "year":
                year = anchor.year + step
                return date(year, 1, 1), date(year, 12, 31), TemporalPrecision.YEAR
            monday = anchor + timedelta(days=7 * step - anchor.weekday())
            if unit == "week":
                return monday, monday + timedelta(days=6), TemporalPrecision.RANGE
            day = monday + timedelta(days=_WEEKDAYS.index(unit.title()))
            return day, day, TemporalPrecision.DAY
        day = anchor + timedelta(days={"yesterday": -1, "today": 0, "tomorrow": 1}[text])
        return day, day, TemporalPrecision.DAY

    @staticmethod
    def _shift_months(value: date, months: int) -> date:
        year, month = divmod(value.year * 12 + value.month - 1 + months, 12)
        month += 1
        return date(year, month, min(value.day, calendar.monthrange(year, month)[1]))

    @staticmethod
    def calendar_bounds(value: date, precision: TemporalPrecision) -> tuple[str, str]:
        if precision == TemporalPrecision.YEAR:
            return date(value.year, 1, 1).isoformat(), date(value.year, 12, 31).isoformat()
        if precision == TemporalPrecision.MONTH:
            last = calendar.monthrange(value.year, value.month)[1]
            return date(value.year, value.month, 1).isoformat(), date(
                value.year, value.month, last
            ).isoformat()
        return value.isoformat(), value.isoformat()
