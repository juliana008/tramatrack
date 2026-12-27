"""Projects of a backup added to the SQLite database at once (RF49)."""

from collections.abc import Callable, Sequence
from datetime import datetime

from tramatrack.application.ports import BackupFile, ProjectBackup
from tramatrack.domain.stash import Stash
from tramatrack.infrastructure.sqlite_chart_repository import write_chart
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_photo_repository import insert_photo
from tramatrack.infrastructure.sqlite_progress_repository import write_done
from tramatrack.infrastructure.sqlite_session_repository import insert_session
from tramatrack.infrastructure.sqlite_spent_repository import write_spent
from tramatrack.infrastructure.sqlite_view_state_repository import write_view_state


class SqliteBackupStore:
    """BackupStore on the application's SQLite database."""

    def __init__(self, database: Database) -> None:
        """Use an open database.

        Args:
            database: The application's database.
        """
        self._database = database

    def add_all(
        self,
        projects: Sequence[ProjectBackup],
        trashed_at: datetime,
        add_files: Callable[[int, Sequence[BackupFile]], None],
        stash: Stash,
        add_photos: Callable[[int, Sequence[BackupFile]], list[str]],
    ) -> None:
        """Add the projects, in no folder, in a single transaction.

        Args:
            projects: The projects, with the names they must have.
            trashed_at: When the projects in the trash went there.
            add_files: Keeps the chart files of a new project. If it fails,
                no project is added.
            stash: Skeins of the backup. A color that already has skeins here
                keeps them.
            add_photos: Keeps the photos of a new project and returns their
                names. If it fails, no project is added.
        """
        with self._database.transaction() as conn:
            # Backwards, so that the first project gets the last identifier
            # and ties in the list keep the order they had.
            for project in reversed(projects):
                accessed_at = project.last_accessed_at
                setup = project.fabric_setup
                row = conn.execute(
                    "INSERT INTO project (name, created_at, trashed_at, "
                    "last_accessed_at, status, designer_name, designer_source, "
                    "fabric_count, strands) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
                    (
                        project.name,
                        project.created_at.isoformat(),
                        trashed_at.isoformat() if project.in_trash else None,
                        None if accessed_at is None else accessed_at.isoformat(),
                        project.status.value,
                        project.designer.name,
                        project.designer.source,
                        None if setup is None else setup.count,
                        None if setup is None else setup.strands,
                    ),
                ).fetchone()
                project_id = int(row[0])
                if project.chart is not None:
                    write_chart(conn, project_id, project.chart)
                write_done(conn, project_id, project.done)
                for session in project.sessions:
                    insert_session(conn, project_id, session)
                if project.view is not None:
                    write_view_state(conn, project_id, project.view)
                write_spent(conn, project_id, project.spent, project.informed)
                add_files(project_id, project.files)
                names = add_photos(project_id, [p.file for p in project.photos])
                for name, photo in zip(names, project.photos, strict=True):
                    insert_photo(conn, project_id, name, photo.added_at)
            conn.executemany(
                "INSERT INTO stash (brand, code, skeins, started) VALUES (?, ?, ?, ?) "
                "ON CONFLICT (brand, code) DO NOTHING",
                [(*key, stock.skeins, stock.started) for key, stock in stash.items()],
            )
