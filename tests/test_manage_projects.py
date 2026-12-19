from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from tramatrack.application.projects import (
    ManageProjects,
    ProjectInTrashError,
    ProjectNotFoundError,
    ProjectSummary,
    utc_now,
)
from tramatrack.domain.project import (
    InvalidProjectNameError,
    Project,
    ProjectStatus,
)
from tramatrack.infrastructure.data_folder import DataFolder
from tramatrack.infrastructure.project_files import ProjectChartFiles
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_project_repository import (
    SqliteProjectRepository,
)

START = datetime(2026, 12, 19, 10, 0, tzinfo=UTC)


class Clock:
    """Clock that moves one minute forward on every call."""

    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        current = self.now
        self.now += timedelta(minutes=1)
        return current


class BrokenFiles(ProjectChartFiles):
    """Chart files that fail halfway through a copy."""

    def copy(self, source_id: int, target_id: int) -> None:
        target = self._data_folder.project_chart_dir(target_id)
        (target / "partial.bin").write_bytes(b"\x00")
        raise OSError("disk full")


@pytest.fixture
def folder(tmp_path: Path) -> DataFolder:
    return DataFolder(tmp_path)


@pytest.fixture
def repository(folder: DataFolder) -> Iterator[SqliteProjectRepository]:
    with Database.open(folder.database_path) as database:
        yield SqliteProjectRepository(database)


@pytest.fixture
def projects(repository: SqliteProjectRepository, folder: DataFolder) -> ManageProjects:
    return ManageProjects(repository, ProjectChartFiles(folder), Clock())


def test_create_saves_a_clean_name_and_the_creation_time(
    projects: ManageProjects, repository: SqliteProjectRepository
) -> None:
    project = projects.create("  Enfeite gótico ")

    assert project.name == "Enfeite gótico"
    assert project.created_at == START
    assert not project.in_trash
    assert repository.get(project.id) == project


def test_create_refuses_an_empty_name(
    projects: ManageProjects, repository: SqliteProjectRepository
) -> None:
    with pytest.raises(InvalidProjectNameError):
        projects.create("   ")

    assert repository.names_outside_trash() == set()


def test_projects_may_share_a_name(projects: ManageProjects) -> None:
    first = projects.create("Rato")
    second = projects.create("Rato")

    assert first.id != second.id


def test_rename_changes_only_the_name(
    projects: ManageProjects, repository: SqliteProjectRepository
) -> None:
    project = projects.create("Rato")

    renamed = projects.rename(project.id, " Rato e queijo ")

    assert renamed.name == "Rato e queijo"
    assert renamed.created_at == project.created_at
    assert repository.get(project.id) == renamed


def test_rename_refuses_an_empty_name(
    projects: ManageProjects, repository: SqliteProjectRepository
) -> None:
    project = projects.create("Rato")

    with pytest.raises(InvalidProjectNameError):
        projects.rename(project.id, "")

    assert repository.get(project.id) == project


def test_duplicate_creates_a_named_copy(
    projects: ManageProjects, repository: SqliteProjectRepository
) -> None:
    original = projects.create("Enfeite")

    first = projects.duplicate(original.id)
    second = projects.duplicate(original.id)

    assert first.name == "Enfeite (cópia)"
    assert second.name == "Enfeite (cópia 2)"
    assert first.id not in (original.id, second.id)
    assert first.created_at > original.created_at
    assert repository.get(original.id) == original


def test_duplicate_reuses_names_of_projects_in_the_trash(
    projects: ManageProjects,
) -> None:
    original = projects.create("Enfeite")
    projects.delete(projects.duplicate(original.id).id)

    assert projects.duplicate(original.id).name == "Enfeite (cópia)"


def test_duplicate_copies_the_chart_files(
    projects: ManageProjects, folder: DataFolder
) -> None:
    original = projects.create("Enfeite")
    page = folder.project_chart_dir(original.id) / "pagina-1.bin"
    page.write_bytes(b"synthetic chart")

    copy = projects.duplicate(original.id)

    copied = folder.project_chart_path(copy.id) / "pagina-1.bin"
    assert copied.read_bytes() == b"synthetic chart"
    assert page.read_bytes() == b"synthetic chart"


def test_failed_file_copy_leaves_no_duplicate(
    repository: SqliteProjectRepository, folder: DataFolder
) -> None:
    projects = ManageProjects(repository, BrokenFiles(folder), Clock())
    original = projects.create("Enfeite")

    with pytest.raises(OSError, match="disk full"):
        projects.duplicate(original.id)

    assert repository.names_outside_trash() == {"Enfeite"}
    assert repository.get(original.id + 1) is None
    assert not folder.project_chart_path(original.id + 1).exists()


def test_delete_moves_the_project_to_the_trash(
    projects: ManageProjects, repository: SqliteProjectRepository, folder: DataFolder
) -> None:
    project = projects.create("Rato")
    page = folder.project_chart_dir(project.id) / "pagina-1.bin"
    page.write_bytes(b"synthetic chart")

    projects.delete(project.id)

    trashed = repository.get(project.id)
    assert trashed is not None
    assert trashed.trashed_at == START + timedelta(minutes=1)
    assert trashed.name == "Rato"
    assert page.is_file()


@pytest.mark.parametrize("action", ["rename", "duplicate", "delete"])
def test_actions_refuse_projects_in_the_trash(
    projects: ManageProjects, action: str
) -> None:
    project = projects.create("Rato")
    projects.delete(project.id)

    with pytest.raises(ProjectInTrashError):
        run(projects, action, project.id)


@pytest.mark.parametrize("action", ["rename", "duplicate", "delete"])
def test_actions_refuse_missing_projects(projects: ManageProjects, action: str) -> None:
    with pytest.raises(ProjectNotFoundError):
        run(projects, action, 99)


def test_default_clock_is_in_utc() -> None:
    assert utc_now().utcoffset() == timedelta(0)


def run(projects: ManageProjects, action: str, project_id: int) -> None:
    if action == "rename":
        projects.rename(project_id, "Outro nome")
    elif action == "duplicate":
        projects.duplicate(project_id)
    else:
        projects.delete(project_id)


def test_list_orders_by_last_access_and_creation(projects: ManageProjects) -> None:
    first = projects.create("Primeiro")
    second = projects.create("Segundo")
    third = projects.create("Terceiro")

    assert [s.project.id for s in projects.list_projects()] == [
        third.id,
        second.id,
        first.id,
    ]

    opened = projects.open(first.id)

    assert opened.last_accessed_at is not None
    assert [s.project.id for s in projects.list_projects()] == [
        first.id,
        third.id,
        second.id,
    ]
    assert all(s.percent_done == 0 for s in projects.list_projects())


def test_duplicate_appears_at_the_top(projects: ManageProjects) -> None:
    first = projects.create("Primeiro")
    projects.create("Segundo")

    copy = projects.duplicate(first.id)

    assert projects.list_projects()[0].project.id == copy.id
    assert copy.last_accessed_at is None
    assert copy.last_access == copy.created_at


def test_list_leaves_out_the_trash_and_can_filter_by_folder(
    projects: ManageProjects, repository: SqliteProjectRepository
) -> None:
    kept = projects.create("Fica")
    gone = projects.create("Some")
    projects.delete(gone.id)

    assert [s.project.id for s in projects.list_projects()] == [kept.id]
    assert projects.list_projects(folder_id=999) == []


def test_restore_brings_a_project_back_from_the_trash(projects: ManageProjects) -> None:
    project = projects.create("Volta")
    projects.delete(project.id)
    assert projects.list_projects() == []

    projects.restore(project.id)

    assert [s.project.id for s in projects.list_projects()] == [project.id]
    with pytest.raises(ProjectNotFoundError):
        projects.restore(999)


def test_discard_duplicate_deletes_it_for_good(
    projects: ManageProjects, repository: SqliteProjectRepository
) -> None:
    original = projects.create("Original")
    copy = projects.duplicate(original.id)

    projects.discard_duplicate(copy.id)

    assert repository.get(copy.id) is None
    with pytest.raises(ProjectNotFoundError):
        projects.discard_duplicate(copy.id)


def test_open_refuses_missing_and_trashed_projects(projects: ManageProjects) -> None:
    project = projects.create("Lixo")
    projects.delete(project.id)

    with pytest.raises(ProjectInTrashError):
        projects.open(project.id)
    with pytest.raises(ProjectNotFoundError):
        projects.open(999)


def test_pause_and_resume_are_saved_and_filterable(projects: ManageProjects) -> None:
    first = projects.create("Um")
    projects.create("Dois")

    projects.pause(first.id)

    paused = projects.list_projects(status=ProjectStatus.PAUSED)
    assert [s.project.name for s in paused] == ["Um"]
    projects.resume(first.id)
    assert projects.list_projects(status=ProjectStatus.PAUSED) == []
    with pytest.raises(ProjectNotFoundError):
        projects.pause(999)


def test_a_duplicate_starts_in_progress(projects: ManageProjects) -> None:
    original = projects.create("Um")
    projects.pause(original.id)

    copy = projects.duplicate(original.id)

    assert copy.status == ProjectStatus.IN_PROGRESS


def test_search_looks_at_the_name_and_the_folder_name(
    projects: ManageProjects,
) -> None:
    named = projects.create("Crânio")
    other = projects.create("Presente")
    assert other.folder_id is None
    assert [s.project.id for s in projects.list_projects(search="cranio")] == [named.id]
    assert projects.list_projects(search="xyz") == []
    assert projects.list_projects(search="natal", folder_names={}) == []


def test_a_full_chart_counts_as_completed() -> None:
    summary = ProjectSummary(Project(1, "x", START), percent_done=100)
    assert summary.status == ProjectStatus.COMPLETED


def test_set_designer_saves_a_clean_credit(
    projects: ManageProjects, repository: SqliteProjectRepository
) -> None:
    project = projects.create("Enfeite")

    updated = projects.set_designer(project.id, " Ana ", " Loja X ")

    assert updated.designer.name == "Ana"
    assert updated.designer.source == "Loja X"
    assert repository.get(project.id) == updated
    with pytest.raises(ProjectNotFoundError):
        projects.set_designer(999, "Ana", "")


def test_set_designer_refuses_a_project_in_the_trash(projects: ManageProjects) -> None:
    project = projects.create("Enfeite")
    projects.delete(project.id)

    with pytest.raises(ProjectInTrashError):
        projects.set_designer(project.id, "Ana", "")
