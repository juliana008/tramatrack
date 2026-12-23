"""Use case to reopen a project where the person left it (RF26)."""

from tramatrack.application.ports import ViewStateRepository
from tramatrack.domain.view_state import ViewState


class KeepViewState:
    """Open and save the view state of a project."""

    def __init__(self, repository: ViewStateRepository) -> None:
        """Build the use case.

        Args:
            repository: Where the view states are saved.
        """
        self._repository = repository

    def open(self, project_id: int) -> ViewState | None:
        """Return the view state saved for a project.

        Args:
            project_id: Identifier of the project.

        Returns:
            The state, or None when the project was never viewed.
        """
        return self._repository.load(project_id)

    def save(self, project_id: int, state: ViewState) -> None:
        """Save the view state of a project.

        Args:
            project_id: Identifier of the project.
            state: The state to keep.
        """
        self._repository.save(project_id, state)
