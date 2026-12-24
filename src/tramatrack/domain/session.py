"""Embroidery session: the time a project is open, without the pauses (RF34)."""

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Self


@dataclass(frozen=True)
class EmbroiderySession:
    """One stay in a project, which can be paused and resumed.

    Attributes:
        started_at: When the project was opened.
        ended_at: When the project was closed or, while it is open, the last
            moment the session is known to have reached.
        counted: Time embroidering up to counted_at, without the pauses.
        counted_at: Since when the time runs, or None while it does not.
    """

    started_at: datetime
    ended_at: datetime
    counted: timedelta = timedelta()
    counted_at: datetime | None = None

    @classmethod
    def start(cls, at: datetime) -> Self:
        """Start a session, with the time running.

        Args:
            at: When the project was opened.

        Returns:
            The new session.
        """
        return cls(at, at, counted_at=at)

    @property
    def running(self) -> bool:
        """Whether the time is running: not paused and not ended."""
        return self.counted_at is not None

    def duration(self, at: datetime) -> timedelta:
        """Return the time embroidering, without the pauses.

        A clock set back never takes away time already counted.

        Args:
            at: The current moment.

        Returns:
            The time embroidering up to that moment.
        """
        if self.counted_at is None:
            return self.counted
        return self.counted + max(at - self.counted_at, timedelta())

    def reach(self, at: datetime) -> Self:
        """Bring the session to the current moment, still running or paused.

        Args:
            at: The current moment.

        Returns:
            The session with its time and end updated.
        """
        return replace(
            self,
            ended_at=max(at, self.ended_at),
            counted=self.duration(at),
            counted_at=at if self.running else None,
        )

    def pause(self, at: datetime) -> Self:
        """Stop the time. Pausing twice changes nothing more.

        Args:
            at: When the person paused, or closed the project.

        Returns:
            The paused session.
        """
        return replace(self.reach(at), counted_at=None)

    def resume(self, at: datetime) -> Self:
        """Let the time run again; a session already running goes on.

        Args:
            at: When the person came back.

        Returns:
            The running session.
        """
        return replace(self.reach(at), counted_at=at)
