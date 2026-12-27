"""Connects the "Galeria" screen to the photo use cases."""

from tramatrack.application.photos import ManagePhotos
from tramatrack.ui.gallery_page import GalleryPage


class GalleryPresenter:
    """Forward the screen's requests to the use cases and show the result.

    Qt holds the connected methods weakly: keep a reference to the presenter
    for as long as the page is shown.
    """

    def __init__(self, page: GalleryPage, photos: ManagePhotos) -> None:
        """Connect the page.

        Args:
            page: The "Galeria" screen.
            photos: Use cases for photos.
        """
        self._page = page
        self._photos = photos
        page.filter_changed.connect(self._show_photos)
        page.open_requested.connect(self._open)

    def open(self) -> None:
        """Show the photos as the screen opens."""
        self._page.toast.hide()
        self.refresh()

    def refresh(self) -> None:
        """Show the projects with photos and the photos of the ones checked."""
        projects = {
            item.photo.project_id: item.project_name for item in self._photos.gallery()
        }
        self._page.show_projects(
            sorted(projects.items(), key=lambda pair: pair[1].casefold()),
            self._page.checked_projects(),
        )
        self._show_photos()

    def _show_photos(self) -> None:
        self._page.show_photos(self._photos.gallery(self._page.checked_projects()))

    def _open(self, photo_id: int) -> None:
        item = next((p for p in self._photos.gallery() if p.photo.id == photo_id), None)
        if item is None or not self._page.view_photo(item):
            return
        try:
            self._photos.remove(photo_id)
        except OSError:
            text = "Não foi possível apagar a foto."
        else:
            text = "Foto apagada."
        self.refresh()
        self._page.toast.show_message(text, can_undo=False)
