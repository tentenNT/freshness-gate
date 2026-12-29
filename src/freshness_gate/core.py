"""Deterministic freshness classification.

The input shape is the structured summary produced by a search-and-compression
pipeline. This module deliberately does not judge importance. It only checks
whether each dated claim belongs to the requested period.
"""

from __future__ import annotations

import copy
import re
from datetime import date, datetime, timedelta
from typing import Any

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DATETIME_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}[Tt ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?"
    r"([Zz]|[+-]\d{2}:?\d{2})?$"
)

ARRAY_FIELDS = (
    "important_changes",
    "current_limits_or_prices",
    "duplicates",
    "stale_or_undated",
    "verify_on_official_page",
    "uncertainties",
)

CHANGE_BUCKETS = (
    "accepted",
    "stale",
    "future_scheduled",
    "future_out_of_range",
    "undated",
    "invalid_date",
)


class FreshnessError(ValueError):
    """Raised when the input or classification window is invalid."""


def parse_claim_date(value: Any) -> date | None:
    """Parse YYYY-MM-DD or an ISO 8601 datetime.

    Datetimes are classified by their written calendar date. No timezone
    conversion is performed, because the source claim normally names a
    publication or effective date rather than an instant that must be shifted.
    ``None`` and blank strings mean that no date was supplied.
    """

    if value is None:
        return None
    if not isinstance(value, str):
        raise FreshnessError("date must be a string or null")

    text = value.strip()
    if not text:
        return None

    if _DATE_RE.fullmatch(text):
        try:
            return date.fromisoformat(text)
        except ValueError as exc:
            raise FreshnessError(f"invalid calendar date: {value!r}") from exc

    if _DATETIME_RE.fullmatch(text):
        normalized = text.replace("t", "T").replace("z", "Z")
        if normalized.endswith("Z"):
            normalized = normalized[:-1] + "+00:00"
        # Accept +0900 as well as +09:00.
        match = re.search(r"([+-]\d{2})(\d{2})$", normalized)
        if match and ":" not in normalized[match.start() :]:
            normalized = (
                normalized[: match.start()]
                + match.group(1)
                + ":"
                + match.group(2)
            )
        try:
            return datetime.fromisoformat(normalized).date()
        except ValueError as exc:
            raise FreshnessError(f"invalid calendar datetime: {value!r}") from exc

    raise FreshnessError(f"unsupported date format: {value!r}")


def _require_array(payload: dict[str, Any], field: str) -> list[Any]:
    value = payload.get(field, [])
    if not isinstance(value, list):
        raise FreshnessError(f"{field} must be an array")
    return value


def _classify_change(
    item: Any,
    *,
    start: date,
    end: date,
    future_until: date,
) -> tuple[str, dict[str, Any]]:
    if not isinstance(item, dict):
        return "invalid_date", {
            "item": copy.deepcopy(item),
            "normalized_date": None,
            "reason": "important_changes item must be an object",
        }

    raw_date = item.get("date")
    try:
        parsed = parse_claim_date(raw_date)
    except FreshnessError as exc:
        return "invalid_date", {
            "item": copy.deepcopy(item),
            "normalized_date": None,
            "reason": str(exc),
        }

    if parsed is None:
        bucket = "undated"
        reason = "date is missing"
    elif parsed < start:
        bucket = "stale"
        reason = f"date {parsed.isoformat()} is before {start.isoformat()}"
    elif parsed <= end:
        bucket = "accepted"
        reason = (
            f"date {parsed.isoformat()} is within "
            f"{start.isoformat()}..{end.isoformat()}"
        )
    elif parsed <= future_until:
        bucket = "future_scheduled"
        reason = (
            f"date {parsed.isoformat()} is after {end.isoformat()} but within "
            f"the future allowance through {future_until.isoformat()}"
        )
    else:
        bucket = "future_out_of_range"
        reason = (
            f"date {parsed.isoformat()} is after the future allowance "
            f"through {future_until.isoformat()}"
        )

    return bucket, {
        "item": copy.deepcopy(item),
        "normalized_date": parsed.isoformat() if parsed else None,
        "reason": reason,
    }


def _classify_current(item: Any) -> dict[str, Any]:
    """Keep current limits/prices as snapshots, marking missing dates."""

    if not isinstance(item, dict):
        return {
            "item": copy.deepcopy(item),
            "normalized_date": None,
            "flags": ["invalid_current_item"],
            "reason": "current_limits_or_prices item must be an object",
        }

    flags: list[str] = []
    normalized_date: str | None = None
    reason = "kept as a current snapshot"
    if "date" not in item or item.get("date") in (None, ""):
        flags.append("undated_current")
        reason = "kept as a current snapshot; no date was supplied"
    else:
        try:
            parsed = parse_claim_date(item.get("date"))
        except FreshnessError as exc:
            flags.append("invalid_date")
            reason = f"kept as a current snapshot; {exc}"
        else:
            normalized_date = parsed.isoformat() if parsed else None
            if parsed is None:
                flags.append("undated_current")

    return {
        "item": copy.deepcopy(item),
        "normalized_date": normalized_date,
        "flags": flags,
        "reason": reason,
    }


def classify_claims(
    payload: Any,
    *,
    start: date,
    end: date,
    future_days: int = 60,
) -> dict[str, Any]:
    """Classify a structured claim summary against an inclusive date window."""

    if not isinstance(payload, dict):
        raise FreshnessError("input must be a JSON object")
    if start > end:
        raise FreshnessError("start date must not be after end date")
    if isinstance(future_days, bool) or not isinstance(future_days, int):
        raise FreshnessError("future_days must be an integer")
    if future_days < 0:
        raise FreshnessError("future_days must not be negative")

    arrays = {field: _require_array(payload, field) for field in ARRAY_FIELDS}
    future_until = end + timedelta(days=future_days)

    changes: dict[str, list[dict[str, Any]]] = {
        bucket: [] for bucket in CHANGE_BUCKETS
    }
    for item in arrays["important_changes"]:
        bucket, classified = _classify_change(
            item,
            start=start,
            end=end,
            future_until=future_until,
        )
        changes[bucket].append(classified)

    current = [_classify_current(item) for item in arrays["current_limits_or_prices"]]

    summary = {bucket: len(items) for bucket, items in changes.items()}
    summary["current_snapshot"] = len(current)
    summary["undated_current"] = sum(
        "undated_current" in item["flags"] for item in current
    )
    summary["invalid_current_date"] = sum(
        "invalid_date" in item["flags"] for item in current
    )
    summary["invalid_current_item"] = sum(
        "invalid_current_item" in item["flags"] for item in current
    )

    return {
        "window": {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "future_days": future_days,
            "future_until": future_until.isoformat(),
        },
        "important_changes": changes,
        "current_limits_or_prices": current,
        "duplicates": copy.deepcopy(arrays["duplicates"]),
        "stale_or_undated": copy.deepcopy(arrays["stale_or_undated"]),
        "verify_on_official_page": copy.deepcopy(
            arrays["verify_on_official_page"]
        ),
        "uncertainties": copy.deepcopy(arrays["uncertainties"]),
        "summary": summary,
    }
