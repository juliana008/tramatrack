import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tramatrack.infrastructure.sqlite_database import MIGRATIONS, Database
from tramatrack.infrastructure.sqlite_project_repository import (
    SqliteProjectRepository,
)

CREATED = datetime(2026, 12, 19, 10, 0, tzinfo=UTC)
TRASHED = datetime(2026, 12, 20, 8, 30, tzinfo=UTC)


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    with Database.open(tmp_path / "tramatrack.db") as database:
        yield database


@pytest.fixture
def repository(database: Database) -> SqliteProjectRepository:
    return SqliteProjectRepository(database)


def test_projects_survive_reopening_the_database(tmp_path: Path) -> None:
    path = tmp_path / "tramatrack.db"
    with Database.open(path) as database:
        repository = SqliteProjectRepository(database)
        project = repository.add("Enfeite", CREATED)
        repository.move_to_trash(project.id, TRASHED)

    with Database.open(path) as database:
        saved = SqliteProjectRepository(database).get(project.id)

    assert saved is not None
    assert saved.name == "Enfeite"
    assert saved.created_at == CREATED
    assert saved.trashed_at == TRASHED


def test_get_returns_none_for_a_missing_project(
    repository: SqliteProjectRepository,
) -> None:
    assert repository.get(1) is None


def test_names_outside_trash_skips_trashed_projects(
    repository: SqliteProjectRepository,
) -> None:
    repository.add("Enfeite", CREATED)
    trashed = repository.add("Rato", CREATED)
    repository.move_to_trash(trashed.id, TRASHED)

    assert repository.names_outside_trash() == {"Enfeite"}


def test_duplicate_of_a_missing_project_saves_nothing(
    repository: SqliteProjectRepository,
) -> None:
    with pytest.raises(LookupError):
        repository.duplicate(7, "Enfeite (cópia)", CREATED)

    assert repository.names_outside_trash() == set()


def test_duplicate_of_a_trashed_project_is_outside_the_trash(
    repository: SqliteProjectRepository,
) -> None:
    original = repository.add("Enfeite", CREATED)
    repository.move_to_trash(original.id, TRASHED)

    copy = repository.duplicate(original.id, "Enfeite (cópia)", CREATED)

    assert not copy.in_trash


def test_remove_deletes_for_good(repository: SqliteProjectRepository) -> None:
    project = repository.add("Enfeite", CREATED)

    repository.remove(project.id)

    assert repository.get(project.id) is None


def test_database_refuses_blank_names(database: Database) -> None:
    with pytest.raises(sqlite3.IntegrityError), database.transaction() as conn:
        conn.execute(
            "INSERT INTO project (name, created_at) VALUES ('  ', ?)",
            (CREATED.isoformat(),),
        )


def test_migration_3_adds_last_access_to_existing_projects(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    with Database.open(path, MIGRATIONS[:2]) as database, database.transaction() as c:
        c.execute(
            "INSERT INTO project (name, created_at) "
            "VALUES ('Velho', '2026-01-01T00:00:00+00:00')"
        )

    with Database.open(path) as database:
        project = SqliteProjectRepository(database).get(1)

    assert project is not None
    assert project.last_accessed_at is None
    assert project.last_access == project.created_at


def test_designer_credit_is_saved_and_copied_by_duplicate(
    repository: SqliteProjectRepository,
) -> None:
    from tramatrack.domain.project import DesignerCredit

    project = repository.add("Enfeite", CREATED)
    assert project.designer.is_empty

    credit = DesignerCredit("Ana", "Loja X")
    repository.set_designer(project.id, credit)
    copy = repository.duplicate(project.id, "Enfeite (cópia)", CREATED)

    saved = repository.get(project.id)
    assert saved is not None
    assert saved.designer == credit
    assert copy.designer == credit
