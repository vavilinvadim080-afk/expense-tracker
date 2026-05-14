"""Генерация синтетического набора расходов для тестирования приложения.

На выходе получается .xlsx-файл с колонками:
    date | amount | category | description

Характеристики набора:
    * период 18 месяцев: октябрь 2024 г. — апрель 2026 г.;
    * 8 категорий с разным среднемесячным бюджетом;
    * ~800 транзакций, распределённых так, чтобы проявлялась сезонность
      (декабрьские пики, летний спад);
    * детерминизм обеспечивается random.seed(42).

Скрипт полностью самодостаточен: запуск `python scripts/generate_test_data.py`
положит файл в ./data/test_expenses.xlsx.
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd


random.seed(42)

# Категория → (средняя сумма траты, ~количество трат в месяц, базовый шаблон описания)
CATEGORIES = {
    "Продукты":    (850,  22, ["Магазин у дома", "Пятёрочка", "ВкусВилл", "Лента", "Перекрёсток"]),
    "Транспорт":   (90,   35, ["Метро", "Автобус", "Такси", "Самокат", "Электричка"]),
    "Кафе":        (750,  10, ["Кофе с собой", "Бизнес-ланч", "Пекарня", "Бар с друзьями", "Доставка"]),
    "Развлечения": (1400,  4, ["Кино", "Концерт", "Боулинг", "Выставка", "Книжный"]),
    "Коммуналка":  (5500,  1, ["Оплата ЖКХ", "Интернет", "Мобильная связь"]),
    "Одежда":      (3000,  2, ["Кроссовки", "Футболка", "Куртка", "Джинсы"]),
    "Здоровье":    (1200,  2, ["Аптека", "Приём врача", "Витамины", "Анализы"]),
    "Подписки":    (350,   3, ["Яндекс.Плюс", "Spotify", "Облако", "IDE"]),
}

# Сезонный множитель (ось — месяц: 1..12). Декабрь — пик подарков и НГ.
SEASONALITY = {
    1: 0.85, 2: 0.95, 3: 1.00, 4: 1.00, 5: 1.05, 6: 0.90,
    7: 0.85, 8: 0.95, 9: 1.05, 10: 1.10, 11: 1.15, 12: 1.45,
}


def month_iter(start: datetime, end: datetime):
    """Итерирует по первым числам месяцев включительно."""
    cur = start.replace(day=1)
    while cur <= end:
        yield cur
        # переход к следующему месяцу
        if cur.month == 12:
            cur = cur.replace(year=cur.year + 1, month=1)
        else:
            cur = cur.replace(month=cur.month + 1)


def random_day_in_month(year: int, month: int) -> int:
    """Случайный день в пределах реального числа дней месяца."""
    if month == 12:
        next_month = datetime(year + 1, 1, 1)
    else:
        next_month = datetime(year, month + 1, 1)
    last_day = (next_month - timedelta(days=1)).day
    return random.randint(1, last_day)


def generate(start: datetime, end: datetime) -> pd.DataFrame:
    rows: list[dict] = []
    for month_start in month_iter(start, end):
        seasonal = SEASONALITY[month_start.month]
        for category, (avg_amount, base_count, templates) in CATEGORIES.items():
            # Количество трат в этом месяце: базовое * сезонный коэфф. * шум
            count = max(0, int(round(base_count * seasonal * random.uniform(0.85, 1.15))))
            for _ in range(count):
                day = random_day_in_month(month_start.year, month_start.month)
                # Сумма: нормальный шум вокруг среднего
                amount = max(30, round(random.gauss(avg_amount, avg_amount * 0.25), 2))
                rows.append({
                    "date": datetime(month_start.year, month_start.month, day),
                    "amount": amount,
                    "category": category,
                    "description": random.choice(templates),
                })
    df = pd.DataFrame(rows).sort_values("date").reset_index(drop=True)
    return df


def main():
    start = datetime(2024, 10, 1)
    end   = datetime(2026, 4, 30)
    df = generate(start, end)

    out_dir = Path(__file__).resolve().parent.parent / "data"
    out_dir.mkdir(exist_ok=True)
    out_path = out_dir / "test_expenses.xlsx"
    df.to_excel(out_path, index=False)

    print(f"Сгенерировано строк: {len(df)}")
    print(f"Файл: {out_path}")
    print("По категориям:")
    print(df.groupby("category")["amount"].agg(["count", "sum"]).round(0))


if __name__ == "__main__":
    main()
