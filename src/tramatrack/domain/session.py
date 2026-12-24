"""Embroidery session: the time a project is open, without the pauses (RF34)."""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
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
        stitches: Stitches done in the session, by color index of the chart
            (RF35). Negative when more were unmarked than marked; colors with
            no change are left out.
    """

    started_at: datetime
    ended_at: datetime
    counted: timedelta = timedelta()
    counted_at: datetime | None = None
    stitches: Mapping[int, int] = field(default_factory=dict)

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
    def stitch_count(self) -> int:
        """Stitches done in the session, in all colors."""
        return sum(self.stitches.values())

    def count(self, before: Mapping[int, int], now: Mapping[int, int]) -> Self:
        """Count the stitches from how many of each color were and are done.

        Args:
            before: Stitches done of each color when the session started.
            now: Stitches done of each color at this moment.

        Returns:
            The session with its stitches updated.
        """
        changes = {
            color: now.get(color, 0) - before.get(color, 0)
            for color in before.keys() | now.keys()
        }
        return replace(self, stitches={c: n for c, n in changes.items() if n})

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
