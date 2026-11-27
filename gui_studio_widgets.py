# -*- coding: utf-8 -*-
"""Reusable modern PyQt6 UI primitives for AutoClip Studio.

Built from scratch with zero dependency on legacy gui_app_mobile widgets.
"""

import os
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtCore import QUrl
from PyQt6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class SectionCard(QFrame):
    """Elevated surface card with title, optional subtitle, and header-right slot."""

    def __init__(self, title: str = "", subtitle: str = "", parent=None):
        super().__init__(parent)
        self.setProperty("card", True)
        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(16, 14, 16, 14)
        self._outer.setSpacing(12)

        if title or subtitle:
            self.header_row = QHBoxLayout()
            self.header_row.setSpacing(8)
            txt = QVBoxLayout()
            txt.setSpacing(2)
            if title:
                lbl = QLabel(title)
                lbl.setProperty("title", True)
                txt.addWidget(lbl)
            if subtitle:
                sub = QLabel(subtitle)
                sub.setProperty("muted", True)
                sub.setWordWrap(True)
                txt.addWidget(sub)
            self.header_row.addLayout(txt, 1)
            self._outer.addLayout(self.header_row)
        else:
            self.header_row = None

        self.body = QVBoxLayout()
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(10)
        self._outer.addLayout(self.body)

    def add_header_widget(self, widget: QWidget):
        if self.header_row is not None:
            self.header_row.addWidget(widget)


class MetricTile(QFrame):
    """Compact KPI metric card for real artifact statistics."""

    def __init__(self, label: str, value: str = "0", sub: str = "", parent=None):
        super().__init__(parent)
        self.setProperty("card", True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(4)

        self.label_widget = QLabel(label)
        self.label_widget.setProperty("muted", True)
        self.value_widget = QLabel(value)
        self.value_widget.setStyleSheet("font-size:24px;font-weight:800;")
        self.sub_widget = QLabel(sub)
        self.sub_widget.setProperty("muted", True)

        layout.addWidget(self.label_widget)
        layout.addWidget(self.value_widget)
        if sub:
            layout.addWidget(self.sub_widget)
        else:
            self.sub_widget.hide()

    def set_metric(self, value: str, sub: str = ""):
        self.value_widget.setText(str(value))
        if sub:
            self.sub_widget.setText(sub)
            self.sub_widget.show()
        else:
            self.sub_widget.hide()


class PathPicker(QWidget):
    """Modern folder/file picker with browse and open-in-Explorer buttons."""

    path_changed = pyqtSignal(str)

    def __init__(self, placeholder: str = "选择目录...", file_filter: str = "", parent=None):
        super().__init__(parent)
        self._file_filter = file_filter
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)

        self.edit = QLineEdit()
        self.edit.setPlaceholderText(placeholder)
        self.edit.editingFinished.connect(lambda: self.path_changed.emit(self.text()))

        self.btn_browse = QPushButton("浏览")
        self.btn_browse.clicked.connect(self._browse)

        self.btn_open = QPushButton("打开")
        self.btn_open.setProperty("role", "ghost")
        self.btn_open.setToolTip("在资源管理器中打开目录")
        self.btn_open.clicked.connect(self._open_folder)

        row.addWidget(self.edit, 1)
        row.addWidget(self.btn_browse)
        row.addWidget(self.btn_open)

    def text(self) -> str:
        return self.edit.text().strip()

    def setText(self, value: str):
        self.edit.setText(value or "")

    def _browse(self):
        start = self.text() if os.path.exists(self.text()) else ""
        if self._file_filter:
            path, _ = QFileDialog.getOpenFileName(self, "选择文件", start, self._file_filter)
        else:
            path = QFileDialog.getExistingDirectory(self, "选择目录", start)
        if path:
            self.edit.setText(path)
            self.path_changed.emit(path)

    def _open_folder(self):
        p = self.text()
        target = p if os.path.isdir(p) else os.path.dirname(p)
        if target and os.path.isdir(target):
            QDesktopServices.openUrl(QUrl.fromLocalFile(target))


class SubtitlePreviewBox(QFrame):
    """Live visual preview of Step 5 subtitle typography & colors."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(96)
        self.setStyleSheet(
            "QFrame{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #111827,stop:1 #1E293B);"
            "border-radius:8px;border:1px solid #334155;}"
        )
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.sample = QLabel("这是一条实时字幕样式预览 Subtitle Preview")
        self.sample.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.sample)
        self.update_style("Microsoft YaHei UI", 20, "#FFFFFF")

    @staticmethod
    def ass_to_hex(ass_color: str, fallback: str = "#FFFFFF") -> str:
        s = (ass_color or "").strip().upper()
        # ASS format: &HAABBGGRR or &HBBGGRR
        if s.startswith("&H"):
            hex_part = s[2:].rstrip("&")
            if len(hex_part) == 8:
                bb, gg, rr = hex_part[2:4], hex_part[4:6], hex_part[6:8]
                return f"#{rr}{gg}{bb}"
            if len(hex_part) == 6:
                bb, gg, rr = hex_part[0:2], hex_part[2:4], hex_part[4:6]
                return f"#{rr}{gg}{bb}"
        if s.startswith("#") and len(s) == 7:
            return s
        return fallback

    def update_style(self, font_family: str, font_size: int, primary_color: str):
        css_color = self.ass_to_hex(primary_color, "#FFFFFF")
        preview_px = max(14, min(28, int(font_size * 0.28)))
        self.sample.setStyleSheet(
            f"color:{css_color};font-family:'{font_family}','Microsoft YaHei UI';"
            f"font-size:{preview_px}px;font-weight:700;background:transparent;border:none;"
        )
