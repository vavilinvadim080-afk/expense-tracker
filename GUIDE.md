# Руководство по приложению Expense Tracker

Подробное руководство: как поднять проект с нуля, как им пользоваться,
какие ручки есть у API, как починить типичные ошибки и как расширять
код под свои нужды.

Для минимального «как установить и запустить» смотри [README.md](README.md).

---

## 1. Что это и из чего состоит

Expense Tracker — трёхзвенное веб-приложение для учёта личных расходов
с аналитикой и контролем бюджетов.

- **Клиент (браузер)**: одна HTML-страница с CSS Grid и ванильным JS,
  четыре графика рисуются через Chart.js (подключён по CDN).
- **Сервер**: FastAPI-приложение, отдаёт HTML (Jinja2) и JSON-API.
- **Хранилище**: PostgreSQL (в проде) или SQLite (в тестах).

```
Браузер ──HTTP──▶ FastAPI (uvicorn)
                    │
                    ├── шаблоны (Jinja2) + static
                    │
                    └── SQLAlchemy 2.0 ──▶ PostgreSQL
```

Все роуты регистрируются в одном файле `src/app.py`. Логика импорта
Excel вынесена в `src/excel_import.py` — её можно протестировать
без HTTP-обвязки.

---

## 2. Требования

- **Python 3.11+** (проверялся на 3.11 и 3.12; 3.10 — не пробовал)
- **PostgreSQL 14+** — для полноценного запуска. В тестах не нужен:
  pytest поднимает SQLite в памяти.
- **Современный браузер** с поддержкой ES2017+ (Chrome, Firefox, Safari,
  Edge последних двух лет). Chart.js подтягивается с CDN, поэтому нужен
  интернет при первом открытии страницы.
- Для разработки удобно: VS Code с расширением Python, DBeaver или
  pgAdmin для просмотра БД.

---

## 3. Установка и первый запуск

### 3.1. Клонировать и войти в папку проекта

```bash
cd expense-tracker
```

### 3.2. Создать и активировать виртуальное окружение

Linux / macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

### 3.3. Установить зависимости

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

Если при установке `psycopg2-binary` возникают проблемы на Apple
Silicon — поставь системный `libpq` (`brew install libpq`) или перейди
на `psycopg[binary]` v3.

### 3.4. Поднять PostgreSQL и создать базу

```sql
-- В psql
CREATE USER expense_user WITH PASSWORD 'expense_user_password123';
CREATE DATABASE expense_tracker OWNER expense_user;
GRANT ALL PRIVILEGES ON DATABASE expense_tracker TO expense_user;
```

Пароль и имя пользователя — как в `.env`. Если меняешь — правь
и `.env`, и БД синхронно.

### 3.5. Настроить окружение

Файл `.env` в корне `expense-tracker/`:

```
DATABASE_URL=postgresql+psycopg2://expense_user:expense_user_password123@localhost:5432/expense_tracker
SECRET_KEY=any-long-random-string
```

`SECRET_KEY` сейчас нигде не используется, зарезервирован под будущую
аутентификацию — можно оставить любую строку.

### 3.6. Накатить миграции

```bash
alembic upgrade head
```

Создадутся две таблицы: `expenses` и `budgets`. Если видишь ошибку
подключения — проверь `DATABASE_URL` и что PostgreSQL запущен.

### 3.7. (Опционально) Загрузить тестовые данные

Есть готовый скрипт, который генерирует реалистичный Excel
(1572 записи за 19 месяцев, с сезонностью).

```bash
python scripts/generate_test_data.py
```

Файл сохранится в `data/test_expenses.xlsx`. Дальше его можно скормить
приложению через UI (см. §5.2) или через API.

### 3.8. Старт сервера

```bash
uvicorn src.app:app --reload
```

Открыть в браузере:

- Дашборд: <http://localhost:8000/>
- Swagger UI (автодока API): <http://localhost:8000/docs>
- Schema: <http://localhost:8000/openapi.json>

---

## 4. Краткий тур по интерфейсу

Главная страница — одна, адаптивная. На узких экранах (< 900 px) всё
перестраивается в одну колонку.

**Шапка** — две KPI-карточки: общая сумма расходов и средний чек.

**Раздел «Добавить расход»** — форма с четырьмя полями: дата, сумма,
категория, описание. Описание необязательно. Сумма должна быть больше
нуля (иначе сервер вернёт 422 и JS покажет ошибку в `alert`).

**Раздел «Импорт из Excel»** — input файла + кнопка. Файл должен быть
`.xlsx` (см. §5).

**Раздел «Бюджеты»** — форма добавления/обновления лимита и таблица
статусов. Период задаётся в формате `YYYY-MM` (2026-04). Сохранение по
паре `(категория, период)` — если уже есть запись, лимит обновится.

**Четыре графика** рисуются автоматически:

- **Расходы по категориям** — doughnut по всем транзакциям.
- **Динамика по месяцам** — линейный график за всю историю.
- **Топ-5 самых дорогих трат** — горизонтальные бары.
- **Бюджет vs факт** — таблица с прогресс-барами и статусами:
  - `ok` — потрачено < 80 % лимита (зелёный),
  - `warning` — 80 – 100 % (жёлтый),
  - `exceeded` — > 100 % (красный),
  - `no_budget` — категория без лимита (серый).

Все секции обновляются после любого действия через единую функцию
`refreshAll()`, запускающую шесть fetch-запросов параллельно
(`Promise.all`). Если какой-то запрос упадёт — остальные всё равно
отрисуются.

---

## 5. Импорт из Excel — правила

### 5.1. Формат файла

Обязательные колонки (регистр заголовков игнорируется,
пробелы обрезаются):

| Колонка | Тип | Требование |
|---|---|---|
| `date` | `YYYY-MM-DD` или datetime | обязательна, не пустая |
| `amount` | число | обязательна, > 0 |
| `category` | строка | обязательна, не пустая |
| `description` | строка | опционально |

Любые лишние колонки просто игнорируются. Заголовки
`Date` / `AMOUNT` / `Category` тоже валидны.

### 5.2. Через UI

На главной нажми «Выбрать файл» → выбери `.xlsx` → «Импортировать».
После окончания появится `alert` вида
`Импорт: inserted=1570, skipped=2, errors=2` — числа зависят от файла.

### 5.3. Через API (curl)

```bash
curl -X POST http://localhost:8000/expenses/import_excel \
     -F "file=@data/test_expenses.xlsx"
```

Ответ:

```json
{
  "inserted": 1570,
  "skipped": 2,
  "errors": [
    "Строка 42: сумма должна быть > 0 (получено -50.0)",
    "Строка 108: пустая категория"
  ]
}
```

### 5.4. Что считается ошибкой

| Причина | Эффект |
|---|---|
| Нет колонки `date` / `amount` / `category` | весь файл отклонён, ни одной записи не вставится |
| Расширение не `.xlsx` | HTTP 400 |
| `amount <= 0` | строка пропущена, добавлено сообщение |
| Пустая дата / сумма / категория | строка пропущена |
| Нечитаемый файл (битый zip) | 0 вставок, одна общая ошибка |

Валидные строки из того же файла попадут в БД даже если часть строк
битая — обработка идёт построчно.

---

## 6. Работа через API напрямую

Все ответы — JSON. Никакой аутентификации сейчас нет (курсовая —
локально). Swagger UI по `/docs` — самый быстрый способ потыкать.

### 6.1. Расходы

```bash
# Создать
curl -X POST http://localhost:8000/expenses \
     -H "Content-Type: application/json" \
     -d '{"amount":450,"category":"Кафе","description":"обед","date":"2026-04-15"}'

# Список
curl http://localhost:8000/expenses/

# Удалить
curl -X DELETE http://localhost:8000/expenses/42
```

Поле `date` опционально — если не передать, проставится `NOW()` на
стороне БД.

### 6.2. Бюджеты

```bash
# Создать или обновить лимит (upsert по category+period)
curl -X POST http://localhost:8000/budgets \
     -H "Content-Type: application/json" \
     -d '{"category":"Продукты","period":"2026-04","limit_amount":15000}'

# Список
curl http://localhost:8000/budgets

# Удалить
curl -X DELETE http://localhost:8000/budgets/3
```

Поле `period` обязано быть строго `YYYY-MM` — иначе Pydantic вернёт 422.

### 6.3. Аналитика

| Метод | Путь | Возвращает |
|---|---|---|
| GET | `/analytics/total_expenses` | `{"total_expenses": 312450.5}` |
| GET | `/analytics/average_expense` | `{"average_expense": 398.12}` |
| GET | `/analytics/total_by_category` | `[{"category":"...","total":...}, ...]` |
| GET | `/analytics/total_by_month` | `[{"month":"2026-04","total":...}, ...]` |
| GET | `/analytics/top_expenses?limit=5` | пять самых дорогих трат |
| GET | `/analytics/budget_status?period=2026-04` | `{"period":"...","rows":[...]}` |

У `budget_status`: если `period` не передан, берётся последний месяц,
в котором есть расходы. Каждая строка включает `spent`, `limit`,
`ratio`, `status`.

---

## 7. Тесты

Тесты используют pytest и FastAPI TestClient. Внешняя БД не нужна:
`conftest.py` подменяет зависимость `get_db` на in-memory SQLite и
создаёт свежую схему для каждого теста.

```bash
# Все тесты (21 штук)
pytest -q

# Только про бюджеты
pytest tests/test_budgets.py -v

# С выводом print
pytest -s tests/test_excel_import.py::test_import_happy_path
```

Если всё зелёное — увидишь `21 passed in <1s`.

### 7.1. Что тестируется

- CRUD расходов (`test_expenses.py`) — создание, листинг, удаление, 404.
- Все аналитические эндпоинты (`test_analytics.py`) — включая пустые данные.
- CRUD бюджетов + upsert + статусы (`test_budgets.py`).
- Импорт Excel: happy path, пропуск битых строк, отказ при
  неправильном расширении, нечувствительность к регистру, отсутствие
  обязательных колонок (`test_excel_import.py`).

---

## 8. Устранение неполадок

### «Сервер не стартует: psycopg2.OperationalError: could not connect»
PostgreSQL не запущен или `DATABASE_URL` неверный. Проверь:

```bash
pg_isready -h localhost -p 5432
psql -U expense_user -d expense_tracker -h localhost -c '\dt'
```

### «alembic: ModuleNotFoundError: No module named 'src'»
Запуск должен быть из корня `expense-tracker/` (там, где `alembic.ini`).

### «Импорт вернул `inserted=0, skipped=N`»
Значит, все строки битые. Открой ответ — в `errors` подробно написано,
что не так. Частая причина: `date` как «25.04.2026» — pandas такое
читает, но проверь, что это не строка с лишними пробелами.

### «В интерфейсе графики пустые»
У тебя нет расходов в БД. Импортируй `test_expenses.xlsx` или добавь
несколько записей руками.

### «На Windows не активируется venv»
PowerShell блокирует скрипты по умолчанию. Разрешить текущему
пользователю:

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

### «Тесты падают с disk I/O error»
Значит, `DATABASE_URL` подхватился из `.env` вместо `conftest.py`.
Проверь, что `conftest.py` первым строкой делает
`os.environ["DATABASE_URL"] = "sqlite:///:memory:"`. Очисти кэш:
`find . -name __pycache__ -exec rm -rf {} +`.

---

## 9. Как расширять

### 9.1. Добавить новое поле к расходу

1. `src/models.py` — добавить колонку в `Expense`.
2. `src/schemas.py` — добавить поле в `ExpenseBase`.
3. `alembic revision --autogenerate -m "add field"` + `upgrade head`.
4. В UI: добавить `input` в форму и поле в таблицу (`src/templates/index.html`), обработать в JS.

### 9.2. Добавить новую аналитику

1. Написать SQL-запрос в `src/app.py` (функция-хендлер).
2. Добавить тест в `tests/test_analytics.py`.
3. Нарисовать виджет в шаблоне + fetch-вызов в `src/static/app.js`.

### 9.3. Поменять палитру / стили

Всё в `src/static/styles.css`. Базовые цвета — CSS-переменные в `:root`
(`--primary`, `--success`, `--danger`). Для графиков цвета заданы
массивами в `src/static/app.js` — их тоже можно унифицировать через
CSS-переменные, если хочется.

---

## 10. Структура репозитория

```
expense-tracker/
├── README.md                  ← короткое описание + запуск
├── GUIDE.md                   ← этот файл
├── requirements.txt
├── .env                       ← локальные секреты (в .gitignore)
├── .gitignore
├── alembic.ini                ← конфиг миграций
├── alembic/
│   ├── env.py
│   └── versions/              ← сами миграции
├── data/
│   └── test_expenses.xlsx     ← сгенерированные тестовые данные
├── scripts/
│   └── generate_test_data.py  ← детерминированный генератор (seed=42)
├── src/
│   ├── app.py                 ← FastAPI + все роуты
│   ├── database.py            ← engine + SessionLocal
│   ├── models.py              ← SQLAlchemy-модели
│   ├── schemas.py             ← Pydantic-схемы запросов/ответов
│   ├── excel_import.py        ← парсер .xlsx (без HTTP)
│   ├── templates/
│   │   └── index.html         ← Jinja2-шаблон дашборда
│   └── static/
│       ├── styles.css
│       └── app.js
└── tests/                     ← pytest, 21 тест
    ├── conftest.py            ← фикстуры: in-memory SQLite + TestClient
    ├── test_expenses.py
    ├── test_analytics.py
    ├── test_budgets.py
    └── test_excel_import.py
```

---

Если что-то не работает и в §8 ответа нет — смотри логи uvicorn
(ошибки SQLAlchemy очень подробные) и DevTools браузера (вкладка
Network → красные запросы к `/expenses`, `/analytics/*`). Почти всегда
причина либо в `.env`, либо в невыполненной миграции.
