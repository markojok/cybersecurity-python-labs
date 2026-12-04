"""Load the initial data set from JSON into the SQLite database."""

import json
import sqlite3
from contextlib import closing
from typing import Any

from labs.lab03.config import SEED_PATH
from labs.lab03.database import get_connection, initialize_database

ALLOWED_STATUSES = {"new", "in_progress", "done"}
EXPECTED_CATEGORIES = 3
EXPECTED_RECORDS = 8


def load_seed(path=SEED_PATH) -> dict[str, Any]:
    """Read and validate the seed JSON file."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise TypeError("seed.json має містити JSON-об'єкт")

    categories = data.get("categories")
    records = data.get("records")
    if not isinstance(categories, list) or not isinstance(records, list):
        raise TypeError("seed.json має містити масиви categories і records")
    if len(categories) != EXPECTED_CATEGORIES:
        raise ValueError("Очікується рівно 3 категорії")
    if len(records) != EXPECTED_RECORDS:
        raise ValueError("Очікується рівно 8 записів")

    category_ids: set[int] = set()
    category_names: set[str] = set()
    for category in categories:
        category_id = category.get("id")
        name = category.get("name")
        if not isinstance(category_id, int) or isinstance(category_id, bool):
            raise TypeError("Ідентифікатор категорії має бути цілим числом")
        if category_id <= 0:
            raise ValueError("Ідентифікатор категорії має бути додатним")
        if not isinstance(name, str) or not 2 <= len(name.strip()) <= 40:
            raise ValueError("Назва категорії має містити від 2 до 40 символів")
        if category_id in category_ids:
            raise ValueError("Ідентифікатори категорій не мають повторюватися")
        if name in category_names:
            raise ValueError("Назви категорій не мають повторюватися")
        category_ids.add(category_id)
        category_names.add(name)

    record_codes: set[str] = set()
    for record in records:
        code = record.get("code")
        title = record.get("title")
        category_id = record.get("category_id")
        value = record.get("value")
        status = record.get("status")
        if not isinstance(code, str) or not 3 <= len(code.strip()) <= 40:
            raise ValueError("code має містити від 3 до 40 символів")
        if code in record_codes:
            raise ValueError(f"Повторюваний code у seed.json: {code}")
        if not isinstance(title, str) or not 3 <= len(title.strip()) <= 120:
            raise ValueError("title має містити від 3 до 120 символів")
        if category_id not in category_ids:
            raise ValueError(f"Невідома категорія для запису {code}")
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError(f"value запису {code} має бути цілим числом >= 0")
        if status not in ALLOWED_STATUSES:
            raise ValueError(f"Недозволений статус у записі {code}")
        record_codes.add(code)

    return data


def seed_database() -> int:
    """Insert seed data into an empty database."""
    initialize_database()
    data = load_seed()

    with closing(get_connection()) as connection:
        counts = connection.execute(
            "SELECT (SELECT COUNT(*) FROM categories), (SELECT COUNT(*) FROM records)"
        ).fetchone()
        if counts[0] or counts[1]:
            print(
                "База вже містить дані "
                f"({counts[0]} категорій, {counts[1]} записів). "
                "Повторне заповнення не виконується."
            )
            return 0

        try:
            with connection:
                connection.executemany(
                    "INSERT INTO categories (id, name) VALUES (?, ?)",
                    [(item["id"], item["name"]) for item in data["categories"]],
                )
                connection.executemany(
                    "INSERT INTO records "
                    "(code, title, category_id, value, status) "
                    "VALUES (?, ?, ?, ?, ?)",
                    [
                        (
                            item["code"],
                            item["title"],
                            item["category_id"],
                            item["value"],
                            item["status"],
                        )
                        for item in data["records"]
                    ],
                )
        except sqlite3.Error as exc:
            print(f"Помилка початкового заповнення: {exc}")
            print("Зміни скасовано, база залишилася без нового набору даних.")
            return 1

    print(
        "Початкове заповнення виконано: "
        f"{len(data['categories'])} категорії, {len(data['records'])} записів."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(seed_database())
