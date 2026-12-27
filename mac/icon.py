"""Draws the app icon: a ring, like in the menu bar, until the mascot exists.

Usage: icon.py FILE.icns
"""

import sys

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen

SIZE = 1024
MARGIN = 100  # the empty border Apple's icon grid asks for

image = QImage(SIZE, SIZE, QImage.Format.Format_ARGB32)
image.fill(Qt.GlobalColor.transparent)
painter = QPainter(image)
painter.setRenderHint(QPainter.RenderHint.Antialiasing)
painter.setPen(Qt.PenStyle.NoPen)
painter.setBrush(QColor("#1c1c1e"))
side = SIZE - 2 * MARGIN
painter.drawRoundedRect(QRectF(MARGIN, MARGIN, side, side), 185, 185)
painter.setBrush(Qt.BrushStyle.NoBrush)
painter.setPen(QPen(QColor("white"), 64))
painter.drawEllipse(QPointF(SIZE / 2, SIZE / 2), 220, 220)
painter.end()
if not image.save(sys.argv[1]):
    raise SystemExit("Could not write the icon.")
