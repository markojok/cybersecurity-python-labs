"""Parameterized SQL operations for lab 3."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from typing import Any, Optional

from labs.lab03.database import get_connection

RECORD_SELECT = """
    SELECT r.id, r.code, r.title, r.category_id, r.value, r.status,
           c.name AS category_name
    FROM records AS r
    JOIN categories AS c ON c.id = r.category_id
"""


class RepositoryError(Exception):
    """Base class for repository errors."""


class NotFoundError(RepositoryError):
    """Requested entity does not exist."""


class ConflictError(RepositoryError):
    """Operation violates a uniqueness or integrity constraint."""


def _record_from_row(row: sqlite3.Row) -> dict[str, Any]:
    return dict(row)


def _fetch_record(
    connection: sqlite3.Connection, record_id: int
) -> Optional[dict[str, Any]]:
    row = connection.execute(RECORD_SELECT + " WHERE r.id = ?", (record_id,)).fetchone()
    return _record_from_row(row) if row is not None else None


def _ensure_category(connection: sqlite3.Connection, category_id: int) -> None:
    row = connection.execute(
        "SELECT id FROM categories WHERE id = ?", (category_id,)
    ).fetchone()
    if row is None:
        raise NotFoundError("Категорію не знайдено")


def list_categories() -> list[dict[str, Any]]:
    """Return all categories ordered by id."""
    with closing(get_connection()) as connection:
        rows = connection.execute(
            "SELECT id, name FROM categories ORDER BY id"
        ).fetchall()
    return [dict(row) for row in rows]


def create_category(name: str) -> dict[str, Any]:
    """Create a category and return it."""
    with closing(get_connection()) as connection:
        try:
            with connection:
                cursor = connection.execute(
                    "INSERT INTO categories (name) VALUES (?)", (name,)
                )
        except sqlite3.IntegrityError as exc:
            raise ConflictError("Категорія з такою назвою вже існує") from exc
        return {"id": cursor.lastrowid, "name": name}


def delete_category(category_id: int) -> None:
    """Delete an empty category."""
    with closing(get_connection()) as connection:
        row = connection.execute(
            "SELECT id FROM categories WHERE id = ?", (category_id,)
        ).fetchone()
        if row is None:
            raise NotFoundError("Категорію не знайдено")
        count = connection.execute(
            "SELECT COUNT(*) FROM records WHERE category_id = ?",
            (category_id,),
        ).fetchone()[0]
        if count:
            raise ConflictError("Категорія містить записи")
        with connection:
            connection.execute("DELETE FROM categories WHERE id = ?", (category_id,))


def create_record(data: dict[str, Any]) -> dict[str, Any]:
    """Create a record and return it with the category name."""
    with closing(get_connection()) as connection:
        _ensure_category(connection, data["category_id"])
        try:
            with connection:
                cursor = connection.execute(
                    "INSERT INTO records "
                    "(code, title, category_id, value, status) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (
                        data["code"],
                        data["title"],
                        data["category_id"],
                        data["value"],
                        data["status"],
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise ConflictError("Запис із таким code вже існує") from exc
        created = _fetch_record(connection, cursor.lastrowid)
    if created is None:
        raise NotFoundError("Запис не знайдено")
    return created


def get_record(record_id: int) -> Optional[dict[str, Any]]:
    """Return one record by id."""
    with closing(get_connection()) as connection:
        return _fetch_record(connection, record_id)


def list_records(
    category_id: Optional[int] = None,
    status: Optional[str] = None,
    min_value: Optional[int] = None,
    q: Optional[str] = None,
    limit: int = 20,
    offset: int = 0,
) -> list[dict[str, Any]]:
    """Return records filtered and paginated by id."""
    clauses: list[str] = []
    params: list[Any] = []
    if category_id is not None:
        clauses.append("r.category_id = ?")
        params.append(category_id)
    if status is not None:
        clauses.append("r.status = ?")
        params.append(status)
    if min_value is not None:
        clauses.append("r.value >= ?")
        params.append(min_value)
    if q is not None:
        clauses.append("instr(r.title, ?) > 0")
        params.append(q)

    query = RECORD_SELECT
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY r.id ASC LIMIT ? OFFSET ?"
    params.extend([limit, offset])

    with closing(get_connection()) as connection:
        rows = connection.execute(query, tuple(params)).fetchall()
    return [dict(row) for row in rows]


def replace_record(record_id: int, data: dict[str, Any]) -> dict[str, Any]:
    """Replace all mutable fields of an existing record."""
    with closing(get_connection()) as connection:
        if _fetch_record(connection, record_id) is None:
            raise NotFoundError("Запис не знайдено")
        _ensure_category(connection, data["category_id"])
        try:
            with connection:
                connection.execute(
                    "UPDATE records SET code = ?, title = ?, "
                    "category_id = ?, value = ?, status = ? WHERE id = ?",
                    (
                        data["code"],
                        data["title"],
                        data["category_id"],
                        data["value"],
                        data["status"],
                        record_id,
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise ConflictError("Запис із таким code вже існує") from exc
        updated = _fetch_record(connection, record_id)
    if updated is None:
        raise NotFoundError("Запис не знайдено")
    return updated


def delete_record(record_id: int) -> None:
    """Delete an existing record."""
    with closing(get_connection()) as connection:
        if _fetch_record(connection, record_id) is None:
            raise NotFoundError("Запис не знайдено")
        with connection:
            connection.execute("DELETE FROM records WHERE id = ?", (record_id,))


def bulk_create_records(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Create a batch of records in one transaction."""
    if not items:
        return []

    with closing(get_connection()) as connection:
        category_ids = {item["category_id"] for item in items}
        placeholders = ", ".join("?" for _ in category_ids)
        rows = connection.execute(
            f"SELECT id FROM categories WHERE id IN ({placeholders})",
            tuple(category_ids),
        ).fetchall()
        missing = category_ids - {row["id"] for row in rows}
        if missing:
            raise NotFoundError("Категорію з пакета не знайдено")

        codes = [item["code"] for item in items]
        if len(codes) != len(set(codes)):
            raise ConflictError("Пакет містить повторювані code")
        placeholders = ", ".join("?" for _ in codes)
        rows = connection.execute(
            f"SELECT code FROM records WHERE code IN ({placeholders})",
            tuple(codes),
        ).fetchall()
        if rows:
            raise ConflictError("Деякі code пакета вже існують у базі")

        created_ids: list[int] = []
        try:
            with connection:
                for item in items:
                    cursor = connection.execute(
                        "INSERT INTO records "
                        "(code, title, category_id, value, status) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (
                            item["code"],
                            item["title"],
                            item["category_id"],
                            item["value"],
                            item["status"],
                        ),
                    )
                    created_ids.append(cursor.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise ConflictError("Пакет порушує обмеження бази") from exc

        created = [_fetch_record(connection, item_id) for item_id in created_ids]
    return [item for item in created if item is not None]
