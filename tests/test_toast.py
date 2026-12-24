from PySide6.QtWidgets import QApplication, QWidget

from tramatrack.ui.toast import VISIBLE_MS, Toast


def test_the_notice_goes_away_after_ten_seconds(qapp: QApplication) -> None:
    parent = QWidget()
    toast = Toast(parent)

    toast.show_message("Projeto movido para a lixeira.")

    assert VISIBLE_MS == 10_000
    assert toast.expiry.isActive()
    assert toast.expiry.interval() == VISIBLE_MS
    toast.expiry.timeout.emit()
    assert toast.isHidden()
