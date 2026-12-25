"""Opens the window of skeins spent and connects it to the use cases."""

import sqlite3
from collections.abc import Callable, Mapping
from functools import partial

from PySide6.QtWidgets import QWidget

from tramatrack.application.spent_skeins import ManageSpentSkeins
from tramatrack.domain.threads import Thread
from tramatrack.ui.spent_dialog import SpentDialog


class SpentPresenter:
    """Show the skeins spent of one project at a time."""

    def __init__(self, spent: ManageSpentSkeins, parent: QWidget) -> None:
        """Keep what the window needs.

        Args:
            spent: Use cases for the skeins spent.
            parent: Widget the window belongs to.
        """
        self._spent = spent
        self._parent = parent
        self.dialog: SpentDialog | None = None

    def open(
        self,
        project_id: int,
        then: Callable[[], None] | None = None,
        *,
        only_unanswered: bool = False,
    ) -> bool:
        """Open the window of a project.

        Args:
            project_id: Identifier of the project.
            then: Called when the window closes.
            only_unanswered: Open only when there is something to ask: colors
                to list in a project the person has not confirmed yet.

        Returns:
            Whether the window was opened.
        """
        try:
            sheet = self._spent.sheet(project_id)
        except sqlite3.Error:
            return False
        if sheet is None or (only_unanswered and (sheet.informed or not sheet.colors)):
            return False
        dialog = SpentDialog(
            sheet,
            partial(self._spent.add, project_id),
            partial(self._inform, project_id),
            self._parent,
        )
        self.dialog = dialog
        if then is not None:
            dialog.finished.connect(lambda _result: then())
        dialog.finished.connect(dialog.deleteLater)
        dialog.open()
        return True

    def _inform(
        self, project_id: int, counts: Mapping[Thread, int], take: bool
    ) -> None:
        self._spent.inform(project_id, counts, take=take)
