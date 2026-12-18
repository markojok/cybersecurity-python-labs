"""Command-line interface for Laboratory Work 5."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional

import pandas as pd

from labs.lab05.analysis import (
    PRIMARY_COLUMNS,
    ComputationError,
    build_group_summary,
    build_summary_dict,
    clean_raw,
    correlation_summary,
    get_variant_config,
    numpy_summary,
)
from labs.lab05.parsing import PageStructureError, parse_page
from shared.student import VARIANT_NUMBER

INPUT_FILES = ("page_1.html", "page_2.html")
OUTPUT_FILES = ("clean.csv", "rejected.csv", "group_summary.csv", "summary.json")


class InputError(ValueError):
    """Raised when an input file is missing or cannot be decoded."""


class OutputError(ValueError):
    """Raised when the output directory cannot be used safely."""


def _print_error(message: str) -> None:
    print(message, file=sys.stderr)


def _read_input_records(input_dir: Path) -> pd.DataFrame:
    records: list[dict[str, Any]] = []
    for name in INPUT_FILES:
        path = input_dir / name
        try:
            html = path.read_text(encoding="utf-8")
        except FileNotFoundError as exc:
            raise InputError(f"Не знайдено обов'язковий вхідний файл: {path}") from exc
        except UnicodeDecodeError as exc:
            raise InputError(f"Файл не є коректним UTF-8: {path}") from exc
        except OSError as exc:
            raise InputError(f"Не вдалося прочитати вхідний файл: {path}") from exc
        try:
            records.extend(parse_page(html, name))
        except PageStructureError as exc:
            raise PageStructureError(f"{exc} Шлях: {path}") from exc
    return pd.DataFrame(records, columns=list(PRIMARY_COLUMNS))


def _check_output_directory(output_dir: Path) -> None:
    if output_dir.exists():
        if not output_dir.is_dir():
            raise OutputError(
                f"Шлях результатів існує, але не є каталогом: {output_dir}"
            )
        try:
            is_nonempty = any(output_dir.iterdir())
        except OSError as exc:
            raise OutputError(
                f"Не вдалося перевірити каталог результатів: {output_dir}"
            ) from exc
        if is_nonempty:
            raise OutputError(
                "Каталог результатів непорожній; попередні результати захищено "
                f"від перезапису: {output_dir}"
            )


def _prepare_outputs(
    clean: pd.DataFrame,
    rejected: pd.DataFrame,
    group_summary: pd.DataFrame,
    summary: dict[str, Any],
) -> dict[str, str]:
    try:
        summary_text = (
            json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        )
    except (TypeError, ValueError) as exc:
        raise ComputationError(
            "Не вдалося серіалізувати summary.json без NaN або нескінченності."
        ) from exc
    return {
        "clean.csv": clean.to_csv(index=False, date_format="%Y-%m-%d"),
        "rejected.csv": rejected.to_csv(index=False),
        "group_summary.csv": group_summary.to_csv(index=False),
        "summary.json": summary_text,
    }


def _write_outputs(output_dir: Path, outputs: dict[str, str]) -> None:
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise OutputError(
            f"Не вдалося створити каталог результатів {output_dir}; "
            "результат не записано."
        ) from exc
    for name in OUTPUT_FILES:
        path = output_dir / name
        try:
            with path.open("w", encoding="utf-8", newline="") as target:
                target.write(outputs[name])
        except OSError as exc:
            raise OutputError(
                f"Не вдалося записати файл {path}; результат неповний."
            ) from exc


def main(argv: Optional[list[str]] = None) -> int:
    """Run the CLI and return a process exit code."""
    try:
        config = get_variant_config(VARIANT_NUMBER)
    except ValueError as exc:
        _print_error(str(exc))
        return 2

    parser = argparse.ArgumentParser(
        description="Аналіз HTML-сторінок ринку праці: очищення, зведення, кореляція."
    )
    parser.add_argument(
        "--input-dir",
        required=True,
        type=Path,
        help="Каталог із файлами page_1.html і page_2.html",
    )
    parser.add_argument(
        "--output-dir",
        required=True,
        type=Path,
        help="Новий або порожній каталог для чотирьох файлів результатів",
    )
    args = parser.parse_args(argv)

    try:
        raw = _read_input_records(args.input_dir)
        clean, rejected, quality = clean_raw(raw)
        if clean.empty:
            raise ValueError(
                "Після очищення не залишилося придатних рядків; "
                "вихідні файли не створено."
            )
        threshold = float(config["threshold"])
        group_summary = build_group_summary(clean, threshold)
        numpy_stats = numpy_summary(clean)
        correlations = correlation_summary(clean)
        summary = build_summary_dict(
            VARIANT_NUMBER, config["threshold"], quality, numpy_stats, correlations
        )
        outputs = _prepare_outputs(clean, rejected, group_summary, summary)
        _check_output_directory(args.output_dir)
        _write_outputs(args.output_dir, outputs)
    except (
        InputError,
        OutputError,
        PageStructureError,
        ComputationError,
        ValueError,
    ) as exc:
        _print_error(f"Помилка: {exc}")
        return 1
    except OSError as exc:
        _print_error(f"Помилка введення-виведення: {exc}")
        return 1

    print(f"Успішно: результати збережено в {args.output_dir}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
