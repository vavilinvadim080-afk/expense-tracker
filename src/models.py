from sqlalchemy import Column, Integer, String, DateTime, Float, UniqueConstraint
from sqlalchemy.sql import func
from .database import Base


class Expense(Base):
    
    __tablename__ = "expenses"

    id = Column(Integer, primary_key=True, index=True)
    description = Column(String)
    amount = Column(Float)
    category = Column(String)
    date = Column(DateTime(timezone=True), server_default=func.now())


class Budget(Base):

    __tablename__ = "budgets"
    __table_args__ = (
        UniqueConstraint("category", "period", name="uq_budget_category_period"),
    )

    id = Column(Integer, primary_key=True, index=True)
    category = Column(String, nullable=False, index=True)
    period = Column(String, nullable=False, index=True)  # YYYY-MM
    limit_amount = Column(Float, nullable=False)
