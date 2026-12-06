from __future__ import annotations
from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import Qt, Signal, QPoint, QRect, QRectF, QEvent, QTimer
from PySide6.QtGui import QPainter, QPainterPath, QColor, QPen
from PySide6.QtWidgets import QWidget, QFrame, QVBoxLayout, QHBoxLayout, QLabel, QPushButton

from UI.Theme import theme

@dataclass
class TutorialStep:
    title: str
    text: str
    target: Callable[[], QWidget | None] | None = None
    before: Callable[[], None] | None = None

class TutorialOverlay(QWidget):
    finished = Signal()

    def __init__(self, parent: QWidget, steps: list[TutorialStep]):
        super().__init__(parent)
        self.host = parent
        self.steps = steps
        self.index = 0
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        parent.installEventFilter(self)

        self.card = QFrame(self)
        self.card.setObjectName("tutorialCard")
        self.card.setFixedWidth(320)
        self.card.setStyleSheet(f"""
            QFrame#tutorialCard {{
                background-color: {theme.background};
                border: 1px solid {theme.info};
                border-radius: 12px;
            }}
            QLabel {{
                background: transparent;
                color: {theme.primaryText};
            }}
            QPushButton {{
                background-color: #21212e;
                color: {theme.primaryText};
                border: none;
                border-radius: 8px;
                padding: 6px 12px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: #2b2b3b;
            }}
            QPushButton#primary {{
                background-color: {theme.info};
            }}
        """)

        self.titleLabel = QLabel()
        self.titleLabel.setStyleSheet("""
            font-size: 16px;
            font-weight: bold;
        """)
        self.bodyLabel = QLabel()
        self.bodyLabel.setWordWrap(True)
        self.counterLabel = QLabel()
        self.counterLabel.setStyleSheet(f"""
            color: {theme.secondaryText};
            font-size: 10px;
        """)

        self.skipBtn = QPushButton("Skip")
        self.backBtn = QPushButton("Back")
        self.nextBtn = QPushButton("Next")
        self.nextBtn.setObjectName("primary")
        self.skipBtn.clicked.connect(self._finish)
        self.backBtn.clicked.connect(self.back)
        self.nextBtn.clicked.connect(self.next)

        buttons = QHBoxLayout()
        buttons.addWidget(self.counterLabel)
        buttons.addStretch()
        buttons.addWidget(self.skipBtn)
        buttons.addWidget(self.backBtn)
        buttons.addWidget(self.nextBtn) 

        layout = QVBoxLayout(self.card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)
        layout.addWidget(self.titleLabel)
        layout.addWidget(self.bodyLabel)
        layout.addLayout(buttons)

        self.hide()

    def start(self):
        self.index = 0
        self.setGeometry(self.host.rect())
        self.show()
        self.raise_()
        self.setFocus()
        self._showStep()

    def next(self):
        if self.index >= len(self.steps) - 1:
            self._finish()
        else:
            self.index += 1
            self._showStep()

    def back(self):
        if self.index > 0:
            self.index -= 1
            self._showStep()

    def _finish(self):
        self.hide()
        self.host.removeEventFilter(self)
        self.finished.emit()
        self.deleteLater()

    def _showStep(self):
        step = self.steps[self.index]
        if step.before:
            step.before()
        self.titleLabel.setText(step.title)
        self.bodyLabel.setText(step.text)
        self.counterLabel.setText(f"{self.index + 1} / {len(self.steps)}")
        self.backBtn.setVisible(self.index > 0)
        self.nextBtn.setText("Finish" if self.index == len(self.steps) - 1 else "Next")
        self.card.adjustSize()
        QTimer.singleShot(0, self._reposition)

    def _targetRect(self) -> QRect | None:
        step = self.steps[self.index]
        target = step.target() if step.target else None
        if target is None or not target.isVisible():
            return None
        topLeft = target.mapTo(self.host, QPoint(0, 0))
        return QRect(topLeft, target.size()).adjusted(-6, -6, 6, 6)

    def _reposition(self):
        hole = self._targetRect()
        self.card.adjustSize()
        # ? Card Width, Card Heigh, Space between
        cw, ch, gap = self.card.width(), self.card.height(), 16
        bounds = self.rect()

        if hole is None:
            pos = QPoint((bounds.width() - cw) // 2, (bounds.height() - ch) // 2)
        else:
            # ? Candidates are (in order): below, above, right, and left
            candidates = [
                QPoint(hole.center().x() - cw // 2, hole.bottom() + gap),
                QPoint(hole.center().x() - cw // 2, hole.top() - ch - gap),
                QPoint(hole.right() + gap, hole.center().y() - ch // 2),
                QPoint(hole.left() - cw - gap, hole.center().y() - ch // 2)
            ]
            pos = None
            for c in candidates:
                r = QRect(c, self.card.size())
                if bounds.contains(r) and not r.intersects(hole):
                    pos = c
                    break
            # ? Occurs if the card is large
            if pos is None:
                pos = QPoint(hole.center().x() - cw // 2, hole.bottom() - ch - gap)
            # ! `8` is chosen arbitrarily. We can adjust it as necessary
            pos.setX(max(8, min(pos.x(), bounds.width() - cw - 8)))
            pos.setY(max(8, min(pos.y(), bounds.height() - ch - 8)))
        self.card.move(pos)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRect(QRectF(self.rect()))
        hole = self._targetRect()
        if hole:
            cut = QPainterPath()
            cut.addRoundedRect(QRectF(hole), 12, 12)
            path = path.subtracted(cut)
        p.fillPath(path, QColor(0, 0, 0, 185))
        if hole:
            p.setPen(QPen(QColor(theme.info), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(hole, 12, 12)

    def eventFilter(self, obj, event):
        if obj is self.host and event.type() == QEvent.Type.Resize:
            self.setGeometry(self.host.rect())
            self._reposition()
        return super().eventFilter(obj, event)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self._finish()
        elif e.key() in (Qt.Key.Key_Right, Qt.Key.Key_Return):
            self.next()
        elif e.key() == Qt.Key.Key_Left:
            self.back()