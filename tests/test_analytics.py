"""Тесты аналитических эндпоинтов."""


def _seed(client):
    """Заполняет БД небольшим набором трат для аналитики."""
    data = [
        # category, amount, date
        ("Продукты",    500, "2026-01-05"),
        ("Продукты",    700, "2026-01-20"),
        ("Транспорт",   100, "2026-01-10"),
        ("Продукты",   1200, "2026-02-01"),
        ("Кафе",       3000, "2026-02-15"),
        ("Транспорт",   200, "2026-02-20"),
        ("Кафе",       1500, "2026-03-01"),
    ]
    for cat, amount, date in data:
        client.post("/expenses", json={"amount": amount, "category": cat, "date": date})


def test_total_expenses(client):
    _seed(client)
    r = client.get("/analytics/total_expenses")
    assert r.status_code == 200
    assert r.json()["total_expenses"] == 500 + 700 + 100 + 1200 + 3000 + 200 + 1500


def test_average_expense(client):
    _seed(client)
    r = client.get("/analytics/average_expense").json()
    expected = (500 + 700 + 100 + 1200 + 3000 + 200 + 1500) / 7
    assert abs(r["average_expense"] - expected) < 1e-6


def test_total_by_category(client):
    _seed(client)
    r = client.get("/analytics/total_by_category").json()
    by_cat = {row["category"]: row["total_amount"] for row in r}
    assert by_cat["Продукты"] == 2400
    assert by_cat["Транспорт"] == 300
    assert by_cat["Кафе"] == 4500


def test_total_by_month(client):
    _seed(client)
    r = client.get("/analytics/total_by_month").json()
    by_month = {row["month"]: row["total_amount"] for row in r}
    assert by_month["2026-01"] == 1300
    assert by_month["2026-02"] == 4400
    assert by_month["2026-03"] == 1500
    # Сортировка по возрастанию
    assert list(by_month.keys()) == ["2026-01", "2026-02", "2026-03"]


def test_top_expenses_default_limit(client):
    _seed(client)
    r = client.get("/analytics/top_expenses").json()
    assert len(r) == 5
    amounts = [x["amount"] for x in r]
    assert amounts == sorted(amounts, reverse=True)
    assert amounts[0] == 3000  # самая дорогая


def test_top_expenses_custom_limit(client):
    _seed(client)
    r = client.get("/analytics/top_expenses?limit=2").json()
    assert len(r) == 2
    assert r[0]["amount"] == 3000
    assert r[1]["amount"] == 1500


def test_empty_state_no_crash(client):
    """Аналитика не должна падать на пустой БД."""
    assert client.get("/analytics/total_expenses").json() == {"total_expenses": 0}
    assert client.get("/analytics/average_expense").json() == {"average_expense": 0}
    assert client.get("/analytics/total_by_category").json() == []
    assert client.get("/analytics/total_by_month").json() == []
    assert client.get("/analytics/top_expenses").json() == []
