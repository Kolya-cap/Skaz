"""The Speech models section of the Settings window."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from skaz.model_manager import ModelManager
from skaz.models import CATALOG, SpeechModel, gigabytes


class ModelRow(QFrame):
    def __init__(self, model: SpeechModel, manager: ModelManager) -> None:
        super().__init__()
        self._model, self._manager = model, manager
        self._title = QLabel()
        about = QLabel(f"{model.about}\n{model.languages}")
        about.setWordWrap(True)
        about.setStyleSheet("color: #8e8e93; font-size: 11px;")
        self._error = QLabel()
        self._error.setWordWrap(True)
        self._error.setStyleSheet("color: #ff453a; font-size: 11px;")
        self._bar = QProgressBar()
        self._bar.setRange(0, 100)
        self._main, self._delete = QPushButton(), QPushButton("Delete")
        self._main.clicked.connect(self._act)
        self._delete.clicked.connect(self._ask_delete)
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 6, 0, 6)
        grid.setColumnStretch(0, 1)
        top = Qt.AlignmentFlag.AlignTop
        grid.addWidget(self._title, 0, 0)
        grid.addWidget(about, 1, 0)
        grid.addWidget(self._bar, 2, 0)
        grid.addWidget(self._error, 3, 0)
        grid.addWidget(self._main, 0, 1, 2, 1, top)
        grid.addWidget(self._delete, 0, 2, 2, 1, top)
        self.refresh()

    def refresh(self) -> None:
        state = self._manager.states[self._model.key]
        here = state.kind in ("ready", "loading", "active")
        used = {"active": "  ✓ In use", "loading": "  Loading…"}
        self._title.setText(
            f"<b>{self._model.name}</b>"
            f" <span style='color:#34c759'>{used.get(state.kind, '')}</span>"
        )
        labels = {
            "absent": f"Download {gigabytes(self._model)}",
            "downloading": "Cancel",
        }
        self._main.setText(labels.get(state.kind, "Use"))
        self._main.setEnabled(state.kind not in ("active", "loading"))
        self._delete.setVisible(here)
        self._delete.setEnabled(state.kind == "ready")
        self._bar.setVisible(state.kind == "downloading")
        self._bar.setValue(round(state.fraction * 100))
        self._error.setText(state.error)
        self._error.setVisible(bool(state.error))

    def _act(self) -> None:
        key, kind = self._model.key, self._manager.states[self._model.key].kind
        if kind == "absent":
            self._manager.download(key)
        elif kind == "downloading":
            self._manager.cancel(key)
            self._main.setEnabled(False)
        elif kind == "ready":
            self._manager.use(key)

    def _ask_delete(self) -> None:
        answer = QMessageBox.question(
            self,
            "Delete the model?",
            f"Delete {self._model.name} from this computer?"
            f" Getting it back means downloading {gigabytes(self._model)}.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._manager.delete(self._model.key)


class ModelsBox(QWidget):
    def __init__(self, manager: ModelManager) -> None:
        super().__init__()
        rows = {key: ModelRow(m, manager) for key, m in CATALOG.items()}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        for row in rows.values():
            layout.addWidget(row)
        manager.changed.connect(lambda key: rows[key].refresh())
