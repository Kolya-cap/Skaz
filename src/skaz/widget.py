"""The Widget: a small floating panel shown only during a Dictation."""

import time
from collections import deque
from collections.abc import Callable
from typing import override

from PySide6.QtCore import QPoint, QPointF, QRectF, QSettings, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QGuiApplication,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QTextCharFormat,
    QTextLayout,
)
from PySide6.QtWidgets import QWidget

WIDTH, HEIGHT = 340, 48
LINE, MAX_LINES = 19, 4  # Live text below the level bars
BARS = 16
FLASH_MS = 1200
LOUD = 0.1  # RMS that fills a level bar


class Widget(QWidget):
    """Shows level bars and a timer while recording, then a short status.

    It never takes keyboard focus, so typing stays in the user's chat.
    Click it to stop recording, drag it to move it.
    """

    def __init__(
        self,
        level: Callable[[], float],
        on_click: Callable[[], None],
        settings: QSettings,
    ) -> None:
        super().__init__(
            None,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        # Skaz is never the active app; keep the panel visible anyway.
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.setFixedSize(WIDTH, HEIGHT)
        self._level, self._on_click, self._settings = level, on_click, settings
        self._levels: deque[float] = deque(maxlen=BARS)
        self._started = 0.0  # 0 when not recording
        self._text = self._detail = ""
        self._live: QTextLayout | None = None
        self._top = 0  # where the user wants the top edge
        self._press: QPoint | None = None
        self._origin = QPoint()
        self._dragged = False
        self._tick = QTimer(self)
        self._tick.timeout.connect(self._sample)
        self._hide = QTimer(self)
        self._hide.setSingleShot(True)
        self._hide.timeout.connect(self.hide)

    def recording(self, microphone: str) -> None:
        self._levels.extend([0.0] * BARS)
        self._started = time.monotonic()
        self._show("", microphone)
        self._tick.start(33)

    def live(self, steady: str, draft: str) -> None:
        """Show Live text; the draft is dimmed because it may change."""
        text = f"{steady} {draft}".strip()
        if not text:
            return
        layout = QTextLayout(text, QFont(self.font().family(), 13))
        dim = QTextLayout.FormatRange()
        dim.start, dim.length = len(text) - len(draft), len(draft)
        dim.format = QTextCharFormat()
        dim.format.setForeground(QColor(255, 255, 255, 140))
        layout.setFormats([dim])
        layout.beginLayout()
        while (line := layout.createLine()).isValid():
            line.setLineWidth(WIDTH - 40)
            line.setPosition(QPointF(0, (layout.lineCount() - 1) * LINE))
        layout.endLayout()
        self._live = layout
        lines = min(layout.lineCount(), MAX_LINES)
        # Only grow during a Dictation, so the panel does not jump.
        self._resize(max(self.height(), HEIGHT + lines * LINE + 10))
        self.update()

    def _resize(self, height: int) -> None:
        self.setFixedSize(WIDTH, height)
        bottom = self.screen().availableGeometry().bottom()
        self.move(self.x(), min(self._top, bottom - height))

    def busy(self, text: str) -> None:
        self._show(text, "")

    def flash(self, text: str, detail: str = "") -> None:
        self._show(text, detail)
        self._hide.start(FLASH_MS)

    def _show(self, text: str, detail: str) -> None:
        if text:
            self._started = 0.0
            self._tick.stop()
        self._text, self._detail = text, detail
        self._hide.stop()
        self._live = None
        if not self.isVisible():
            home = self._home()
            self._top = home.y()
            self.move(home)
        self._resize(HEIGHT)
        self.show()
        self.update()

    def _home(self) -> QPoint:
        if self._settings.contains("widget/x"):
            saved = QPoint(
                int(str(self._settings.value("widget/x"))),
                int(str(self._settings.value("widget/y"))),
            )
            if QGuiApplication.screenAt(saved) is not None:
                return saved
        screen = QGuiApplication.screenAt(QCursor.pos())
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        return QPoint(area.center().x() - WIDTH // 2, area.top() + 8)

    def _sample(self) -> None:
        self._levels.append(min(1.0, (self._level() / LOUD) ** 0.5))
        self.update()

    @override
    def paintEvent(self, event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(28, 28, 30, 230))
        radius = HEIGHT / 2
        p.drawRoundedRect(QRectF(self.rect()), radius, radius)
        white, gray = QColor(255, 255, 255), QColor(255, 255, 255, 150)
        if self._started:
            p.setBrush(white)
            for i, level in enumerate(self._levels):
                h = max(3.0, level * (HEIGHT - 20))
                p.drawRoundedRect(
                    QRectF(20 + i * 6, (HEIGHT - h) / 2, 3, h), 1.5, 1.5
                )
            seconds = int(time.monotonic() - self._started)
            p.setPen(white)
            p.setFont(QFont(p.font().family(), 13))
            p.drawText(
                QRectF(122, 0, 44, HEIGHT),
                Qt.AlignmentFlag.AlignVCenter,
                f"{seconds // 60}:{seconds % 60:02}",
            )
            p.setPen(gray)
            p.setFont(QFont(p.font().family(), 10))
            name = p.fontMetrics().elidedText(
                self._detail, Qt.TextElideMode.ElideRight, 156
            )
            p.drawText(
                QRectF(166, 0, 156, HEIGHT),
                Qt.AlignmentFlag.AlignVCenter,
                name,
            )
            if self._live:
                hidden = max(0, self._live.lineCount() - MAX_LINES)
                p.setPen(white)
                for i in range(hidden, self._live.lineCount()):
                    self._live.lineAt(i).draw(
                        p, QPointF(20, HEIGHT - 4 - hidden * LINE)
                    )
            return
        p.setPen(white)
        p.setFont(QFont(p.font().family(), 13))
        if not self._detail:
            p.drawText(
                QRectF(self.rect()), Qt.AlignmentFlag.AlignCenter, self._text
            )
            return
        h_center = Qt.AlignmentFlag.AlignHCenter
        p.drawText(
            QRectF(16, 4, WIDTH - 32, 24),
            h_center | Qt.AlignmentFlag.AlignBottom,
            self._text,
        )
        p.setPen(gray)
        p.setFont(QFont(p.font().family(), 10))
        p.drawText(
            QRectF(16, 28, WIDTH - 32, 16),
            h_center | Qt.AlignmentFlag.AlignTop,
            self._detail,
        )

    @override
    def mousePressEvent(self, event: QMouseEvent) -> None:
        self._press = event.globalPosition().toPoint()
        self._origin = self.pos()
        self._dragged = False

    @override
    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._press is None:
            return
        delta = event.globalPosition().toPoint() - self._press
        self._dragged = self._dragged or delta.manhattanLength() > 3
        if self._dragged:
            self.move(self._origin + delta)
            self._top = self.y()

    @override
    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._dragged:
            self._settings.setValue("widget/x", self.x())
            self._settings.setValue("widget/y", self.y())
        elif self._started:
            self._on_click()
        self._press = None
