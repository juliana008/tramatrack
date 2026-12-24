"""Session history of a project: what each session did (RF36)."""

from dataclasses import dataclass
from datetime import timedelta

from tramatrack.domain.session import EmbroiderySession


@dataclass(frozen=True)
class SessionHistory:
    """The embroidery sessions of one project.

    A session in which more stitches were unmarked than marked counts as no
    stitches, as in the footer.

    Attributes:
        sessions: The sessions, oldest first, with the time not running.
    """

    sessions: tuple[EmbroiderySession, ...] = ()

    @property
    def time(self) -> timedelta:
        """Time embroidering in all sessions."""
        return sum((session.counted for session in self.sessions), timedelta())

    @property
    def with_stitches(self) -> tuple[EmbroiderySession, ...]:
        """The sessions with stitches done, oldest first."""
        return tuple(s for s in self.sessions if s.stitch_count > 0)

    @property
    def average_stitches(self) -> int:
        """Stitches per session, among the sessions with stitches done."""
        done = [s.stitch_count for s in self.with_stitches]
        if not done:
            return 0
        # Halves round up, not to the even number as round() does.
        return (2 * sum(done) + len(done)) // (2 * len(done))
