"""Deterministic extraction of common business parameters from user text."""

from __future__ import annotations

import re
from datetime import date, timedelta

_DAY_PATTERN = re.compile(r"(\d+)\s*(?:day|days|يوم|أيام|ايام)", re.IGNORECASE)
_WEEK_PATTERN = re.compile(r"(\d+)\s*(?:week|weeks|أسبوع|اسبوع|أسابيع)", re.IGNORECASE)
_MONTH_PATTERN = re.compile(r"(\d+)\s*(?:month|months|شهر|أشهر|اشهر)", re.IGNORECASE)
_ISO_DATE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")


def extract_horizon_days(message: str, default: int, *, maximum: int = 180) -> int:
    text = message.lower()
    for pattern, multiplier in ((_DAY_PATTERN, 1), (_WEEK_PATTERN, 7), (_MONTH_PATTERN, 30)):
        match = pattern.search(text)
        if match:
            value = int(match.group(1)) * multiplier
            return max(1, min(value, maximum))
    if re.search(r"\bnext month\b|الشهر القادم|الشهر المقبل", text):
        return min(30, maximum)
    if re.search(r"\bnext week\b|الأسبوع القادم|الاسبوع القادم", text):
        return min(7, maximum)
    return max(1, min(default, maximum))


def extract_date(message: str, default: date | None = None) -> date:
    match = _ISO_DATE.search(message)
    if match:
        try:
            return date.fromisoformat(match.group(1))
        except ValueError:
            pass
    lowered = message.lower()
    today = date.today()
    if re.search(r"\btomorrow\b|غدا|غداً", lowered):
        return today + timedelta(days=1)
    if re.search(r"\btoday\b|اليوم", lowered):
        return today
    return default or (today + timedelta(days=1))


def extract_top_n(message: str, default: int = 10, *, maximum: int = 50) -> int:
    match = re.search(r"\btop\s+(\d+)\b", message, re.IGNORECASE)
    if match:
        return max(1, min(int(match.group(1)), maximum))
    return default
