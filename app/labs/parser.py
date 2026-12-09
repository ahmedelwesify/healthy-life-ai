"""Turns the text of a lab report into numbers the app can explain.

The parser is deliberately conservative. It looks for a marker name it knows,
takes the first number printed after it, prefers the range the report itself
prints, and drops anything that falls outside a wide sanity window for that
marker. A line it cannot read is simply not reported: a wrong number is worse
than a missing one.

It handles Arabic-Indic digits, Arabic decimal separators, tabs and the common
column layouts (``Hemoglobin 11.2 g/dL 13.0 - 17.0``), and converts the alternate
units some reports use (glucose in mmol/L, creatinine in umol/L, and so on).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.labs.reference import ANALYTES, Analyte

# ٠١٢٣٤٥٦٧٨٩ (Arabic-Indic) and ۰۱۲۳۴۵۶۷۸۹ (Persian) to ASCII.
_DIGITS = str.maketrans(
    "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٬",
    "01234567890123456789..",
)

NUMBER = r"\d+(?:[.,]\d+)?"
_RANGE_RE = re.compile(rf"({NUMBER})\s*(?:-|–|—|to|الى|إلى)\s*({NUMBER})")
_ABOVE_RE = re.compile(rf"(?:>|≥|>=)\s*({NUMBER})")
_BELOW_RE = re.compile(rf"(?:<|≤|<=)\s*({NUMBER})")
_NUMBER_RE = re.compile(rf"-?{NUMBER}")

_UNITS = (
    "10^3/ul",
    "10^3/µl",
    "million/ul",
    "million/µl",
    "miu/ml",
    "miu/l",
    "mmol/l",
    "umol/l",
    "µmol/l",
    "nmol/l",
    "mg/dl",
    "ng/ml",
    "pg/ml",
    "iu/l",
    "u/l",
    "g/dl",
    "g/l",
    "mm/hr",
    "fl",
    "%",
    "sec",
)
_UNIT_RE = re.compile(
    r"(?<![a-z0-9])(" + "|".join(re.escape(unit) for unit in _UNITS) + r")(?![a-z0-9])",
    re.I,
)

# Longest alias first, so "Hemoglobin A1c" is tried before "Hemoglobin".
_ALIASES: tuple[tuple[str, Analyte], ...] = tuple(
    sorted(
        ((alias.lower(), analyte) for analyte in ANALYTES for alias in analyte.aliases),
        key=lambda pair: len(pair[0]),
        reverse=True,
    )
)


@dataclass
class ParsedValue:
    analyte: Analyte
    value: float
    unit: str
    range_low: float | None
    range_high: float | None
    from_report_range: bool
    status: str  # low | normal | high | check
    label_ar: str
    label_en: str
    converted_from: str | None = None
    raw_value: float = 0.0
    line: str = ""

    @property
    def out_of_range(self) -> bool:
        return self.status in {"low", "high"}


def normalize(text: str) -> str:
    """Arabic digits and separators to ASCII, without touching the words."""
    cleaned = (text or "").translate(_DIGITS).replace("\u00a0", " ").replace("\u200f", "")
    return cleaned.replace("\r\n", "\n").replace("\r", "\n")


def _to_float(raw: str) -> float | None:
    try:
        return float(raw.replace(",", "."))
    except (TypeError, ValueError):
        return None


def _alias_pattern(alias: str) -> re.Pattern[str]:
    """A latin alias needs word edges; an Arabic one is matched as written."""
    escaped = re.escape(alias)
    if re.search(r"[a-z]", alias):
        return re.compile(rf"(?<![a-z0-9]){escaped}(?![a-z0-9])", re.I)
    return re.compile(escaped)


_PATTERNS: tuple[tuple[re.Pattern[str], Analyte], ...] = tuple(
    (_alias_pattern(alias), analyte) for alias, analyte in _ALIASES
)


def _matches(line: str) -> list[tuple[int, int, Analyte]]:
    found: list[tuple[int, int, Analyte]] = []
    for pattern, analyte in _PATTERNS:
        for match in pattern.finditer(line):
            found.append((match.start(), match.end(), analyte))
    # A longer marker that starts at the same place wins, and any marker that
    # overlaps one already kept is dropped: "HbA1c 6.1" must never read as Hb.
    found.sort(key=lambda item: (item[0], -(item[1] - item[0])))
    kept: list[tuple[int, int, Analyte]] = []
    for item in found:
        if kept and item[0] < kept[-1][1]:
            continue
        kept.append(item)
    return kept


def _unit_in(segment: str, analyte: Analyte) -> tuple[float, str, str | None] | None:
    """(factor, unit as printed, converted_from) for the first unit in the segment."""
    match = _UNIT_RE.search(segment)
    if not match:
        return None
    printed = match.group(1)
    canonical = analyte.unit.lower()
    lowered = printed.lower()
    if lowered == canonical:
        return 1.0, analyte.unit, None
    for alt, factor in analyte.unit_factors:
        if lowered == alt.lower():
            return factor, analyte.unit, printed
    return None


def _label_and_status(
    analyte: Analyte, value: float, low: float | None, high: float | None
) -> tuple[str, str, str]:
    """The words and the chip for one value, always from the same table."""
    for band in analyte.bands:
        if value < band.below:
            return band.label_ar, band.label_en, band.severity
    if low is not None and value < low:
        return "أقل من المدى", "below the usual range", "low"
    if high is not None and value > high:
        return "أعلى من المدى", "above the usual range", "high"
    return "طبيعي", "in the usual range", "normal"


def parse_line(line: str, sex: str | None = None) -> list[ParsedValue]:
    """Every marker this one line names, with the number printed after it."""
    matches = _matches(line)
    results: list[ParsedValue] = []

    for index, (start, end, analyte) in enumerate(matches):
        next_start = matches[index + 1][0] if index + 1 < len(matches) else len(line)
        segment = line[end:next_start]

        number = _NUMBER_RE.search(segment)
        if not number:
            continue
        value = _to_float(number.group(0))
        if value is None:
            continue

        unit = _unit_in(segment, analyte)
        if unit is None:
            # No unit printed: assume the marker's usual one. A unit printed in
            # something we cannot convert is reported as "check" instead of
            # compared against the wrong scale.
            if _UNIT_RE.search(segment):
                factor, printed, converted = 1.0, analyte.unit, None
                status = "check"
            else:
                factor, printed, converted = 1.0, analyte.unit, None
                status = ""
        else:
            factor, printed, converted = unit
            status = ""

        canonical = value * factor
        if canonical < analyte.plausible_low or canonical > analyte.plausible_high:
            # Out of any believable window: a misread number, not a result.
            continue

        report_range = _RANGE_RE.search(segment)
        range_low = range_high = None
        from_report = False
        if report_range:
            low = _to_float(report_range.group(1))
            high = _to_float(report_range.group(2))
            if low is not None and high is not None and low < high:
                # The printed range is in the printed unit, so convert it too.
                range_low, range_high = low * factor, high * factor
                from_report = True
        if range_low is None:
            below = _BELOW_RE.search(segment)
            above = _ABOVE_RE.search(segment)
            if below:
                bound = _to_float(below.group(1))
                if bound is not None:
                    range_high = bound * factor
                    from_report = True
            if above:
                bound = _to_float(above.group(1))
                if bound is not None:
                    range_low = bound * factor
                    from_report = True
        if range_low is None and range_high is None:
            range_low, range_high = analyte.range_for(sex)

        if status == "check":
            label_ar, label_en = "راجعها مع الطبيب", "check with your doctor"
        else:
            label_ar, label_en, status = _label_and_status(analyte, canonical, range_low, range_high)

        results.append(
            ParsedValue(
                analyte=analyte,
                value=round(canonical, 3),
                unit=printed,
                range_low=None if range_low is None else round(range_low, 3),
                range_high=None if range_high is None else round(range_high, 3),
                from_report_range=from_report,
                status=status,
                label_ar=label_ar,
                label_en=label_en,
                converted_from=converted,
                raw_value=value,
                line=line.strip()[:160],
            )
        )
    return results


def parse(text: str, sex: str | None = None) -> tuple[list[ParsedValue], int]:
    """Every marker found in the text, plus the number of lines with no marker."""
    values: list[ParsedValue] = []
    seen: set[str] = set()
    unread = 0

    for raw_line in normalize(text).split("\n"):
        line = raw_line.strip()
        if not line:
            continue
        found = parse_line(line, sex=sex)
        if not found:
            unread += 1
            continue
        for value in found:
            # A report often prints the same marker twice (a summary page and a
            # detail page). Keep the first readable one.
            if value.analyte.id in seen:
                continue
            seen.add(value.analyte.id)
            values.append(value)

    order = {analyte.id: index for index, analyte in enumerate(ANALYTES)}
    values.sort(key=lambda item: order.get(item.analyte.id, 999))
    return values, unread
