# Expense Tracker

Веб-приложение для отслеживания и аналитики расходов. Курсовая работа
по дисциплине «Программирование и алгоритмизация», группа ИТУ-23.

## Стек

- **Backend**: FastAPI, SQLAlchemy 2.0, Pydantic 2, PostgreSQL (в тестах — SQLite in-memory)
- **Frontend**: серверный рендер на Jinja2, vanilla JavaScript, Chart.js (через CDN)
- **Миграции**: Alembic
- **Импорт**: pandas + openpyxl (файлы Excel .xlsx)
- **Тесты**: pytest + FastAPI TestClient

## Структура

```
expense-tracker/
├── alembic/            # Миграции БД
├── data/               # test_expenses.xlsx (1572 записи за 19 месяцев)
├── scripts/            # generate_test_data.py — скрипт генерации тестовых данных
├── src/
│   ├── app.py          # FastAPI-приложение + все роуты
│   ├── database.py     # SQLAlchemy engine + SessionLocal
│   ├── models.py       # ORM-модели Expense, Budget
│   ├── schemas.py      # Pydantic-схемы
│   ├── excel_import.py # Логика импорта из .xlsx
│   ├── templates/      # Jinja2: index.html
│   └── static/         # styles.css, app.js
└── tests/              # pytest: 21 тест
```

## Запуск

```bash
# 1. Окружение
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. Настроить БД в .env
# DATABASE_URL=postgresql://user:pass@localhost:5432/expenses

# 3. Миграции
alembic upgrade head

# 4. (опционально) Загрузить тестовые данные
python scripts/generate_test_data.py
# Получится data/test_expenses.xlsx, загрузить через UI кнопкой «Импорт из Excel».

# 5. Старт
uvicorn src.app:app --reload
# UI:       http://localhost:8000/
# OpenAPI:  http://localhost:8000/docs
```

## Тесты

```bash
pytest -q
```

Тесты используют in-memory SQLite (никакой внешней БД не требуется) и
перекрывают CRUD расходов, CRUD бюджетов, все аналитические эндпоинты,
импорт Excel (happy-path, ошибки, регистр заголовков, неверное расширение).

## Эндпоинты

| Метод | Путь | Описание |
|-------|------|----------|
| GET | `/` | UI — дашборд |
| POST / GET / DELETE | `/expenses` | CRUD расходов |
| POST | `/expenses/import_excel` | Импорт расходов из .xlsx |
| POST / GET / DELETE | `/budgets` | CRUD бюджетов (upsert по `(category, period)`) |
| GET | `/analytics/total_expenses` | Общая сумма |
| GET | `/analytics/average_expense` | Средний чек |
| GET | `/analytics/total_by_category` | Суммы по категориям |
| GET | `/analytics/total_by_month` | Динамика по месяцам |
| GET | `/analytics/top_expenses?limit=5` | Топ самых дорогих трат |
| GET | `/analytics/budget_status?period=YYYY-MM` | Сравнение «бюджет vs факт» |
