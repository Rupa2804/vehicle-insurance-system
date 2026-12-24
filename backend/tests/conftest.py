"""Shared pytest fixtures: an app client on an isolated in-memory database."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.security import create_access_token, hash_password
from app.database.base import Base
from app.database.database import get_db
from app.models.user import User
import app.main as main
from app.services.storage_service import get_storage
from fakes import FakeStorage


@pytest.fixture
def storage() -> FakeStorage:
    return FakeStorage()


@pytest.fixture
def client(storage: FakeStorage, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record) -> None:
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    session_factory = sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False,
    )

    def override_get_db() -> Iterator[Session]:
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setattr(main, "create_db_and_tables", lambda: None)
    main.app.dependency_overrides[get_db] = override_get_db
    main.app.dependency_overrides[get_storage] = lambda: storage

    try:
        with TestClient(main.app, raise_server_exceptions=False) as test_client:
            db = session_factory()
            admin = User(
                email="test-admin@example.com",
                password_hash=hash_password("AdminPassword123!"),
                role="ADMIN",
            )
            db.add(admin)
            db.commit()
            db.refresh(admin)
            test_client.headers["Authorization"] = (
                f"Bearer {create_access_token(admin.id, admin.role)}"
            )
            db.close()
            yield test_client
    finally:
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_storage, None)
        engine.dispose()

