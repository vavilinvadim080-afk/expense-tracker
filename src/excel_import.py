"""Импорт расходов из Excel-файла.

Формат ожидаемой таблицы:
    Колонки (регистр не важен, пробелы обрезаются):
        - date         : дата траты (YYYY-MM-DD или datetime)
        - amount       : сумма, число > 0
        - category     : категория, непустая строка
        - description  : комментарий (необязательно)

Модуль намеренно не привязан к FastAPI — принимает bytes и Session.
Это позволяет легко тестировать парсинг без HTTP-обвязки.
"""
from __future__ import annotations

from io import BytesIO
from typing import Iterable

import pandas as pd
from sqlalchemy.orm import Session

from . import models


REQUIRED_COLUMNS = ("date", "amount", "category")
OPTIONAL_COLUMNS = ("description",)


def _normalise_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Приводит имена колонок к нижнему регистру и убирает лишние пробелы."""
    df = df.copy()
    df.columns = [str(c).strip().lower() for c in df.columns]
    return df


def _validate_headers(df: pd.DataFrame) -> list[str]:
    """Возвращает список отсутствующих обязательных колонок."""
    return [c for c in REQUIRED_COLUMNS if c not in df.columns]


def import_expenses_from_bytes(file_bytes: bytes, db: Session) -> dict:

    try:
        df = pd.read_excel(BytesIO(file_bytes))
    except Exception as e:  # noqa: BLE001
        return {"inserted": 0, "skipped": 0, "errors": [f"Не удалось прочитать файл: {e}"]}

    df = _normalise_columns(df)
    missing = _validate_headers(df)
    if missing:
        return {"inserted": 0, "skipped": 0,
                "errors": [f"Отсутствуют обязательные колонки: {', '.join(missing)}"]}

    inserted = 0
    skipped = 0
    errors: list[str] = []
    new_expenses: list[models.Expense] = []

    for idx, row in df.iterrows():
        row_num = idx + 2  # +2 чтобы совпадало с номером строки в Excel (с шапкой)
        try:
            # --- дата ---
            raw_date = row["date"]
            if pd.isna(raw_date):
                raise ValueError("пустая дата")
            date_val = pd.to_datetime(raw_date).to_pydatetime()

            # --- сумма ---
            raw_amount = row["amount"]
            if pd.isna(raw_amount):
                raise ValueError("пустая сумма")
            amount_val = float(raw_amount)
            if amount_val <= 0:
                raise ValueError(f"сумма должна быть > 0 (получено {amount_val})")

            # --- категория ---
            raw_cat = row["category"]
            if pd.isna(raw_cat) or str(raw_cat).strip() == "":
                raise ValueError("пустая категория")
            category_val = str(raw_cat).strip()

            # --- описание (опционально) ---
            description_val = None
            if "description" in df.columns:
                raw_desc = row["description"]
                if not pd.isna(raw_desc):
                    description_val = str(raw_desc).strip() or None

            new_expenses.append(models.Expense(
                date=date_val,
                amount=amount_val,
                category=category_val,
                description=description_val,
            ))
            inserted += 1
        except Exception as e:  # noqa: BLE001
            skipped += 1
            errors.append(f"Строка {row_num}: {e}")

    if new_expenses:
        db.bulk_save_objects(new_expenses)
        db.commit()

    return {"inserted": inserted, "skipped": skipped, "errors": errors}
