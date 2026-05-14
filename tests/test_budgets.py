"""Тесты бюджетов и сравнения бюджет/факт."""


def test_create_and_list_budget(client):
    r = client.post("/budgets", json={
        "category": "Продукты", "period": "2026-04", "limit_amount": 15000,
    })
    assert r.status_code == 200
    data = r.json()
    assert data["id"] > 0

    all_budgets = client.get("/budgets").json()
    assert len(all_budgets) == 1


def test_budget_upsert_updates_existing(client):
    """Второе создание с той же парой (category, period) должно обновить лимит."""
    client.post("/budgets", json={
        "category": "Кафе", "period": "2026-04", "limit_amount": 3000,
    })
    client.post("/budgets", json={
        "category": "Кафе", "period": "2026-04", "limit_amount": 5000,
    })
    all_budgets = client.get("/budgets").json()
    assert len(all_budgets) == 1
    assert all_budgets[0]["limit_amount"] == 5000


def test_budget_status_exceeded_warning_ok(client):
    # Потратили больше, чем лимит
    client.post("/budgets", json={"category": "Кафе", "period": "2026-04", "limit_amount": 2000})
    client.post("/expenses", json={"amount": 3000, "category": "Кафе", "date": "2026-04-10"})

    # Лимит 5000, потратили 4500 — warning (≥ 80%)
    client.post("/budgets", json={"category": "Продукты", "period": "2026-04", "limit_amount": 5000})
    client.post("/expenses", json={"amount": 4500, "category": "Продукты", "date": "2026-04-05"})

    # Лимит 10000, потратили 3000 — ok
    client.post("/budgets", json={"category": "Транспорт", "period": "2026-04", "limit_amount": 10000})
    client.post("/expenses", json={"amount": 3000, "category": "Транспорт", "date": "2026-04-15"})

    # Без лимита
    client.post("/expenses", json={"amount": 500, "category": "Подписки", "date": "2026-04-20"})

    r = client.get("/analytics/budget_status?period=2026-04").json()
    statuses = {row["category"]: row["status"] for row in r["rows"]}
    assert statuses["Кафе"] == "exceeded"
    assert statuses["Продукты"] == "warning"
    assert statuses["Транспорт"] == "ok"
    assert statuses["Подписки"] == "no_budget"


def test_budget_status_auto_period(client):
    """Если period не передан — используется последний месяц с расходами."""
    client.post("/expenses", json={"amount": 100, "category": "X", "date": "2025-10-01"})
    client.post("/expenses", json={"amount": 200, "category": "X", "date": "2026-02-15"})
    r = client.get("/analytics/budget_status").json()
    assert r["period"] == "2026-02"


def test_invalid_period_format_rejected(client):
    """Pydantic-паттерн YYYY-MM должен отклонять мусор."""
    r = client.post("/budgets", json={
        "category": "Кафе", "period": "not-a-date", "limit_amount": 1000,
    })
    assert r.status_code == 422
