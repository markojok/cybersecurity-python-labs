"""API routes for records."""

from __future__ import annotations

from typing import Annotated, Optional

from fastapi import APIRouter, Body, HTTPException, Path, Query, status

from labs.lab03 import repository
from labs.lab03.schemas import (
    RecordCreate,
    RecordRead,
    RecordReplace,
    Status,
)

router = APIRouter(prefix="/records", tags=["records"])

NOT_FOUND_RESPONSE = {"description": "Запис або категорію не знайдено"}
CONFLICT_RESPONSE = {"description": "Дублікат code або порушення обмежень"}


@router.get(
    "",
    response_model=list[RecordRead],
    summary="Отримати список записів із фільтрами",
)
def list_records(
    category_id: Annotated[Optional[int], Query(gt=0)] = None,
    status_filter: Annotated[Optional[Status], Query(alias="status")] = None,
    min_value: Annotated[Optional[int], Query(ge=0)] = None,
    q: Annotated[Optional[str], Query(min_length=1, max_length=120)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[dict]:
    return repository.list_records(
        category_id=category_id,
        status=status_filter,
        min_value=min_value,
        q=q,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/bulk",
    response_model=list[RecordRead],
    status_code=status.HTTP_201_CREATED,
    summary="Пакетно створити записи",
    responses={404: NOT_FOUND_RESPONSE, 409: CONFLICT_RESPONSE},
)
def bulk_create_records(
    items: Annotated[list[RecordCreate], Body(min_length=1, max_length=100)],
) -> list[dict]:
    payload = [item.model_dump() for item in items]
    try:
        return repository.bulk_create_records(payload)
    except repository.NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except repository.ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


@router.get(
    "/{record_id}",
    response_model=RecordRead,
    summary="Отримати запис за id",
    responses={404: NOT_FOUND_RESPONSE},
)
def get_record(record_id: Annotated[int, Path(gt=0)]) -> dict:
    record = repository.get_record(record_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Запис не знайдено",
        )
    return record


@router.post(
    "",
    response_model=RecordRead,
    status_code=status.HTTP_201_CREATED,
    summary="Створити запис",
    responses={404: NOT_FOUND_RESPONSE, 409: CONFLICT_RESPONSE},
)
def create_record(payload: RecordCreate) -> dict:
    try:
        return repository.create_record(payload.model_dump())
    except repository.NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except repository.ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


@router.put(
    "/{record_id}",
    response_model=RecordRead,
    summary="Повністю замінити змінювані поля запису",
    responses={404: NOT_FOUND_RESPONSE, 409: CONFLICT_RESPONSE},
)
def replace_record(
    payload: RecordReplace, record_id: Annotated[int, Path(gt=0)]
) -> dict:
    try:
        return repository.replace_record(record_id, payload.model_dump())
    except repository.NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except repository.ConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


@router.delete(
    "/{record_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Видалити запис",
    responses={404: NOT_FOUND_RESPONSE},
)
def delete_record(record_id: Annotated[int, Path(gt=0)]) -> None:
    try:
        repository.delete_record(record_id)
    except repository.NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
