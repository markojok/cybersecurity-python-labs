"""HTML parsing for Laboratory Work 5."""

from __future__ import annotations

from typing import Any

from bs4 import BeautifulSoup

PRIMARY_COLUMNS = (
    "source_file",
    "card_index",
    "record_id",
    "observed_at",
    "group",
    "x",
    "y",
)


class PageStructureError(ValueError):
    """Raised when a page does not contain the expected measurement structure."""


def _text(element: Any) -> str:
    if element is None:
        return ""
    return element.get_text(" ", strip=True)


def _card_text(card: Any, selector: str) -> str:
    return _text(card.select_one(selector))


def _optional_attribute(element: Any, name: str) -> str:
    if element is None:
        return ""
    value = element.get(name)
    return value.strip() if isinstance(value, str) else ""


def parse_page(html: str, source_file: str) -> list[dict[str, Any]]:
    """Parse one HTML page and return its primary measurement records."""
    soup = BeautifulSoup(html, "html.parser")
    container = soup.select_one("main#measurements")
    if container is None:
        raise PageStructureError(
            f"У файлі {source_file} немає контейнера main#measurements."
        )

    cards = container.select("article.measurement")
    if not cards:
        raise PageStructureError(
            f"У файлі {source_file} немає карток article.measurement."
        )

    records: list[dict[str, Any]] = []
    for card_index, card in enumerate(cards, start=1):
        raw_id = card.get("data-id")
        record_id = raw_id.strip() if isinstance(raw_id, str) else ""
        records.append(
            {
                "source_file": source_file,
                "card_index": card_index,
                "record_id": record_id,
                "observed_at": _optional_attribute(card.select_one("time"), "datetime"),
                "group": _card_text(card, ".group"),
                "x": _card_text(card, ".x"),
                "y": _card_text(card, ".y"),
            }
        )
    return records
