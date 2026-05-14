"""Тесты CRUD-операций над расходами."""
from datetime import datetime


def test_create_and_read_expense(client):
    payload = {
        "amount": 499.90,
        "category": "Продукты",
        "description": "Тестовая покупка",
        "date": "2026-04-01T12:00:00",
    }
    r = client.post("/expenses", json=payload)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["id"] > 0
    assert data["amount"] == 499.90
    assert data["category"] == "Продукты"

    # Читаем список — там должен быть наш расход
    r2 = client.get("/expenses/")
    assert r2.status_code == 200
    items = r2.json()
    assert len(items) == 1
    assert items[0]["description"] == "Тестовая покупка"


def test_delete_expense(client):
    created = client.post(
        "/expenses",
        json={"amount": 100, "category": "Кафе", "date": "2026-03-10"},
    ).json()
    expense_id = created["id"]

    r = client.delete(f"/expenses/{expense_id}")
    assert r.status_code == 200

    # Повторное удаление — 404
    r2 = client.delete(f"/expenses/{expense_id}")
    assert r2.status_code == 404


def test_expense_validation_rejects_non_positive_amount(client):
    r = client.post(
        "/expenses",
        json={"amount": 0, "category": "Кафе"},
    )
    # Pydantic-валидация возвращает 422
    assert r.status_code == 422


def test_delete_all_expenses(client):
    """DELETE /expenses удаляет все записи и возвращает их количество."""
    for i in range(5):
        client.post(
            "/expenses",
            json={"amount": 100 + i, "category": "Кафе", "date": f"2026-03-0{i+1}"},
        )
    assert len(client.get("/expenses/").json()) == 5

    r = client.delete("/expenses")
    assert r.status_code == 200
    assert r.json() == {"deleted": 5}

    # После очистки список пустой, но роут всё ещё работает
    assert client.get("/expenses/").json() == []
    r2 = client.delete("/expenses")
    assert r2.json() == {"deleted": 0}


def test_delete_all_expenses_does_not_touch_budgets(client):
    """Массовое удаление расходов не должно трогать бюджеты."""
    client.post("/expenses", json={"amount": 500, "category": "X", "date": "2026-04-01"})
    client.post("/budgets", json={"category": "X", "period": "2026-04", "limit_amount": 1000})

    client.delete("/expenses")

    assert client.get("/expenses/").json() == []
    assert len(client.get("/budgets").json()) == 1


def test_expenses_sorted_by_date_desc(client):
    client.post("/expenses", json={"amount": 100, "category": "A", "date": "2026-01-01"})
    client.post("/expenses", json={"amount": 200, "category": "A", "date": "2026-03-01"})
    client.post("/expenses", json={"amount": 300, "category": "A", "date": "2026-02-01"})

    items = client.get("/expenses/").json()
    dates = [i["date"][:10] for i in items]
    assert dates == sorted(dates, reverse=True)
