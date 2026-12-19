import sqlite3
from pathlib import Path

import pytest

from tramatrack.infrastructure.sqlite_database import Database, SchemaTooNewError

ITEMS = "CREATE TABLE item (id INTEGER PRIMARY KEY, name TEXT NOT NULL);"
TAGS = (
    "CREATE TABLE tag (id INTEGER PRIMARY KEY, "
    "item_id INTEGER NOT NULL REFERENCES item(id));"
)


def test_open_creates_missing_folders_and_file(tmp_path: Path) -> None:
    path = tmp_path / "data" / "tramatrack.db"

    with Database.open(path):
        pass

    assert path.is_file()


def test_open_enables_wal_and_foreign_keys(tmp_path: Path) -> None:
    with Database.open(tmp_path / "db.sqlite") as db, db.transaction() as conn:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_open_refuses_a_database_without_wal() -> None:
    with pytest.raises(sqlite3.OperationalError, match="WAL"):
        Database.open(Path(":memory:"))


def test_new_database_has_schema_version_of_migrations(tmp_path: Path) -> None:
    with Database.open(tmp_path / "db.sqlite", [ITEMS, TAGS]) as db:
        assert db.schema_version == 2


def test_only_pending_migrations_run(tmp_path: Path) -> None:
    path = tmp_path / "db.sqlite"
    with Database.open(path, [ITEMS]) as db, db.transaction() as conn:
        conn.execute("INSERT INTO item (name) VALUES ('linha')")

    with Database.open(path, [ITEMS, TAGS]) as db:
        assert db.schema_version == 2
        with db.transaction() as conn:
            assert conn.execute("SELECT name FROM item").fetchall() == [("linha",)]


def test_failed_migration_is_rolled_back(tmp_path: Path) -> None:
    path = tmp_path / "db.sqlite"
    broken = "CREATE TABLE other (id INTEGER); INSERT INTO missing VALUES (1);"

    with pytest.raises(sqlite3.OperationalError):
        Database.open(path, [ITEMS, broken])

    with Database.open(path, [ITEMS]) as db:
        assert db.schema_version == 1
        with db.transaction() as conn:
            tables = conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
    assert tables == [("item",)]


def test_newer_schema_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "db.sqlite"
    Database.open(path, [ITEMS, TAGS]).close()

    with pytest.raises(SchemaTooNewError):
        Database.open(path, [ITEMS])


def test_transaction_commits_on_success(tmp_path: Path) -> None:
    path = tmp_path / "db.sqlite"
    with Database.open(path, [ITEMS]) as db, db.transaction() as conn:
        conn.execute("INSERT INTO item (name) VALUES ('agulha')")

    with Database.open(path, [ITEMS]) as db, db.transaction() as conn:
        assert conn.execute("SELECT count(*) FROM item").fetchone()[0] == 1


def test_transaction_rolls_back_on_error(tmp_path: Path) -> None:
    with Database.open(tmp_path / "db.sqlite", [ITEMS]) as db:
        with pytest.raises(ValueError), db.transaction() as conn:
            conn.execute("INSERT INTO item (name) VALUES ('agulha')")
            raise ValueError

        with db.transaction() as conn:
            assert conn.execute("SELECT count(*) FROM item").fetchone()[0] == 0


def test_foreign_keys_are_enforced(tmp_path: Path) -> None:
    with (
        Database.open(tmp_path / "db.sqlite", [ITEMS, TAGS]) as db,
        pytest.raises(sqlite3.IntegrityError),
        db.transaction() as conn,
    ):
        conn.execute("INSERT INTO tag (item_id) VALUES (99)")


def test_nested_transaction_is_refused(tmp_path: Path) -> None:
    with (
        Database.open(tmp_path / "db.sqlite") as db,
        db.transaction(),
        pytest.raises(RuntimeError, match="already open"),
        db.transaction(),
    ):
        pass


def test_status_migration_keeps_existing_projects(tmp_path: Path) -> None:
    from tramatrack.infrastructure.sqlite_database import MIGRATIONS

    path = tmp_path / "old.db"
    with Database.open(path, MIGRATIONS[:3]) as old, old.transaction() as conn:
        conn.execute(
            "INSERT INTO project (name, created_at) VALUES ('Antigo', '2026-01-01')"
        )

    with Database.open(path) as db, db.transaction() as conn:
        assert db.schema_version == len(MIGRATIONS)
        row = conn.execute("SELECT name, status FROM project").fetchone()
    assert tuple(row) == ("Antigo", "in_progress")


def test_designer_migration_keeps_existing_projects(tmp_path: Path) -> None:
    from tramatrack.infrastructure.sqlite_database import MIGRATIONS

    path = tmp_path / "old.db"
    with Database.open(path, MIGRATIONS[:4]) as old, old.transaction() as conn:
        conn.execute(
            "INSERT INTO project (name, created_at, status) "
            "VALUES ('Antigo', '2026-01-01', 'paused')"
        )

    with Database.open(path) as db, db.transaction() as conn:
        assert db.schema_version == len(MIGRATIONS)
        row = conn.execute(
            "SELECT name, status, designer_name, designer_source FROM project"
        ).fetchone()
    assert tuple(row) == ("Antigo", "paused", "", "")
