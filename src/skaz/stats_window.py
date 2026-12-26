"""The Stats window."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGridLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from skaz.models import CATALOG
from skaz.stats import Stats, summarize

HEAD = [
    "Speech model",
    "Dictations",
    "Spoken",
    "Usual wait",
    "Empty",
    "Failed",
]


def duration(seconds: float) -> str:
    minutes, rest = divmod(round(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours} h {minutes} min"
    return f"{minutes} min {rest} s" if minutes else f"{rest} s"


class StatsWindow(QWidget):
    def __init__(self, stats: Stats) -> None:
        super().__init__()
        self._stats = stats
        self.setWindowTitle("Skaz Stats")
        self._layout = QVBoxLayout(self)
        self._table: QWidget | None = None
        self._since = QLabel()
        self._since.setStyleSheet("color: #8e8e93; font-size: 11px;")
        self._clear = QPushButton("Clear Stats")
        self._clear.clicked.connect(self._on_clear)
        self._layout.addWidget(self._since)
        self._layout.addWidget(
            self._clear, alignment=Qt.AlignmentFlag.AlignRight
        )

    def refresh(self) -> None:
        entries = self._stats.entries()
        if self._table:
            self._layout.removeWidget(self._table)
            self._table.hide()  # it is deleted only a moment later
            self._table.deleteLater()
        self._table = QWidget()
        grid = QGridLayout(self._table)
        grid.setHorizontalSpacing(24)
        lines = [[f"<b>{title}</b>" for title in HEAD]]
        for row in summarize(entries):
            model = CATALOG.get(row.model)
            lines.append(
                [
                    model.name if model else row.model,
                    str(row.dictations),
                    duration(row.speech),
                    f"{row.wait:.1f} s" if row.wait else "–",
                    str(row.nothing),
                    str(row.failed),
                ]
            )
        for y, line in enumerate(lines):
            for x, text in enumerate(line):
                label = QLabel(text)
                if x:
                    label.setAlignment(Qt.AlignmentFlag.AlignRight)
                grid.addWidget(label, y, x)
        self._layout.insertWidget(0, self._table)
        local = "Only on this computer, only numbers, never your text."
        self._since.setText(
            f"Since {entries[0].day}. {local}"
            if entries
            else f"No Dictations yet. {local}"
        )
        self._clear.setEnabled(bool(entries))
        self.adjustSize()

    def _on_clear(self) -> None:
        self._stats.clear()
        self.refresh()
