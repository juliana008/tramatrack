"""Use case to time the embroidery sessions of the projects (RF34 to RF36)."""

from collections.abc import Callable, Mapping
from datetime import datetime, timedelta

from tramatrack.application.ports import SessionRepository
from tramatrack.application.projects import utc_now
from tramatrack.domain.history import SessionHistory
from tramatrack.domain.session import EmbroiderySession


class TimeSession:
    """Keep the session of the open project; only one is open at a time."""

    def __init__(
        self,
        repository: SessionRepository,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        """Build the use case.

        Args:
            repository: Where the sessions are saved.
            clock: Tells the current time.
        """
        self._repository = repository
        self._clock = clock
        self._id: int | None = None
        self._session: EmbroiderySession | None = None
        self._done_at_start: dict[int, int] = {}

    @property
    def current(self) -> EmbroiderySession | None:
        """The session of the open project, or None when no project is open."""
        return self._session

    def duration(self) -> timedelta:
        """Time embroidering in the current session; zero without one."""
        if self._session is None:
            return timedelta()
        return self._session.duration(self._clock())

    def start(
        self, project_id: int, done_by_color: Mapping[int, int] | None = None
    ) -> None:
        """Start a session when a project opens, ending any earlier one.

        Args:
            project_id: Identifier of the project.
            done_by_color: Stitches of each color already done; None for none.
        """
        self.end()
        session = EmbroiderySession.start(self._clock())
        self._id = self._repository.add(project_id, session)
        self._session = session
        self._done_at_start = dict(done_by_color or {})

    def count(self, done_by_color: Mapping[int, int]) -> None:
        """Count the stitches of the current session, if there is one.

        Args:
            done_by_color: Stitches of each color done at this moment.
        """
        if self._session is not None:
            self._keep(self._session.count(self._done_at_start, done_by_color))

    def pause(self) -> None:
        """Pause the current session, if there is one."""
        if self._session is not None:
            self._keep(self._session.pause(self._clock()))

    def resume(self) -> None:
        """Resume the current session, if there is one and it is paused."""
        if self._session is not None and not self._session.running:
            self._keep(self._session.resume(self._clock()))

    def save(self) -> None:
        """Save the time so far, so a crash loses little of the session."""
        if self._session is not None:
            self._keep(self._session.reach(self._clock()))

    def history(self, project_id: int) -> SessionHistory:
        """Return the sessions of a project, the open one up to this moment.

        Args:
            project_id: Identifier of the project.

        Returns:
            The session history of the project.
        """
        self.save()
        return SessionHistory(tuple(self._repository.list(project_id)))

    def end(self) -> None:
        """End the current session, if there is one, when its project closes."""
        session, session_id = self._session, self._id
        self._session = self._id = None
        if session is not None and session_id is not None:
            self._repository.update(session_id, session.pause(self._clock()))

    def _keep(self, session: EmbroiderySession) -> None:
        self._session = session
        if self._id is not None:
            self._repository.update(self._id, session)
