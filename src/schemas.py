from pydantic import BaseModel, ConfigDict, Field
from typing import Optional
from datetime import datetime


class ExpenseBase(BaseModel):
    amount: float = Field(..., gt=0, description="Сумма расхода, должна быть больше нуля")
    category: str = Field(..., min_length=1, description="Категория расхода")
    description: Optional[str] = Field(None, description="Комментарий к трате")


class ExpenseCreate(ExpenseBase):
    date: Optional[datetime] = None


class ExpenseResponse(ExpenseBase):
    id: int
    date: datetime
    model_config = ConfigDict(from_attributes=True)


class BudgetBase(BaseModel):
    category: str = Field(..., min_length=1)
    period: str = Field(..., pattern=r"^\d{4}-(0[1-9]|1[0-2])$",
                        description="Период в формате YYYY-MM, например 2026-04")
    limit_amount: float = Field(..., gt=0)


class BudgetCreate(BudgetBase):
    pass


class BudgetResponse(BudgetBase):
    id: int
    model_config = ConfigDict(from_attributes=True)


class ImportResult(BaseModel):
    inserted: int = Field(..., description="Сколько строк успешно добавлено в БД")
    skipped: int = Field(..., description="Сколько строк пропущено из-за ошибок")
    errors: list[str] = Field(default_factory=list,
                              description="Список сообщений об ошибках (номер строки + причина)")
