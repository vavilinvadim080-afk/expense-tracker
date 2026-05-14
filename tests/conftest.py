"""Общие фикстуры pytest.

Для тестов используется отдельная БД — SQLite в памяти. Это делает
прогон быстрым и изолированным: не зависит от локально поднятого
PostgreSQL и не затирает данные в dev-базе.

Переопределение делается через FastAPI-механизм dependency_overrides:
реальная зависимость get_db подменяется на тестовую, которая
создаёт сессию к in-memory SQLite.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

# Путь к src/ нужно сделать доступным до импорта пакета
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Для database.py нужна DATABASE_URL — подставим in-memory SQLite,
# чтобы импорт не упал и не пытался писать файл на диск.
# На сам тест она не влияет: endpoint'ы используют подменённую get_db.
os.environ["DATABASE_URL"] = "sqlite:///:memory:"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from src import models  # noqa: E402
from src.app import app, get_db  # noqa: E402


@pytest.fixture()
def db_session():
    """Пустая SQLite-БД в памяти на один тест."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,  # один и тот же connection на весь тест
    )
    TestingSessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=engine
    )
    models.Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        models.Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client(db_session):
    """TestClient FastAPI, привязанный к тестовой БД."""
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
