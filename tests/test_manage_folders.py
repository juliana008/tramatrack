from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tramatrack.application.folders import (
    FolderCount,
    FolderNotFoundError,
    FolderOverview,
    ManageFolders,
)
from tramatrack.application.projects import ProjectInTrashError, ProjectNotFoundError
from tramatrack.domain.folder import DuplicateFolderNameError, InvalidFolderNameError
from tramatrack.infrastructure.sqlite_database import Database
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
def projects(database: Database) -> SqliteProjectRepository:
    return SqliteProjectRepository(database)


@pytest.fixture
def manage(database: Database, projects: SqliteProjectRepository) -> ManageFolders:
    return ManageFolders(SqliteFolderRepository(database), projects)


def test_create_cleans_the_name(manage: ManageFolders) -> None:
    folder = manage.create("  Natal ")

    assert folder.name == "Natal"


def test_create_refuses_an_empty_name(manage: ManageFolders) -> None:
    with pytest.raises(InvalidFolderNameError):
        manage.create("   ")

    assert manage.overview().folders == ()


def test_overview_without_folders_counts_every_project(
    manage: ManageFolders, projects: SqliteProjectRepository
) -> None:
    projects.add("Enfeite", CREATED)

    assert manage.overview() == FolderOverview(all_projects=1, folders=())


def test_overview_counts_projects_per_folder_in_list_order(
    manage: ManageFolders, projects: SqliteProjectRepository
) -> None:
    natal = manage.create("Natal")
    presentes = manage.create("Presentes")
    ursinho = projects.add("Ursinho", CREATED)
    enfeite = projects.add("Enfeite", CREATED)
    projects.add("Caveira", CREATED)
    manage.move_project(ursinho.id, natal.id)
    manage.move_project(enfeite.id, presentes.id)

    assert manage.overview() == FolderOverview(
        all_projects=3,
        folders=(FolderCount(natal, 1), FolderCount(presentes, 1)),
    )


def test_overview_leaves_out_trashed_projects(
    manage: ManageFolders, projects: SqliteProjectRepository
) -> None:
    natal = manage.create("Natal")
    project = projects.add("Ursinho", CREATED)
    manage.move_project(project.id, natal.id)
    projects.move_to_trash(project.id, TRASHED)

    assert manage.overview() == FolderOverview(
        all_projects=0, folders=(FolderCount(natal, 0),)
    )


def test_move_project_between_folders_and_to_no_folder(
    manage: ManageFolders, projects: SqliteProjectRepository
) -> None:
    natal = manage.create("Natal")
    presentes = manage.create("Presentes")
    project = projects.add("Ursinho", CREATED)

    in_natal = manage.move_project(project.id, natal.id)
    in_presentes = manage.move_project(project.id, presentes.id)
    in_none = manage.move_project(project.id, None)

    assert in_natal.folder_id == natal.id
    assert in_presentes.folder_id == presentes.id
    assert in_none.folder_id is None
    saved = projects.get(project.id)
    assert saved is not None
    assert saved.folder_id is None


def test_move_a_missing_project(manage: ManageFolders) -> None:
    with pytest.raises(ProjectNotFoundError):
        manage.move_project(1, None)


def test_move_a_trashed_project(
    manage: ManageFolders, projects: SqliteProjectRepository
) -> None:
    natal = manage.create("Natal")
    project = projects.add("Ursinho", CREATED)
    projects.move_to_trash(project.id, TRASHED)

    with pytest.raises(ProjectInTrashError):
        manage.move_project(project.id, natal.id)


def test_move_to_a_missing_folder_changes_nothing(
    manage: ManageFolders, projects: SqliteProjectRepository
) -> None:
    project = projects.add("Ursinho", CREATED)

    with pytest.raises(FolderNotFoundError):
        manage.move_project(project.id, 42)

    saved = projects.get(project.id)
    assert saved is not None
    assert saved.folder_id is None


def test_create_refuses_a_taken_name(manage: ManageFolders) -> None:
    natal = manage.create("Natal")

    with pytest.raises(DuplicateFolderNameError):
        manage.create("  NATAL ")

    assert manage.overview().folders == (FolderCount(natal, 0),)


def test_rename_cleans_the_name(manage: ManageFolders) -> None:
    natal = manage.create("Natal")

    renamed = manage.rename(natal.id, "  Natal 2026 ")

    assert renamed.name == "Natal 2026"
    assert renamed.position == natal.position
    assert manage.overview().folders == (FolderCount(renamed, 0),)


def test_rename_may_change_only_the_case(manage: ManageFolders) -> None:
    natal = manage.create("natal")

    assert manage.rename(natal.id, "Natal").name == "Natal"


def test_rename_refuses_the_name_of_another_folder(manage: ManageFolders) -> None:
    manage.create("Natal")
    presentes = manage.create("Presentes")

    with pytest.raises(DuplicateFolderNameError):
        manage.rename(presentes.id, "natal")


def test_rename_refuses_an_empty_name(manage: ManageFolders) -> None:
    natal = manage.create("Natal")

    with pytest.raises(InvalidFolderNameError):
        manage.rename(natal.id, " ")


def test_rename_a_missing_folder(manage: ManageFolders) -> None:
    with pytest.raises(FolderNotFoundError):
        manage.rename(5, "Natal")


def test_delete_moves_its_projects_to_no_folder(
    manage: ManageFolders, projects: SqliteProjectRepository
) -> None:
    natal = manage.create("Natal")
    presentes = manage.create("Presentes")
    ursinho = projects.add("Ursinho", CREATED)
    enfeite = projects.add("Enfeite", CREATED)
    manage.move_project(ursinho.id, natal.id)
    manage.move_project(enfeite.id, presentes.id)

    manage.delete(natal.id)

    assert manage.overview() == FolderOverview(
        all_projects=2, folders=(FolderCount(presentes, 1),)
    )
    saved = projects.get(ursinho.id)
    assert saved is not None
    assert saved.folder_id is None


def test_deleted_name_can_be_used_again(manage: ManageFolders) -> None:
    natal = manage.create("Natal")
    manage.delete(natal.id)

    assert manage.create("Natal").name == "Natal"


def test_delete_a_missing_folder(manage: ManageFolders) -> None:
    with pytest.raises(FolderNotFoundError):
        manage.delete(3)
