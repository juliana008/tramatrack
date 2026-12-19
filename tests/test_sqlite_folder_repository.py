import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tramatrack.infrastructure.sqlite_database import MIGRATIONS, Database
from tramatrack.infrastructure.sqlite_folder_repository import SqliteFolderRepository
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
def folders(database: Database) -> SqliteFolderRepository:
    return SqliteFolderRepository(database)


@pytest.fixture
def projects(database: Database) -> SqliteProjectRepository:
    return SqliteProjectRepository(database)


def test_new_folders_go_to_the_end_of_the_list(
    folders: SqliteFolderRepository,
) -> None:
    natal = folders.add("Natal")
    presentes = folders.add("Presentes")

    assert (natal.position, presentes.position) == (1, 2)
    assert folders.all() == [natal, presentes]


def test_get_returns_a_saved_folder_or_none(folders: SqliteFolderRepository) -> None:
    natal = folders.add("Natal")

    assert folders.get(natal.id) == natal
    assert folders.get(natal.id + 1) is None


def test_folders_survive_reopening_the_database(tmp_path: Path) -> None:
    path = tmp_path / "tramatrack.db"
    with Database.open(path) as database:
        natal = SqliteFolderRepository(database).add("Natal")
        projects = SqliteProjectRepository(database)
        project = projects.add("Ursinho", CREATED)
        projects.move_to_folder(project.id, natal.id)

    with Database.open(path) as database:
        assert SqliteFolderRepository(database).all() == [natal]
        saved = SqliteProjectRepository(database).get(project.id)

    assert saved is not None
    assert saved.folder_id == natal.id


def test_new_projects_are_in_no_folder(projects: SqliteProjectRepository) -> None:
    assert projects.add("Enfeite", CREATED).folder_id is None


def test_move_to_folder_and_back_to_no_folder(
    folders: SqliteFolderRepository, projects: SqliteProjectRepository
) -> None:
    natal = folders.add("Natal")
    project = projects.add("Ursinho", CREATED)

    projects.move_to_folder(project.id, natal.id)
    moved = projects.get(project.id)
    projects.move_to_folder(project.id, None)
    back = projects.get(project.id)

    assert moved is not None
    assert moved.folder_id == natal.id
    assert back is not None
    assert back.folder_id is None


def test_database_refuses_a_missing_folder(
    projects: SqliteProjectRepository,
) -> None:
    project = projects.add("Ursinho", CREATED)

    with pytest.raises(sqlite3.IntegrityError):
        projects.move_to_folder(project.id, 99)


def test_count_by_folder_skips_trashed_projects(
    folders: SqliteFolderRepository, projects: SqliteProjectRepository
) -> None:
    natal = folders.add("Natal")
    folders.add("Presentes")
    for name in ("Ursinho", "Rena", "Velha"):
        projects.move_to_folder(projects.add(name, CREATED).id, natal.id)
    projects.add("Rato", CREATED)
    trashed = projects.get(3)
    assert trashed is not None
    projects.move_to_trash(trashed.id, TRASHED)

    assert projects.count_by_folder() == {natal.id: 2, None: 1}


def test_duplicate_keeps_the_folder(
    folders: SqliteFolderRepository, projects: SqliteProjectRepository
) -> None:
    natal = folders.add("Natal")
    original = projects.add("Ursinho", CREATED)
    projects.move_to_folder(original.id, natal.id)

    copy = projects.duplicate(original.id, "Ursinho (cópia)", CREATED)

    assert copy.folder_id == natal.id


def test_database_refuses_blank_folder_names(database: Database) -> None:
    with pytest.raises(sqlite3.IntegrityError), database.transaction() as conn:
        conn.execute("INSERT INTO folder (name, position) VALUES ('  ', 1)")


def test_upgrade_keeps_existing_projects_in_no_folder(tmp_path: Path) -> None:
    path = tmp_path / "tramatrack.db"
    with Database.open(path, MIGRATIONS[:1]) as database, database.transaction() as c:
        c.execute(
            "INSERT INTO project (name, created_at) VALUES ('Enfeite', ?)",
            (CREATED.isoformat(),),
        )

    with Database.open(path) as database:
        assert database.schema_version == len(MIGRATIONS)
        project = SqliteProjectRepository(database).get(1)

    assert project is not None
    assert project.name == "Enfeite"
    assert project.folder_id is None


def test_deleting_a_folder_row_leaves_its_projects_in_no_folder(
    database: Database,
    folders: SqliteFolderRepository,
    projects: SqliteProjectRepository,
) -> None:
    natal = folders.add("Natal")
    project = projects.add("Ursinho", CREATED)
    projects.move_to_folder(project.id, natal.id)

    with database.transaction() as conn:
        conn.execute("DELETE FROM folder WHERE id = ?", (natal.id,))

    saved = projects.get(project.id)
    assert saved is not None
    assert saved.folder_id is None
