"""Command-line interface for Laboratory Work 4."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional

import requests

from labs.lab04 import api_client
from labs.lab04.analysis import (
    CVE_REGEX,
    MAX_VARIANT,
    MIN_VARIANT,
    build_report,
    extract_record,
)
from shared.student import VARIANT_NUMBER


def load_response(path: Path) -> Any:
    """Read one UTF-8 JSON response from a local file without network access."""
    with path.open("r", encoding="utf-8") as source:
        return json.load(source)


def _print_error(message: str) -> None:
    print(message, file=sys.stderr)


def _http_status(exc: requests.HTTPError) -> Optional[int]:
    response = exc.response
    if response is None:
        return None
    return response.status_code


def _valid_variant(value: Any) -> bool:
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and MIN_VARIANT <= value <= MAX_VARIANT
    )


def main(argv: Optional[list[str]] = None) -> int:
    """Run the CLI and return a contract-defined process exit code."""
    if not _valid_variant(VARIANT_NUMBER):
        _print_error(
            f"Некоректний номер варіанта у shared.student.VARIANT_NUMBER; "
            f"потрібне ціле число від {MIN_VARIANT} до {MAX_VARIANT}, не bool."
        )
        return 2

    parser = argparse.ArgumentParser(
        description="Отримати CVE з NVD, застосувати правило варіанта та вивести JSON-звіт."
    )
    parser.add_argument(
        "--cve", required=True, help="Ідентифікатор CVE-[0-9]{4}-[0-9]{4,}"
    )
    parser.add_argument(
        "--input", type=Path, help="Локальна відповідь NVD у UTF-8 JSON; без мережі"
    )
    args = parser.parse_args(argv)

    if not isinstance(args.cve, str) or CVE_REGEX.fullmatch(args.cve) is None:
        parser.error(
            "--cve має повністю відповідати CVE-[0-9]{4}-[0-9]{4,} (регістр важливий)"
        )

    try:
        if args.input is not None:
            try:
                payload = load_response(args.input)
            except json.JSONDecodeError:
                _print_error(f"Некоректний JSON у локальному файлі: {args.input}")
                return 1
            except UnicodeDecodeError:
                _print_error(f"Файл не є коректним UTF-8: {args.input}")
                return 1
            except OSError:
                _print_error(f"Не вдалося прочитати локальний JSON-файл: {args.input}")
                return 1
        else:
            payload = api_client.fetch_response(args.cve)

        record = extract_record(payload, args.cve)
        report = build_report(record, args.cve, VARIANT_NUMBER)
    except requests.exceptions.Timeout:
        _print_error("Таймаут запиту до NVD API.")
        return 1
    except requests.exceptions.ConnectionError:
        _print_error("Не вдалося встановити з’єднання з NVD API.")
        return 1
    except requests.exceptions.HTTPError as exc:
        status = _http_status(exc)
        if status is None:
            _print_error("HTTP-помилка запиту до NVD API.")
        else:
            _print_error(f"HTTP-помилка NVD API: код {status}.")
        return 1
    except requests.exceptions.JSONDecodeError:
        _print_error("NVD API повернув некоректний JSON.")
        return 1
    except requests.exceptions.RequestException:
        _print_error("Помилка мережевого запиту до NVD API.")
        return 1
    except ValueError as exc:
        # Validation messages created by analysis are safe; raw response bodies and
        # network exception details are deliberately never printed.
        _print_error(f"Помилка перевірки даних або відповіді NVD: {exc}")
        return 1

    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
