"""A chart view that zooms and pans the same way on every screen.

The wheel scrolls up and down, Shift and the wheel scroll sideways, and Ctrl
and the wheel zoom in or out around the pointer. The view starts with the
whole chart in sight and keeps it so on resize until the person zooms.
"""

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QResizeEvent, QWheelEvent
from PySide6.QtWidgets import QGraphicsView, QHBoxLayout, QPushButton, QWidget

from tramatrack.ui.widgets import make_button

ZOOM_STEP = 1.25
"""Zoom change of one wheel notch or one button press."""
MAX_ZOOM = 16.0
"""Largest zoom, in screen pixels per chart pixel."""
MIN_FIT_SHARE = 0.5
"""Smallest zoom, as a share of the zoom that fits the whole chart. Real
size (1) is always allowed."""
WHEEL_NOTCH = 120
"""Wheel angle of one notch, in eighths of a degree."""
PREFERRED_PX = 200
"""Side a view asks for; the layout gives it whatever room there is."""


class ZoomView(QGraphicsView):
    """A graphics view with wheel zoom, sideways scroll and a fit mode."""

    def __init__(self) -> None:
        """Start fitted to the scene, with the zoom anchored at the pointer."""
        super().__init__()
        self._fitted = True
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt name)
        """Ask for little room, so a tall chart is fitted, never scrolled to.

        Also matters for views on hidden pages, which stretch the whole stack.
        """
        return QSize(PREFERRED_PX, PREFERRED_PX)

    @property
    def zoom(self) -> float:
        """Current zoom, in screen pixels per scene pixel."""
        return float(self.transform().m11())

    @property
    def fitted(self) -> bool:
        """Whether the view shows the whole scene and follows resizes."""
        return self._fitted

    def fit(self) -> None:
        """Show the whole scene, and keep it in sight on resize."""
        self._fitted = True
        self.fitInView(self.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def zoom_by(self, factor: float, *, at_pointer: bool = False) -> None:
        """Zoom in (factor above 1) or out, within limits.

        Args:
            factor: How much to multiply the zoom by.
            at_pointer: Keep the point under the pointer still, as with the
                wheel; otherwise the middle of the view stays still.
        """
        target = min(max(self.zoom * factor, self._min_zoom()), MAX_ZOOM)
        if target == self.zoom:
            return
        self._fitted = False
        anchor = (
            QGraphicsView.ViewportAnchor.AnchorUnderMouse
            if at_pointer
            else QGraphicsView.ViewportAnchor.AnchorViewCenter
        )
        self.setTransformationAnchor(anchor)
        self.scale(target / self.zoom, target / self.zoom)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)

    def zoom_in(self) -> None:
        """Zoom in one step around the middle of the view."""
        self.zoom_by(ZOOM_STEP)

    def zoom_out(self) -> None:
        """Zoom out one step around the middle of the view."""
        self.zoom_by(1 / ZOOM_STEP)

    def wheelEvent(self, event: QWheelEvent) -> None:  # noqa: N802 (Qt name)
        """Ctrl zooms, Shift scrolls sideways, the wheel alone scrolls down."""
        modifiers = event.modifiers()
        delta = event.angleDelta()
        # Some systems turn Shift and the wheel into a sideways wheel.
        amount = delta.y() or delta.x()
        if modifiers & Qt.KeyboardModifier.ControlModifier:
            if amount:
                notches = amount / WHEEL_NOTCH
                self.zoom_by(ZOOM_STEP**notches, at_pointer=True)
            event.accept()
            return
        if modifiers & Qt.KeyboardModifier.ShiftModifier:
            bar = self.horizontalScrollBar()
            bar.setValue(bar.value() - round(amount * bar.singleStep() / 40))
            event.accept()
            return
        super().wheelEvent(event)

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        """Keep the whole chart in sight until the person zooms."""
        super().resizeEvent(event)
        if self._fitted:
            self.fitInView(self.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def _min_zoom(self) -> float:
        rect = self.sceneRect()
        viewport = self.viewport().rect()
        if rect.width() <= 0 or rect.height() <= 0 or viewport.width() <= 0:
            return 0.05
        fit = min(viewport.width() / rect.width(), viewport.height() / rect.height())
        return max(0.01, min(1.0, fit * MIN_FIT_SHARE))


class ZoomButtons(QWidget):
    """The "−", "Ver tudo" and "+" buttons of a ZoomView."""

    def __init__(self, view: ZoomView) -> None:
        """Make the buttons act on a view.

        Args:
            view: The view to zoom.
        """
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.zoom_out_button = self._button("−", "Diminuir o zoom (Ctrl + roda)")
        self.fit_button = self._button("Ver tudo", "Ver o gráfico inteiro")
        self.zoom_in_button = self._button("+", "Aumentar o zoom (Ctrl + roda)")
        self.zoom_out_button.clicked.connect(view.zoom_out)
        self.fit_button.clicked.connect(view.fit)
        self.zoom_in_button.clicked.connect(view.zoom_in)
        for button in (self.zoom_out_button, self.fit_button, self.zoom_in_button):
            row.addWidget(button)

    @staticmethod
    def _button(text: str, tip: str) -> QPushButton:
        button = make_button(text)
        button.setToolTip(tip)
        button.setAccessibleName(tip)
        return button
