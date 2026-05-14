"""Главный файл FastAPI-приложения «Веб-трекер расходов».

Архитектура:
    * FastAPI — веб-фреймворк, слой REST API;
    * SQLAlchemy + PostgreSQL — слой хранения данных;
    * Jinja2 + StaticFiles — слой представления (рендер HTML-страницы
      и отдача CSS/JS).

Группы эндпоинтов:
    1. Веб-интерфейс   : GET /            → index.html
    2. CRUD расходов   : POST/GET/DELETE /expenses
    3. Импорт из Excel : POST /expenses/import_excel
    4. Бюджеты         : POST/GET/DELETE /budgets
    5. Аналитика       : /analytics/...
"""
from pathlib import Path

from fastapi import FastAPI, Depends, HTTPException, Request, UploadFile, File
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, desc
from sqlalchemy.orm import Session

from . import models, schemas
from .database import engine, SessionLocal
from .excel_import import import_expenses_from_bytes


models.Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Веб-трекер расходов",
    description="Курсовая работа: REST API + веб-интерфейс для учёта и аналитики расходов",
    version="1.0.0",
)

BASE_DIR = Path(__file__).resolve().parent
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


def get_db():
    """Фабрика сессии БД для Depends.

    Открывает сессию на время одного запроса и гарантированно
    закрывает её в finally, даже если внутри возникло исключение.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ---------- Веб-интерфейс ----------

@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    """Главная страница: возвращает HTML с формами и графиками."""
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/api", tags=["service"])
def api_info():
    """Сервисный ответ со списком эндпоинтов."""
    return {
        "message": "API трекера расходов",
        "endpoints": [
            "/expenses", "/expenses/import_excel",
            "/budgets",
            "/analytics/total_by_category",
            "/analytics/total_expenses",
            "/analytics/average_expense",
            "/analytics/total_by_month",
            "/analytics/top_expenses",
            "/analytics/budget_status",
            "/docs",
        ],
    }


# ---------- CRUD расходов ----------

@app.post("/expenses", response_model=schemas.ExpenseResponse, tags=["expenses"])
def create_expense(expense: schemas.ExpenseCreate, db: Session = Depends(get_db)):
    """Добавить один расход."""
    db_expense = models.Expense(**expense.model_dump())
    db.add(db_expense)
    db.commit()
    db.refresh(db_expense)
    return db_expense


@app.get("/expenses/", response_model=list[schemas.ExpenseResponse], tags=["expenses"])
def read_expenses(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    """Список расходов с пагинацией (по умолчанию первые 100, новые сверху)."""
    return (
        db.query(models.Expense)
        .order_by(desc(models.Expense.date))
        .offset(skip).limit(limit).all()
    )


@app.delete("/expenses", tags=["expenses"])
def delete_all_expenses(db: Session = Depends(get_db)):
    """Массовое удаление ВСЕХ расходов (очистка таблицы).

    Полезно при сбросе демонстрационных данных после импорта Excel.
    Бюджеты не трогает — они живут в отдельной таблице.
    Возвращает количество удалённых записей.
    """
    deleted = db.query(models.Expense).delete(synchronize_session=False)
    db.commit()
    return {"deleted": deleted}


@app.delete("/expenses/{expense_id}", tags=["expenses"])
def delete_expense(expense_id: int, db: Session = Depends(get_db)):
    """Удалить расход по id. Если не найден — HTTP 404."""
    expense = db.query(models.Expense).filter(models.Expense.id == expense_id).first()
    if expense is None:
        raise HTTPException(status_code=404, detail="Expense not found")
    db.delete(expense)
    db.commit()
    return {"message": f"Expense {expense_id} deleted successfully"}


# ---------- Импорт Excel ----------

@app.post("/expenses/import_excel", response_model=schemas.ImportResult, tags=["expenses"])
async def import_excel(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """Массовый импорт расходов из .xlsx-файла.

    Файл должен содержать колонки date / amount / category
    и необязательно description. Каждая валидная строка превращается
    в запись таблицы expenses, битые строки пропускаются и попадают
    в отчёт об ошибках.
    """
    if not file.filename.lower().endswith((".xlsx", ".xls")):
        raise HTTPException(status_code=400, detail="Ожидается файл .xlsx или .xls")
    content = await file.read()
    result = import_expenses_from_bytes(content, db)
    return result


# ---------- CRUD бюджетов ----------

@app.post("/budgets", response_model=schemas.BudgetResponse, tags=["budgets"])
def create_budget(budget: schemas.BudgetCreate, db: Session = Depends(get_db)):
    """Создать или обновить месячный лимит по категории.

    Если для пары (категория, период) уже есть запись — обновляем limit_amount,
    чтобы не плодить дубликаты при повторном сохранении из UI.
    """
    existing = (
        db.query(models.Budget)
        .filter(models.Budget.category == budget.category,
                models.Budget.period == budget.period)
        .first()
    )
    if existing:
        existing.limit_amount = budget.limit_amount
        db.commit()
        db.refresh(existing)
        return existing

    db_budget = models.Budget(**budget.model_dump())
    db.add(db_budget)
    db.commit()
    db.refresh(db_budget)
    return db_budget


@app.get("/budgets", response_model=list[schemas.BudgetResponse], tags=["budgets"])
def list_budgets(db: Session = Depends(get_db)):
    """Список всех установленных бюджетов (свежие месяцы сверху)."""
    return db.query(models.Budget).order_by(desc(models.Budget.period)).all()


@app.delete("/budgets/{budget_id}", tags=["budgets"])
def delete_budget(budget_id: int, db: Session = Depends(get_db)):
    """Удалить бюджет по id."""
    budget = db.query(models.Budget).filter(models.Budget.id == budget_id).first()
    if budget is None:
        raise HTTPException(status_code=404, detail="Budget not found")
    db.delete(budget)
    db.commit()
    return {"message": f"Budget {budget_id} deleted successfully"}


# ---------- Аналитика ----------

@app.get("/analytics/total_by_category", tags=["analytics"])
def analytics_total_by_category(db: Session = Depends(get_db)):
    """Сумма расходов в разрезе категорий (для pie/bar-диаграммы)."""
    results = (
        db.query(
            models.Expense.category,
            func.sum(models.Expense.amount).label("total_amount"),
        )
        .group_by(models.Expense.category)
        .order_by(desc("total_amount"))
        .all()
    )
    return [{"category": r.category, "total_amount": r.total_amount} for r in results]


@app.get("/analytics/total_expenses", tags=["analytics"])
def analytics_total_expenses(db: Session = Depends(get_db)):
    """Общая сумма всех расходов."""
    total = db.query(func.coalesce(func.sum(models.Expense.amount), 0)).scalar()
    return {"total_expenses": total}


@app.get("/analytics/average_expense", tags=["analytics"])
def analytics_average_expense(db: Session = Depends(get_db)):
    """Средний чек — среднее арифметическое по полю amount."""
    average = db.query(func.coalesce(func.avg(models.Expense.amount), 0)).scalar()
    return {"average_expense": average}


@app.get("/analytics/total_by_month", tags=["analytics"])
def analytics_total_by_month(db: Session = Depends(get_db)):
    """Сумма расходов по месяцам (для линейного графика динамики)."""
    results = (
        db.query(
            func.extract("year", models.Expense.date).label("year"),
            func.extract("month", models.Expense.date).label("month_number"),
            func.sum(models.Expense.amount).label("total_amount"),
        )
        .group_by("year", "month_number")
        .order_by("year", "month_number")
        .all()
    )
    return [
        {"month": f"{int(r.year)}-{int(r.month_number):02d}",
         "total_amount": r.total_amount}
        for r in results
    ]


@app.get("/analytics/top_expenses", tags=["analytics"])
def analytics_top_expenses(limit: int = 5, db: Session = Depends(get_db)):
    """Топ-N самых дорогих трат (по умолчанию 5).

    Возвращает полные записи, чтобы фронт мог показать описание и дату.
    """
    rows = (
        db.query(models.Expense)
        .order_by(desc(models.Expense.amount))
        .limit(limit)
        .all()
    )
    return [
        {
            "id": r.id,
            "description": r.description,
            "amount": r.amount,
            "category": r.category,
            "date": r.date,
        }
        for r in rows
    ]


@app.get("/analytics/budget_status", tags=["analytics"])
def analytics_budget_status(period: str | None = None, db: Session = Depends(get_db)):
    """Сравнение бюджета и факта по категориям за указанный месяц.

    Если period не передан, берётся последний месяц, в котором есть расходы.
    Для каждой категории рассчитываются:
        spent        — сумма фактических трат;
        limit_amount — лимит из таблицы budgets (или None, если лимит не задан);
        status       — ok / warning / exceeded / no_budget:
            * exceeded  — факт превысил лимит;
            * warning   — факт >= 80 % лимита, но не превышен;
            * ok        — всё в пределах;
            * no_budget — лимит на эту категорию в этом месяце не задан.
    """
    # Если период не указан — определяем сами из БД
    if period is None:
        last_row = (
            db.query(
                func.extract("year", models.Expense.date).label("year"),
                func.extract("month", models.Expense.date).label("month_number"),
            )
            .order_by(desc(models.Expense.date))
            .first()
        )
        if last_row is None:
            return {"period": None, "rows": []}
        period = f"{int(last_row.year)}-{int(last_row.month_number):02d}"

    year_str, month_str = period.split("-")
    year, month = int(year_str), int(month_str)

    fact_rows = (
        db.query(
            models.Expense.category,
            func.sum(models.Expense.amount).label("spent"),
        )
        .filter(func.extract("year", models.Expense.date) == year)
        .filter(func.extract("month", models.Expense.date) == month)
        .group_by(models.Expense.category)
        .all()
    )
    fact_map = {r.category: float(r.spent) for r in fact_rows}

    budget_rows = (
        db.query(models.Budget).filter(models.Budget.period == period).all()
    )
    budget_map = {b.category: float(b.limit_amount) for b in budget_rows}

    categories = set(fact_map) | set(budget_map)
    result = []
    for cat in sorted(categories):
        spent = fact_map.get(cat, 0.0)
        limit = budget_map.get(cat)
        if limit is None:
            status = "no_budget"
        elif spent > limit:
            status = "exceeded"
        elif spent >= 0.8 * limit:
            status = "warning"
        else:
            status = "ok"
        result.append({
            "category": cat,
            "spent": spent,
            "limit_amount": limit,
            "status": status,
        })

    return {"period": period, "rows": result}
