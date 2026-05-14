"""Тесты импорта расходов из Excel."""
from io import BytesIO

import pandas as pd


def _build_xlsx(rows: list[dict]) -> bytes:
    """Собирает в памяти .xlsx из словарей."""
    df = pd.DataFrame(rows)
    buf = BytesIO()
    df.to_excel(buf, index=False)
    return buf.getvalue()


def test_import_happy_path(client):
    xlsx = _build_xlsx([
        {"date": "2026-04-01", "amount": 500, "category": "Продукты", "description": "Хлеб"},
        {"date": "2026-04-02", "amount": 120, "category": "Транспорт", "description": "Метро"},
        {"date": "2026-04-03", "amount": 800, "category": "Кафе",     "description": None},
    ])
    r = client.post(
        "/expenses/import_excel",
        files={"file": ("data.xlsx", xlsx,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["inserted"] == 3
    assert res["skipped"] == 0
    assert res["errors"] == []

    # Эти же расходы попали в БД
    data = client.get("/expenses/").json()
    assert len(data) == 3


def test_import_skips_bad_rows_and_reports_errors(client):
    xlsx = _build_xlsx([
        {"date": "2026-04-01", "amount":  500, "category": "Продукты"},    # OK
        {"date": "2026-04-02", "amount":    0, "category": "Продукты"},    # плохо: сумма <=0
        {"date": None,         "amount":  100, "category": "Продукты"},    # плохо: нет даты
        {"date": "2026-04-04", "amount": None, "category": "Продукты"},    # плохо: нет суммы
        {"date": "2026-04-05", "amount":  300, "category": None},          # плохо: нет категории
        {"date": "2026-04-06", "amount":  200, "category": "Транспорт"},   # OK
    ])
    r = client.post(
        "/expenses/import_excel",
        files={"file": ("data.xlsx", xlsx,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    res = r.json()
    assert res["inserted"] == 2
    assert res["skipped"] == 4
    assert len(res["errors"]) == 4
    # БД содержит только валидные
    assert len(client.get("/expenses/").json()) == 2


def test_import_wrong_extension_rejected(client):
    r = client.post(
        "/expenses/import_excel",
        files={"file": ("data.csv", b"x,y,z", "text/csv")},
    )
    assert r.status_code == 400


def test_import_missing_required_column(client):
    xlsx = _build_xlsx([{"amount": 100, "category": "Кафе"}])  # нет date
    r = client.post(
        "/expenses/import_excel",
        files={"file": ("data.xlsx", xlsx,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    res = r.json()
    assert res["inserted"] == 0
    assert any("date" in e for e in res["errors"])


def test_import_header_case_insensitive(client):
    xlsx = _build_xlsx([
        {"DATE": "2026-04-01", "Amount": 500, "Category": "Продукты"},
    ])
    r = client.post(
        "/expenses/import_excel",
        files={"file": ("data.xlsx", xlsx,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert r.json()["inserted"] == 1
