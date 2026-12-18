"""Cleaning, grouping, NumPy statistics and correlation for Laboratory Work 5."""

from __future__ import annotations

import math
import re
from datetime import date
from typing import Any, Optional

import numpy as np
import pandas as pd
from scipy.stats import pearsonr

MIN_VARIANT = 1
MAX_VARIANT = 15

PRIMARY_COLUMNS = (
    "source_file",
    "card_index",
    "record_id",
    "observed_at",
    "group",
    "x",
    "y",
)
REJECTED_COLUMNS = PRIMARY_COLUMNS + ("reason",)
CLEAN_COLUMNS = PRIMARY_COLUMNS
GROUP_SUMMARY_COLUMNS = (
    "group",
    "rows",
    "known_y",
    "missing_y",
    "mean_y",
    "median_y",
    "above_count",
)
VALID_GROUPS = ("group-1", "group-2", "group-3", "group-4")

# Only the student's own variant (5) is implemented, as required by the task.
VARIANT_CONFIG = {
    5: {
        "threshold": 50,
        "x_label": "Потрібний досвід, міс",
        "y_label": "Пропонована зарплата, тис. грн",
    },
}

_NUMBER_RE = re.compile(r"^\d+(?:[.,]\d+)?$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class ComputationError(ValueError):
    """Raised when a computed statistic is not a finite number."""


def get_variant_config(variant: Any) -> dict[str, Any]:
    """Validate the variant number and return its analysis configuration."""
    if (
        isinstance(variant, bool)
        or not isinstance(variant, int)
        or not MIN_VARIANT <= variant <= MAX_VARIANT
    ):
        raise ValueError(
            "Некоректний номер варіанта в shared.student.VARIANT_NUMBER; "
            f"очікується ціле число від {MIN_VARIANT} до {MAX_VARIANT}, не bool."
        )
    if variant not in VARIANT_CONFIG:
        raise ValueError(
            f"Варіант {variant} не реалізовано; у цій роботі підтримується лише варіант 5."
        )
    return dict(VARIANT_CONFIG[variant])


def _is_missing_y(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() in ("", "—")
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _parse_nonnegative(value: Any) -> Optional[float]:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if _NUMBER_RE.fullmatch(text) is None:
        return None
    number = float(text.replace(",", "."))
    if not math.isfinite(number) or number < 0:
        return None
    return number


def _valid_date(value: Any) -> bool:
    if not isinstance(value, str) or _DATE_RE.fullmatch(value) is None:
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _validate_row(row: dict[str, Any]) -> tuple[Optional[dict[str, Any]], str]:
    record_id = row.get("record_id")
    record_id_text = record_id.strip() if isinstance(record_id, str) else ""
    if not record_id_text:
        return None, "invalid_record_id"

    observed_at = row.get("observed_at")
    if not _valid_date(observed_at):
        return None, "invalid_observed_at"

    group = row.get("group")
    group_text = group.strip() if isinstance(group, str) else ""
    if group_text not in VALID_GROUPS:
        return None, "invalid_group"

    x_value = _parse_nonnegative(row.get("x"))
    if x_value is None:
        return None, "invalid_x"

    y_raw = row.get("y")
    if _is_missing_y(y_raw):
        y_value = math.nan
    else:
        y_parsed = _parse_nonnegative(y_raw)
        if y_parsed is None:
            return None, "invalid_y"
        y_value = y_parsed

    return (
        {
            "source_file": row.get("source_file", ""),
            "card_index": row.get("card_index"),
            "record_id": record_id_text,
            "observed_at": observed_at,
            "group": group_text,
            "x": x_value,
            "y": y_value,
        },
        "",
    )


def _typed_clean_frame(records: list[dict[str, Any]]) -> pd.DataFrame:
    clean = pd.DataFrame(records, columns=list(CLEAN_COLUMNS))
    clean["card_index"] = clean["card_index"].astype("int64")
    clean["x"] = pd.to_numeric(clean["x"], errors="raise").astype(float)
    clean["y"] = pd.to_numeric(clean["y"], errors="raise").astype(float)
    clean["observed_at"] = pd.to_datetime(
        clean["observed_at"], format="%Y-%m-%d", errors="raise"
    )
    return clean


def clean_raw(
    raw: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, int]]:
    """Validate, reject bad rows, remove duplicate IDs and return clean data."""
    missing_columns = [name for name in PRIMARY_COLUMNS if name not in raw.columns]
    if missing_columns:
        raise ValueError(
            "Первинна таблиця не містить обов'язкових стовпців: "
            + ", ".join(missing_columns)
        )

    rejected_records: list[dict[str, Any]] = []
    valid_records: list[dict[str, Any]] = []
    for row in raw.to_dict(orient="records"):
        validated, reason = _validate_row(row)
        if validated is None:
            rejected_row = {name: row.get(name, "") for name in PRIMARY_COLUMNS}
            rejected_row["reason"] = reason
            rejected_records.append(rejected_row)
        else:
            valid_records.append(validated)

    seen_ids: set[str] = set()
    clean_records: list[dict[str, Any]] = []
    duplicates = 0
    for record in valid_records:
        if record["record_id"] in seen_ids:
            duplicates += 1
            continue
        seen_ids.add(record["record_id"])
        clean_records.append(record)

    clean = _typed_clean_frame(clean_records)
    rejected = pd.DataFrame(rejected_records, columns=list(REJECTED_COLUMNS))

    quality = {
        "raw_count": len(raw),
        "rejected_count": len(rejected),
        "duplicate_count": int(duplicates),
        "clean_count": len(clean),
        "missing_y_count": int(clean["y"].isna().sum()) if len(clean) else 0,
    }
    if quality["raw_count"] != (
        quality["rejected_count"] + quality["duplicate_count"] + quality["clean_count"]
    ):
        raise ValueError("Порушено баланс кількості рядків під час очищення.")
    return clean, rejected, quality


def build_group_summary(clean: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """Build per-group summary statistics for the cleaned table."""
    if (
        isinstance(threshold, bool)
        or not isinstance(threshold, (int, float))
        or not math.isfinite(float(threshold))
    ):
        raise ValueError("Поріг T має бути скінченним числом.")

    rows: list[dict[str, Any]] = []
    groups = sorted(clean["group"].dropna().unique().tolist())
    for group in groups:
        subset = clean[clean["group"] == group]
        known = subset["y"].dropna()
        known_count = len(known)
        row_count = len(subset)
        if known_count:
            mean_y = float(known.mean())
            median_y = float(known.median())
            above_count = int((known >= threshold).sum())
            if not (math.isfinite(mean_y) and math.isfinite(median_y)):
                raise ComputationError(
                    f"Обчислені середнє або медіана для {group} не є скінченними."
                )
        else:
            mean_y = math.nan
            median_y = math.nan
            above_count = 0
        rows.append(
            {
                "group": str(group),
                "rows": row_count,
                "known_y": known_count,
                "missing_y": row_count - known_count,
                "mean_y": mean_y,
                "median_y": median_y,
                "above_count": above_count,
            }
        )

    summary = pd.DataFrame(rows, columns=list(GROUP_SUMMARY_COLUMNS))
    if len(summary):
        summary["rows"] = summary["rows"].astype("int64")
        summary["known_y"] = summary["known_y"].astype("int64")
        summary["missing_y"] = summary["missing_y"].astype("int64")
        summary["above_count"] = summary["above_count"].astype("int64")
        summary["mean_y"] = summary["mean_y"].astype(float)
        summary["median_y"] = summary["median_y"].astype(float)
    return summary


def numpy_summary(clean: pd.DataFrame) -> dict[str, Optional[float]]:
    """Return overall mean and population standard deviation of known y."""
    values = clean["y"].dropna().to_numpy(dtype=float)
    if values.size == 0:
        return {"mean_y": None, "std_y": None}
    if not np.all(np.isfinite(values)):
        raise ComputationError("Масив відомих y містить не скінченні значення.")
    mean_y = float(np.mean(values))
    std_y = float(np.std(values, ddof=0))
    if not (math.isfinite(mean_y) and math.isfinite(std_y)):
        raise ComputationError("Середнє або стандартне відхилення не є скінченним.")
    return {"mean_y": mean_y, "std_y": std_y}


def correlate_pairs(frame: pd.DataFrame) -> dict[str, Any]:
    """Compute Pearson correlation for complete (x, y) pairs in one frame."""
    mask = frame["x"].notna() & frame["y"].notna()
    pairs = int(mask.sum())
    if pairs < 3:
        return {"pairs": pairs, "r": None, "status": "insufficient_data"}

    x_values = frame.loc[mask, "x"].to_numpy(dtype=float)
    y_values = frame.loc[mask, "y"].to_numpy(dtype=float)
    if not np.all(np.isfinite(x_values)) or not np.all(np.isfinite(y_values)):
        raise ComputationError("Пари (x, y) містять не скінченні значення.")
    if np.all(x_values == x_values[0]) or np.all(y_values == y_values[0]):
        return {"pairs": pairs, "r": None, "status": "constant_input"}

    try:
        result = pearsonr(x_values, y_values)
        coefficient = float(result.statistic)
    except (ValueError, FloatingPointError) as exc:
        raise ComputationError("Не вдалося обчислити коефіцієнт Пірсона.") from exc
    if not math.isfinite(coefficient):
        raise ComputationError("Коефіцієнт Пірсона не є скінченним числом.")
    return {"pairs": pairs, "r": coefficient, "status": "ok"}


def correlation_summary(clean: pd.DataFrame) -> dict[str, Any]:
    """Return overall and per-group correlation results."""
    by_group: dict[str, Any] = {}
    groups = sorted(clean["group"].dropna().unique().tolist())
    for group in groups:
        by_group[str(group)] = correlate_pairs(clean[clean["group"] == group])
    return {"overall": correlate_pairs(clean), "by_group": by_group}


def to_native(value: Any) -> Any:
    """Convert NumPy scalar types to plain Python values for JSON output."""
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        number = float(value)
        return number if math.isfinite(number) else None
    if isinstance(value, dict):
        return {str(key): to_native(item) for key, item in value.items()}
    if isinstance(value, list):
        return [to_native(item) for item in value]
    return value


def build_summary_dict(
    variant: int,
    threshold: float,
    quality: dict[str, int],
    numpy_stats: dict[str, Optional[float]],
    correlations: dict[str, Any],
) -> dict[str, Any]:
    """Assemble the JSON-serialisable summary object."""
    summary = {
        "variant": int(variant),
        "threshold": to_native(threshold),
        "quality": {key: int(value) for key, value in quality.items()},
        "numpy_summary": {
            "mean_y": to_native(numpy_stats["mean_y"]),
            "std_y": to_native(numpy_stats["std_y"]),
        },
        "correlation": {
            "overall": {
                "pairs": int(correlations["overall"]["pairs"]),
                "r": to_native(correlations["overall"]["r"]),
                "status": str(correlations["overall"]["status"]),
            },
            "by_group": {
                str(group): {
                    "pairs": int(result["pairs"]),
                    "r": to_native(result["r"]),
                    "status": str(result["status"]),
                }
                for group, result in correlations["by_group"].items()
            },
        },
    }
    return summary
