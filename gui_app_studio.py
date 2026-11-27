# -*- coding: utf-8 -*-
"""AutoClip Studio — Standalone Ground-Up PyQt6 Desktop Application.

Completely redesigned from scratch with zero legacy UI inheritance or widget reparenting.
Uses pure backend task threads (WorkerThread / MemeSearchThread) and reads/writes
``configs/gui_config.json`` and ``configs/streamers/*.json`` compatibly.
"""

import json
import os
import sys
from datetime import datetime

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QPalette, QPixmap, QSyntaxHighlighter, QTextCharFormat
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from gui_app_mobile import CONFIG_FILE, PROJECT_ROOT, WHISPER_MODEL_DIR, MemeSearchThread, WorkerThread
from gui_streamer_editor import STREAMER_CONFIG_DIR, StreamerConfigPanel
from gui_studio_theme import STUDIO_TOKENS, build_studio_qss, set_studio_theme
from gui_studio_widgets import MetricTile, PathPicker, SectionCard, SubtitlePreviewBox


STEP_META = [
    (1, "素材准备", "FLV 无损转 MP4 · 竖屏转横屏 · 弹幕压制"),
    (2, "字幕识别", "批量转写音视频生成 SRT（默认 FireRedASR2S）"),
    (3, "高光提取", "结合字幕与弹幕用 LLM 提取高光切片区间"),
    (4, "视频切片", "按 Data_source.txt 批量切出独立片段"),
    (5, "字幕烧录", "切片重新识别并压制硬字幕（_subbed.mp4）"),
    (6, "封面生成", "为切片批量生成多风格标题封面图"),
    (7, "投稿管理", "管理 upload_manifest.json 并分批投稿 B 站"),
]

COLOR_PRESETS = {
    "经典白字黑边": ("&H00FFFFFF", "&H00000000"),
    "活力黄字黑边": ("&H0000FFFF", "&H00000000"),
    "暖杏粉字黑边": ("&H00F6DCB7", "&H00000000"),
    "冰蓝白边": ("&H00FFE6A8", "&H00000000"),
}


class StudioLogHighlighter(QSyntaxHighlighter):
    """Syntax highlighter for the bottom log terminal."""

    def __init__(self, doc):
        super().__init__(doc)
        self._fmts = {}
        self.refresh()

    def refresh(self):
        t = STUDIO_TOKENS
        mapping = {
            "ERROR": t["error"],
            "SUCCESS": t["success"],
            "WARNING": t["warning"],
            "INFO": t["text_secondary"],
        }
        self._fmts.clear()
        for lvl, col in mapping.items():
            f = QTextCharFormat()
            f.setForeground(QColor(col))
            if lvl != "INFO":
                f.setFontWeight(QFont.Weight.Bold)
            self._fmts[lvl] = f
        self._ts_fmt = QTextCharFormat()
        self._ts_fmt.setForeground(QColor(t["muted"]))
        self.rehighlight()

    def highlightBlock(self, text: str):
        end = text.find("]")
        if text.startswith("[") and end > 0:
            self.setFormat(0, end + 1, self._ts_fmt)
        for lvl, fmt in self._fmts.items():
            tag = f"[{lvl}]"
            pos = text.find(tag)
            if pos >= 0:
                self.setFormat(pos, len(text) - pos, fmt)
                break


class AutoClipStudioWindow(QMainWindow):
    """Brand-new standalone PyQt6 desktop studio for AutoClip."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("AutoClip Studio")
        self.resize(1380, 860)
        self.setMinimumSize(1060, 660)

        self.config = self._load_gui_config()
        self._theme_name = self.config.get("ui_theme", "dark")
        self._llm_keys = {}
        self._last_provider = "siliconflow"
        self.worker = None
        self._meme_worker = None
        self._log_entries = []
        self._log_filter = "all"
        self._nav_buttons = {}
        self._rail_badges = {}
        self._overview_cards = {}
        self._manifest_rows = []
        self._manifest_items = []
        self._current_nav = "overview"

        self._build_ui()
        self._apply_theme(self._theme_name, persist=False)
        self._reload_streamers()
        self._restore_config()
        QTimer.singleShot(100, self._refresh_all_views)
        QTimer.singleShot(250, self._refresh_bili_status)

    # ------------------------------------------------------------------
    # Config I/O (100% compatible with configs/gui_config.json)
    # ------------------------------------------------------------------

    def _load_gui_config(self) -> dict:
        try:
            if os.path.exists(CONFIG_FILE):
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
        except Exception:
            pass
        return {}

    def _save_gui_config(self):
        existing = self._load_gui_config()
        cfg = dict(existing) if isinstance(existing, dict) else {}
        cur_prov = self.set_provider.currentData() or "siliconflow"
        self._llm_keys[cur_prov] = self.set_api_key.text().strip()
        cfg.update({
            "ui_theme": self._theme_name,
            "global_input_dir": self.top_dir.text(),
            "global_streamer": self.top_streamer.currentText().strip(),
            "llm_provider": cur_prov,
            "llm_api_keys": dict(self._llm_keys),
            "global_api_key": self.set_api_key.text().strip(),
            "global_model": self.set_model.currentText().strip(),
            "asr_engine": self.s2_engine.currentData(),
            "funasr_model": self.s2_funasr_model.currentData(),
            "funasr_speaker": self.s2_speaker.isChecked(),
            "whisper_lang": self.s2_lang.currentText(),
            "subtitle_asr_engine": self.s5_engine.currentData(),
            "subtitle_asr_lang": self.s5_lang.currentText(),
            "subtitle_skip_asr": self.s5_skip_asr.isChecked(),
            "subtitle_font": self.s5_font.currentText(),
            "subtitle_size": self.s5_size.value(),
            "subtitle_color": self.s5_color.text().strip(),
            "subtitle_outline": self.s5_outline_color.text().strip(),
            "subtitle_outline_w": self.s5_outline_w.value(),
            "subtitle_shadow": self.s5_shadow.isChecked(),
            "subtitle_margin": self.s5_margin.value(),
            "subtitle_orient": self.s5_orient.currentText(),
            "cover_style": self.s6_style.currentIndex(),
            "cover_font": self.s6_font.currentData() or self.s6_font.currentText(),
        })
        try:
            os.makedirs(os.path.dirname(CONFIG_FILE), exist_ok=True)
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
        except Exception as exc:
            self.log(f"保存配置失败: {exc}", "warning")

    def _restore_config(self):
        cfg = self.config
        self.top_dir.setText(cfg.get("global_input_dir", ""))
        streamer = cfg.get("global_streamer", "")
        if streamer:
            self.top_streamer.setCurrentText(streamer)

        self._llm_keys = dict(cfg.get("llm_api_keys") or {})
        legacy = cfg.get("global_api_key", "")
        if legacy and not self._llm_keys.get("siliconflow"):
            self._llm_keys["siliconflow"] = legacy
        for p in ("siliconflow", "deepseek", "opencode-go", "zhipu", "zhipu-coding"):
            self._llm_keys.setdefault(p, "")
        prov = cfg.get("llm_provider", "siliconflow")
        self._last_provider = prov
        pidx = self.set_provider.findData(prov)
        if pidx >= 0:
            self.set_provider.blockSignals(True)
            self.set_provider.setCurrentIndex(pidx)
            self.set_provider.blockSignals(False)
        self.set_api_key.setText(self._llm_keys.get(prov, ""))
        self._sync_model_options_for_provider(prov, preferred=cfg.get("global_model", ""))

        idx2 = self.s2_engine.findData(cfg.get("asr_engine", "firered"))
        if idx2 >= 0:
            self.s2_engine.setCurrentIndex(idx2)
        self.s2_lang.setCurrentText(cfg.get("whisper_lang", "zh"))
        self.s2_speaker.setChecked(bool(cfg.get("funasr_speaker", False)))

        idx5 = self.s5_engine.findData(cfg.get("subtitle_asr_engine", "firered"))
        if idx5 >= 0:
            self.s5_engine.setCurrentIndex(idx5)
        self.s5_lang.setCurrentText(cfg.get("subtitle_asr_lang", "zh"))
        self.s5_skip_asr.setChecked(bool(cfg.get("subtitle_skip_asr", False)))
        if cfg.get("subtitle_font"):
            self.s5_font.setCurrentText(cfg.get("subtitle_font"))
        self.s5_size.setValue(int(cfg.get("subtitle_size", 80) or 80))
        self.s5_color.setText(cfg.get("subtitle_color", "&H00FFFFFF"))
        self.s5_outline_color.setText(cfg.get("subtitle_outline", "&H00000000"))
        self.s5_outline_w.setValue(int(cfg.get("subtitle_outline_w", 6) or 6))
        self.s5_shadow.setChecked(bool(cfg.get("subtitle_shadow", True)))
        self.s5_margin.setValue(int(cfg.get("subtitle_margin", 90) or 90))
        self.s5_orient.setCurrentText(cfg.get("subtitle_orient", "auto"))
        self._update_subtitle_preview()

        if isinstance(cfg.get("cover_style"), int):
            self.s6_style.setCurrentIndex(max(0, min(cfg["cover_style"], self.s6_style.count() - 1)))

    def closeEvent(self, event):
        self._save_gui_config()
        super().closeEvent(event)

    # ------------------------------------------------------------------
    # Shell Construction
    # ------------------------------------------------------------------

    def _build_ui(self):
        central = QWidget()
        central.setObjectName("studioRoot")
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_top_bar())

        self._splitter = QSplitter(Qt.Orientation.Vertical)
        self._splitter.setChildrenCollapsible(False)

        body = QWidget()
        body_row = QHBoxLayout(body)
        body_row.setContentsMargins(0, 0, 0, 0)
        body_row.setSpacing(0)
        body_row.addWidget(self._build_left_rail())
        body_row.addWidget(self._build_workspace(), 1)

        self._splitter.addWidget(body)
        self._splitter.addWidget(self._build_bottom_dock())
        self._splitter.setStretchFactor(0, 1)
        self._splitter.setStretchFactor(1, 0)
        root.addWidget(self._splitter, 1)

        self._set_log_expanded(False)
        self._navigate("overview")

    def _build_top_bar(self):
        bar = QFrame()
        bar.setObjectName("studioTopBar")
        bar.setFixedHeight(56)
        row = QHBoxLayout(bar)
        row.setContentsMargins(16, 8, 16, 8)
        row.setSpacing(10)

        brand = QLabel("AutoClip")
        brand.setStyleSheet("font-size:16px;font-weight:800;letter-spacing:0.3px;")
        pill = QLabel("Studio")
        pill.setProperty("pill", "active")
        row.addWidget(brand)
        row.addWidget(pill)

        self.top_dir = PathPicker("选择录播目录...")
        self.top_dir.path_changed.connect(lambda _: self._refresh_all_views())
        row.addWidget(self.top_dir, 1)

        self.top_streamer = QComboBox()
        self.top_streamer.setEditable(True)
        self.top_streamer.setMinimumWidth(148)
        self.top_streamer.currentTextChanged.connect(self._on_streamer_changed)
        row.addWidget(self.top_streamer)

        btn_run_all = QPushButton("▶ 一键全流程")
        btn_run_all.setProperty("role", "primary")
        btn_run_all.clicked.connect(self._run_full_pipeline)
        row.addWidget(btn_run_all)

        btn_upload = QPushButton("投稿管理")
        btn_upload.setProperty("role", "secondary")
        btn_upload.clicked.connect(lambda: self._navigate("step_7"))
        row.addWidget(btn_upload)

        self.btn_theme = QPushButton("浅色")
        self.btn_theme.setFixedWidth(56)
        self.btn_theme.clicked.connect(self._toggle_theme)
        row.addWidget(self.btn_theme)

        self.btn_account = QPushButton("⚙ 设置")
        self.btn_account.clicked.connect(lambda: self._navigate("settings"))
        row.addWidget(self.btn_account)

        return bar

    def _build_left_rail(self):
        rail = QFrame()
        rail.setObjectName("studioRail")
        rail.setFixedWidth(216)
        layout = QVBoxLayout(rail)
        layout.setContentsMargins(10, 14, 10, 14)
        layout.setSpacing(4)

        sec1 = QLabel("工作台")
        sec1.setProperty("railSection", True)
        layout.addWidget(sec1)
        layout.addWidget(self._rail_btn("overview", "◉  流水线总览"))

        sec2 = QLabel("制作流程")
        sec2.setProperty("railSection", True)
        layout.addWidget(sec2)

        for step_no, name, _ in STEP_META:
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(4)
            btn = self._rail_btn(f"step_{step_no}", f"{step_no}. {name}")
            badge = QLabel("—")
            badge.setProperty("pill", "idle")
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            badge.setFixedWidth(48)
            self._rail_badges[step_no] = badge
            row.addWidget(btn, 1)
            row.addWidget(badge)
            layout.addLayout(row)

        sec3 = QLabel("系统与配置")
        sec3.setProperty("railSection", True)
        layout.addWidget(sec3)
        layout.addWidget(self._rail_btn("streamer_cfg", "✎  主播默认配置"))
        layout.addWidget(self._rail_btn("settings", "⚙  设置与账号"))

        layout.addStretch(1)

        self.rail_bili_pill = QLabel("B站: 检测中")
        self.rail_bili_pill.setProperty("pill", "idle")
        self.rail_bili_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.rail_bili_pill)
        return rail

    def _rail_btn(self, key: str, text: str) -> QPushButton:
        btn = QPushButton(text)
        btn.setProperty("railNav", True)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(lambda checked=False, k=key: self._navigate(k))
        self._nav_buttons[key] = btn
        return btn

    def _build_workspace(self):
        host = QWidget()
        host.setObjectName("studioWorkspace")
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 0, 0, 0)

        self.stack = QStackedWidget()
        self._page_keys = [
            "overview",
            "step_1", "step_2", "step_3", "step_4", "step_5", "step_6", "step_7",
            "streamer_cfg", "settings",
        ]
        self.stack.addWidget(self._wrap_scroll(self._build_page_overview()))
        self.stack.addWidget(self._wrap_scroll(self._build_page_step1()))
        self.stack.addWidget(self._wrap_scroll(self._build_page_step2()))
        self.stack.addWidget(self._wrap_scroll(self._build_page_step3()))
        self.stack.addWidget(self._wrap_scroll(self._build_page_step4()))
        self.stack.addWidget(self._wrap_scroll(self._build_page_step5()))
        self.stack.addWidget(self._wrap_scroll(self._build_page_step6()))
        self.stack.addWidget(self._wrap_scroll(self._build_page_step7()))

        self.streamer_editor = StreamerConfigPanel()
        self.streamer_editor.config_saved.connect(self._on_streamer_saved)
        self.stack.addWidget(self.streamer_editor)

        self.stack.addWidget(self._wrap_scroll(self._build_page_settings()))
        layout.addWidget(self.stack, 1)
        return host

    @staticmethod
    def _wrap_scroll(widget: QWidget) -> QScrollArea:
        widget.setObjectName("studioPage")
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.Shape.NoFrame)
        sc.setWidget(widget)
        return sc

    def _page_header(self, title: str, subtitle: str, right_widget: QWidget = None) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(12)
        col = QVBoxLayout()
        col.setSpacing(2)
        h = QLabel(title)
        h.setProperty("heading", True)
        s = QLabel(subtitle)
        s.setProperty("muted", True)
        col.addWidget(h)
        col.addWidget(s)
        row.addLayout(col, 1)
        if right_widget is not None:
            row.addWidget(right_widget)
        return row

    # ------------------------------------------------------------------
    # Page 0: Pipeline Overview Dashboard
    # ------------------------------------------------------------------

    def _build_page_overview(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 18, 24, 24)
        layout.setSpacing(16)

        btn_ref = QPushButton("刷新扫描")
        btn_ref.clicked.connect(self._refresh_all_views)
        layout.addLayout(self._page_header("流水线总览", "实时扫描当前录播目录的真实产物状态", btn_ref))

        # 4 KPI tiles
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(12)
        self.kpi_videos = MetricTile("录播视频", "0", "MP4 / FLV")
        self.kpi_srts = MetricTile("已生成字幕", "0", "SRT 覆盖")
        self.kpi_clips = MetricTile("切片成品", "0", "切片/视频")
        self.kpi_uploads = MetricTile("待投稿条目", "0", "upload_manifest")
        for tile in (self.kpi_videos, self.kpi_srts, self.kpi_clips, self.kpi_uploads):
            kpi_row.addWidget(tile, 1)
        layout.addLayout(kpi_row)

        # 7 Step Cards
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)
        for idx, (step_no, name, desc) in enumerate(STEP_META):
            card = QFrame()
            card.setProperty("stepCard", True)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(14, 12, 14, 12)
            cl.setSpacing(8)

            top = QHBoxLayout()
            t_lbl = QLabel(f"步骤 {step_no} · {name}")
            t_lbl.setProperty("title", True)
            pill = QLabel("未扫描")
            pill.setProperty("pill", "idle")
            top.addWidget(t_lbl)
            top.addStretch()
            top.addWidget(pill)
            cl.addLayout(top)

            d_lbl = QLabel(desc)
            d_lbl.setProperty("muted", True)
            d_lbl.setWordWrap(True)
            cl.addWidget(d_lbl)

            m_lbl = QLabel("产物: —")
            m_lbl.setStyleSheet("font-size:12px;font-weight:600;")
            cl.addWidget(m_lbl)

            btns = QHBoxLayout()
            btns.setSpacing(8)
            b_cfg = QPushButton("配置")
            b_cfg.clicked.connect(lambda checked=False, s=step_no: self._navigate(f"step_{s}"))
            b_run = QPushButton("运行")
            b_run.clicked.connect(lambda checked=False, s=step_no: self._run_step(s))
            btns.addWidget(b_cfg, 1)
            btns.addWidget(b_run)
            cl.addLayout(btns)

            self._overview_cards[step_no] = {"pill": pill, "metric": m_lbl}
            grid.addWidget(card, idx // 3, idx % 3)

        # 8th slot: Streamer Status Card
        s_card = SectionCard("当前主播方案", "一键流转与步骤 5 烧录开关跟随此配置")
        self.ov_streamer_info = QLabel("—")
        self.ov_streamer_info.setWordWrap(True)
        self.ov_streamer_info.setProperty("muted", True)
        s_card.body.addWidget(self.ov_streamer_info)
        s_btns = QHBoxLayout()
        b_edit = QPushButton("编辑主播配置")
        b_edit.clicked.connect(lambda: self._navigate("streamer_cfg"))
        b_meme = QPushButton("搜主播梗词")
        b_meme.clicked.connect(self._open_meme_dialog)
        s_btns.addWidget(b_edit)
        s_btns.addWidget(b_meme)
        s_card.body.addLayout(s_btns)
        grid.addWidget(s_card, 2, 1, 1, 2)

        for c in range(3):
            grid.setColumnStretch(c, 1)
        layout.addLayout(grid)

        # Material Inspector Table
        mat_card = SectionCard("目录素材一览", "当前录播目录下的视频、字幕与弹幕文件")
        self.ov_table = self._make_file_table()
        mat_card.body.addWidget(self.ov_table)
        layout.addWidget(mat_card)
        return page

    @staticmethod
    def _make_file_table() -> QTableWidget:
        tbl = QTableWidget(0, 3)
        tbl.setHorizontalHeaderLabels(["文件名", "类型", "大小"])
        tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        tbl.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        tbl.verticalHeader().setVisible(False)
        tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        tbl.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        tbl.setMinimumHeight(180)
        tbl.setMaximumHeight(260)
        return tbl

    # ------------------------------------------------------------------
    # Page 1: Material Preparation
    # ------------------------------------------------------------------

    def _build_page_step1(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 18, 24, 24)
        layout.setSpacing(14)

        layout.addLayout(self._page_header("步骤 1 · 素材准备", "对当前录播目录执行无损转封装、竖屏转横屏与弹幕压制"))

        cards_row = QHBoxLayout()
        cards_row.setSpacing(12)

        # Card 1A: FLV -> MP4
        c1 = SectionCard("FLV → MP4", "FFmpeg 流拷贝无损转封装，速度快无画质损失")
        self.s1_flv_overwrite = QCheckBox("覆盖已有同名 MP4")
        self.s1_flv_recursive = QCheckBox("递归扫描子目录")
        b1 = QPushButton("执行 FLV 转 MP4")
        b1.setProperty("role", "primary")
        b1.clicked.connect(lambda: self._start_worker("convert_flv", {
            "input_dir": self.top_dir.text(),
            "overwrite": self.s1_flv_overwrite.isChecked(),
            "recursive": self.s1_flv_recursive.isChecked(),
        }))
        c1.body.addWidget(self.s1_flv_overwrite)
        c1.body.addWidget(self.s1_flv_recursive)
        c1.body.addStretch(1)
        c1.body.addWidget(b1)
        cards_row.addWidget(c1, 1)

        # Card 1B: Portrait -> Landscape
        c2 = SectionCard("竖屏 → 横屏 1080p", "自动跳过横屏视频，毛玻璃背景填充至 1920×1080")
        self.s1_port_overwrite = QCheckBox("重新处理已转换视频")
        self.s1_port_del = QCheckBox("转换后删除竖屏原版")
        b2 = QPushButton("执行竖屏转横屏")
        b2.setProperty("role", "primary")
        b2.clicked.connect(lambda: self._start_worker("portrait_landscape", {
            "input_dir": self.top_dir.text(),
            "overwrite": self.s1_port_overwrite.isChecked(),
            "delete_source": self.s1_port_del.isChecked(),
            "width": 1920,
            "height": 1080,
            "blur": 20,
        }))
        c2.body.addWidget(self.s1_port_overwrite)
        c2.body.addWidget(self.s1_port_del)
        c2.body.addStretch(1)
        c2.body.addWidget(b2)
        cards_row.addWidget(c2, 1)

        # Card 1C: Danmu Burn
        c3 = SectionCard("弹幕压制", "匹配同名 MP4 + XML 生成 -弹幕版.mp4（NVENC 加速）")
        self.s1_dm_overwrite = QCheckBox("重新压制已有弹幕版")
        self.s1_dm_keep_ass = QCheckBox("保留中间 ASS 弹幕文件")
        b3 = QPushButton("执行弹幕压制")
        b3.setProperty("role", "primary")
        b3.clicked.connect(lambda: self._start_worker("burn_danmu", {
            "input_dir": self.top_dir.text(),
            "overwrite": self.s1_dm_overwrite.isChecked(),
            "keep_ass": self.s1_dm_keep_ass.isChecked(),
        }))
        c3.body.addWidget(self.s1_dm_overwrite)
        c3.body.addWidget(self.s1_dm_keep_ass)
        c3.body.addStretch(1)
        c3.body.addWidget(b3)
        cards_row.addWidget(c3, 1)

        layout.addLayout(cards_row)

        f_card = SectionCard("目录文件列表")
        btn_r = QPushButton("刷新")
        btn_r.clicked.connect(self._refresh_all_views)
        f_card.add_header_widget(btn_r)
        self.s1_table = self._make_file_table()
        f_card.body.addWidget(self.s1_table)
        layout.addWidget(f_card)
        layout.addStretch(1)
        return page

    # ------------------------------------------------------------------
    # Page 2: Subtitle Recognition (ASR)
    # ------------------------------------------------------------------

    def _build_page_step2(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 18, 24, 24)
        layout.setSpacing(14)

        btn_run = QPushButton("▶ 执行字幕识别")
        btn_run.setProperty("role", "primary")
        btn_run.clicked.connect(self._run_step2)
        layout.addLayout(self._page_header("步骤 2 · 字幕识别", "将录播视频批量转写为同名 SRT 字幕", btn_run))

        card = SectionCard("ASR 引擎与参数")
        g = QGridLayout()
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(10)

        self.s2_engine = QComboBox()
        self.s2_engine.addItem("FireRedASR2S (小红书 VAD+AED+标点 · 推荐)", "firered")
        self.s2_engine.addItem("FunASR (GPU 便携版)", "portable")
        self.s2_engine.addItem("Qwen3-ASR (本地大模型)", "qwen3")
        self.s2_engine.addItem("MOSS-Transcribe (转写+说话人分离)", "moss")
        self.s2_engine.addItem("Belle (中文优化)", "belle")
        self.s2_engine.addItem("Whisper (通用本地)", "whisper")
        self.s2_engine.currentIndexChanged.connect(self._on_s2_engine_changed)

        self.s2_lang = QComboBox()
        self.s2_lang.addItems(["zh", "en", "ja"])

        self.s2_funasr_model = QComboBox()
        self.s2_funasr_model.addItem("SenseVoiceSmall (多语言+情绪)", "sensevoice")
        self.s2_funasr_model.addItem("Paraformer-zh (中文专用)", "paraformer-zh")
        self.s2_funasr_model.addItem("Paraformer-en (英文专用)", "paraformer-en")

        self.s2_qwen3_model = QComboBox()
        self.s2_qwen3_model.addItem("Qwen3-ASR-1.7B (质量优先)", "Qwen3-ASR-1.7B")
        self.s2_qwen3_model.addItem("Qwen3-ASR-0.6B (更快)", "Qwen3-ASR-0.6B")

        self.s2_whisper_model = QComboBox()
        for label, fname in [
            ("large-v3-turbo (推荐)", "large-v3-turbo.pt"),
            ("medium (均衡)", "medium.pt"),
            ("base (轻量)", "base.pt"),
            ("tiny (极速)", "tiny.pt"),
        ]:
            self.s2_whisper_model.addItem(label, os.path.join(WHISPER_MODEL_DIR, fname))

        self.s2_speaker = QCheckBox("启用说话人分离 (FunASR)")
        self.s2_model_label = QLabel("子模型")

        g.addWidget(QLabel("识别引擎"), 0, 0)
        g.addWidget(self.s2_engine, 0, 1)
        g.addWidget(QLabel("语言"), 0, 2)
        g.addWidget(self.s2_lang, 0, 3)

        g.addWidget(self.s2_model_label, 1, 0)
        sub_box = QHBoxLayout()
        sub_box.setContentsMargins(0, 0, 0, 0)
        sub_box.addWidget(self.s2_funasr_model)
        sub_box.addWidget(self.s2_qwen3_model)
        sub_box.addWidget(self.s2_whisper_model)
        sub_box.addWidget(self.s2_speaker)
        sub_box.addStretch()
        g.addLayout(sub_box, 1, 1, 1, 3)
        g.setColumnStretch(1, 2)
        g.setColumnStretch(3, 1)
        card.body.addLayout(g)
        layout.addWidget(card)

        self._on_s2_engine_changed()
        layout.addStretch(1)
        return page

    def _on_s2_engine_changed(self):
        eng = self.s2_engine.currentData()
        self.s2_funasr_model.setVisible(eng == "portable")
        self.s2_speaker.setVisible(eng == "portable")
        self.s2_qwen3_model.setVisible(eng == "qwen3")
        self.s2_whisper_model.setVisible(eng == "whisper")
        self.s2_model_label.setVisible(eng in ("portable", "qwen3", "whisper"))

    def _run_step2(self):
        eng = self.s2_engine.currentData() or "firered"
        params = {"input_dir": self.top_dir.text(), "engine": eng, "language": self.s2_lang.currentText()}
        if eng == "portable":
            params["funasr_model"] = self.s2_funasr_model.currentData()
            params["speaker"] = self.s2_speaker.isChecked()
        elif eng == "qwen3":
            params["qwen3_model"] = self.s2_qwen3_model.currentData()
        elif eng == "whisper":
            params["model"] = self.s2_whisper_model.currentData()
        self._start_worker("subtitles", params)

    # ------------------------------------------------------------------
    # Page 3: Highlight Extraction (LLM)
    # ------------------------------------------------------------------

    def _build_page_step3(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 18, 24, 24)
        layout.setSpacing(14)

        btn_run = QPushButton("▶ 执行高光提取")
        btn_run.setProperty("role", "primary")
        btn_run.clicked.connect(self._run_step3)
        layout.addLayout(self._page_header("步骤 3 · 高光提取", "结合字幕与弹幕用大模型生成 Data_source.txt", btn_run))

        card = SectionCard("分析策略与提示词")
        g = QGridLayout()
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(10)

        self.s3_method = QComboBox()
        self.s3_method.addItem("纯 LLM 语义分析 (llm)", "llm")
        self.s3_method.addItem("字幕 + 弹幕联合分析 (combined)", "combined")
        self.s3_method.addItem("纯弹幕热度峰值 (danmaku)", "danmaku")
        self.s3_method.addItem("多源融合分析 (multi)", "multi")
        self.s3_method.currentIndexChanged.connect(self._on_s3_method_changed)

        self.s3_prompts = PathPicker("留空则使用默认提示词目录")
        self.s3_multi_label = QLabel("多源开关")
        self.s3_multi_box = QWidget()
        mr = QHBoxLayout(self.s3_multi_box)
        mr.setContentsMargins(0, 0, 0, 0)
        self.s3_m_danmu = QCheckBox("弹幕")
        self.s3_m_danmu.setChecked(True)
        self.s3_m_llm = QCheckBox("LLM")
        self.s3_m_llm.setChecked(True)
        self.s3_m_emo = QCheckBox("情绪")
        mr.addWidget(self.s3_m_danmu)
        mr.addWidget(self.s3_m_llm)
        mr.addWidget(self.s3_m_emo)
        mr.addStretch()

        g.addWidget(QLabel("分析模式"), 0, 0)
        g.addWidget(self.s3_method, 0, 1)
        g.addWidget(self.s3_multi_label, 0, 2)
        g.addWidget(self.s3_multi_box, 0, 3)

        g.addWidget(QLabel("提示词目录"), 1, 0)
        g.addWidget(self.s3_prompts, 1, 1, 1, 3)
        g.setColumnStretch(1, 1)
        g.setColumnStretch(3, 1)
        card.body.addLayout(g)
        self._on_s3_method_changed()

        meme_row = QHBoxLayout()
        self.s3_ds_status = QLabel("Data_source.txt: 未检测")
        self.s3_ds_status.setProperty("muted", True)
        btn_meme = QPushButton("✦ 搜索并补充主播梗词")
        btn_meme.clicked.connect(self._open_meme_dialog)
        meme_row.addWidget(self.s3_ds_status)
        meme_row.addStretch()
        meme_row.addWidget(btn_meme)
        card.body.addLayout(meme_row)

        layout.addWidget(card)

        # ASR Correction Pending Review Card
        corr_card = SectionCard(
            "ASR 纠错候补审核",
            "步骤 3 大模型顺带识别的疑似错词会暂存到此，审核后再写入主播词典或全局 asr_dict.txt",
        )
        btn_ref_corr = QPushButton("刷新候补")
        btn_ref_corr.clicked.connect(self._refresh_pending_corrections)
        corr_card.add_header_widget(btn_ref_corr)
        self.s3_corr_layout = QVBoxLayout()
        self.s3_corr_layout.setSpacing(6)
        corr_card.body.addLayout(self.s3_corr_layout)
        layout.addWidget(corr_card)

        layout.addStretch(1)
        return page

    def _refresh_pending_corrections(self):
        if not hasattr(self, "s3_corr_layout"):
            return
        while self.s3_corr_layout.count():
            it = self.s3_corr_layout.takeAt(0)
            if it.widget() is not None:
                it.widget().deleteLater()
        try:
            from utils.asr_dict_pending import load_pending
            items = load_pending()
        except Exception as exc:
            lbl = QLabel(f"加载候补池失败: {exc}")
            lbl.setProperty("muted", True)
            self.s3_corr_layout.addWidget(lbl)
            return

        if not items:
            lbl = QLabel("暂无待审核纠错候补（执行步骤 3 后如有发现会自动出现在此）。")
            lbl.setProperty("muted", True)
            self.s3_corr_layout.addWidget(lbl)
            return

        cur_streamer = self.top_streamer.currentText().strip()
        for entry in items[:30]:
            wrong = str(entry.get("wrong", ""))
            right = str(entry.get("right", ""))
            streamer = str(entry.get("streamer", "") or cur_streamer)
            ctx = str(entry.get("context", ""))
            cnt = int(entry.get("count", 1))

            row = QFrame()
            row.setProperty("stepCard", True)
            rl = QHBoxLayout(row)
            rl.setContentsMargins(10, 8, 10, 8)
            rl.setSpacing(8)

            info = QVBoxLayout()
            info.setSpacing(2)
            t = QLabel(f"{wrong}  →  {right}   (×{cnt})")
            t.setProperty("title", True)
            sub_txt = f"主播: {streamer or '未指定'}" + (f"  |  原句: {ctx}" if ctx else "")
            sub = QLabel(sub_txt)
            sub.setProperty("muted", True)
            sub.setWordWrap(True)
            info.addWidget(t)
            info.addWidget(sub)
            rl.addLayout(info, 1)

            b_st = QPushButton("入主播词典")
            b_st.setEnabled(bool(streamer))
            b_st.clicked.connect(lambda checked=False, w=wrong, r=right, s=streamer: self._handle_corr_action("streamer", w, r, s))
            b_gl = QPushButton("入全局词典")
            b_gl.clicked.connect(lambda checked=False, w=wrong, r=right, s=streamer: self._handle_corr_action("global", w, r, s))
            b_ig = QPushButton("忽略")
            b_ig.setProperty("role", "ghost")
            b_ig.clicked.connect(lambda checked=False, w=wrong, r=right, s=streamer: self._handle_corr_action("ignore", w, r, s))

            rl.addWidget(b_st)
            rl.addWidget(b_gl)
            rl.addWidget(b_ig)
            self.s3_corr_layout.addWidget(row)

    def _handle_corr_action(self, action: str, wrong: str, right: str, streamer: str):
        from utils.asr_dict_pending import accept_to_global, accept_to_streamer, ignore_candidate
        if action == "global":
            if accept_to_global(wrong, right):
                self.log(f"已写入全局词典 configs/asr_dict.txt: {wrong} -> {right}", "success")
        elif action == "streamer":
            if accept_to_streamer(wrong, right, streamer):
                self.log(f"已写入主播 [{streamer}] 专属词典: {wrong} -> {right}", "success")
        elif action == "ignore":
            ignore_candidate(wrong, right)
        self._refresh_pending_corrections()

    def _on_s3_method_changed(self):
        is_multi = (self.s3_method.currentData() == "multi")
        self.s3_multi_label.setVisible(is_multi)
        self.s3_multi_box.setVisible(is_multi)

    def _run_step3(self):
        method = self.s3_method.currentData() or "llm"
        params = {
            "input_dir": self.top_dir.text(),
            "streamer": self.top_streamer.currentText().strip(),
            "method": method,
            "prompts_dir": self.s3_prompts.text(),
            "api_key": self.set_api_key.text().strip(),
            "model": self.set_model.currentText().strip(),
        }
        if method == "multi":
            srcs = [k for k, cb in [("danmu", self.s3_m_danmu), ("llm", self.s3_m_llm), ("emotion", self.s3_m_emo)] if cb.isChecked()]
            if srcs:
                params["multi_sources"] = ",".join(srcs)
        self._start_worker("llm", params)

    # ------------------------------------------------------------------
    # Page 4: Video Clipping
    # ------------------------------------------------------------------

    def _build_page_step4(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 18, 24, 24)
        layout.setSpacing(14)

        btn_run = QPushButton("▶ 执行视频切片")
        btn_run.setProperty("role", "primary")
        btn_run.clicked.connect(lambda: self._start_worker("clips", {
            "input_dir": self.top_dir.text(),
            "output_dir": self.s4_out.text(),
        }))
        layout.addLayout(self._page_header("步骤 4 · 视频切片", "依据 Data_source.txt 批量无损/重编码切出高光片段", btn_run))

        card = SectionCard("输出设置")
        self.s4_out = PathPicker("留空默认输出至 {录播目录}/切片")
        row = QHBoxLayout()
        row.addWidget(QLabel("输出目录"))
        row.addWidget(self.s4_out, 1)
        card.body.addLayout(row)

        self.s4_status = QLabel("切片进度: —")
        self.s4_status.setProperty("muted", True)
        card.body.addWidget(self.s4_status)
        layout.addWidget(card)
        layout.addStretch(1)
        return page

    # ------------------------------------------------------------------
    # Page 5: Subtitle Burn-In (with Live Style Preview)
    # ------------------------------------------------------------------

    def _build_page_step5(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 18, 24, 24)
        layout.setSpacing(14)

        btn_run = QPushButton("▶ 执行字幕烧录")
        btn_run.setProperty("role", "primary")
        btn_run.clicked.connect(self._run_step5)
        layout.addLayout(self._page_header("步骤 5 · 字幕烧录", "为切片视频重新识别字幕并烧录硬字幕（输出 _subbed.mp4）", btn_run))

        self.s5_streamer_banner = QLabel("一键流转开关跟随当前主播配置 step5_burn.enabled")
        self.s5_streamer_banner.setProperty("pill", "idle")
        layout.addWidget(self.s5_streamer_banner)

        cols = QHBoxLayout()
        cols.setSpacing(12)

        # Left card: ASR & Encode
        c_asr = SectionCard("识别引擎与编码")
        ga = QGridLayout()
        ga.setHorizontalSpacing(10)
        ga.setVerticalSpacing(10)
        self.s5_engine = QComboBox()
        self.s5_engine.addItem("FireRedASR2S (小红书 · 推荐)", "firered")
        self.s5_engine.addItem("FunASR (GPU 便携)", "portable")
        self.s5_engine.addItem("Qwen3-ASR (本地)", "qwen3")
        self.s5_engine.addItem("MOSS-Transcribe", "moss")
        self.s5_engine.addItem("Belle (中文优化)", "belle")
        self.s5_engine.addItem("Whisper (通用)", "whisper")

        self.s5_lang = QComboBox()
        self.s5_lang.addItems(["zh", "en", "ja", "auto"])
        self.s5_speed = QComboBox()
        self.s5_speed.addItems(["auto", "fast", "balanced", "quality"])
        self.s5_skip_asr = QCheckBox("跳过 ASR（复用切片目录已有 SRT）")

        ga.addWidget(QLabel("ASR 引擎"), 0, 0)
        ga.addWidget(self.s5_engine, 0, 1)
        ga.addWidget(QLabel("语言"), 1, 0)
        ga.addWidget(self.s5_lang, 1, 1)
        ga.addWidget(QLabel("编码速度"), 2, 0)
        ga.addWidget(self.s5_speed, 2, 1)
        ga.addWidget(self.s5_skip_asr, 3, 0, 1, 2)
        ga.setColumnStretch(1, 1)
        c_asr.body.addLayout(ga)
        c_asr.body.addStretch(1)
        cols.addWidget(c_asr, 1)

        # Right card: Typography & Style
        c_sty = SectionCard("字体与样式")
        gs = QGridLayout()
        gs.setHorizontalSpacing(10)
        gs.setVerticalSpacing(8)

        self.s5_preset = QComboBox()
        self.s5_preset.addItems(list(COLOR_PRESETS.keys()))
        self.s5_preset.currentTextChanged.connect(self._on_s5_preset_changed)

        self.s5_font = QComboBox()
        self.s5_font.setEditable(True)
        self._populate_fonts(self.s5_font)
        self.s5_font.currentTextChanged.connect(self._update_subtitle_preview)

        self.s5_size = QSpinBox()
        self.s5_size.setRange(20, 180)
        self.s5_size.setValue(80)
        self.s5_size.valueChanged.connect(self._update_subtitle_preview)

        self.s5_color = QLineEdit("&H00FFFFFF")
        self.s5_color.textChanged.connect(self._update_subtitle_preview)
        self.s5_outline_color = QLineEdit("&H00000000")
        self.s5_outline_w = QSpinBox()
        self.s5_outline_w.setRange(0, 24)
        self.s5_outline_w.setValue(6)
        self.s5_margin = QSpinBox()
        self.s5_margin.setRange(0, 360)
        self.s5_margin.setValue(90)
        self.s5_orient = QComboBox()
        self.s5_orient.addItems(["auto", "landscape", "portrait"])
        self.s5_shadow = QCheckBox("启用字幕阴影")
        self.s5_shadow.setChecked(True)

        gs.addWidget(QLabel("配色预设"), 0, 0)
        gs.addWidget(self.s5_preset, 0, 1, 1, 3)
        gs.addWidget(QLabel("字体"), 1, 0)
        gs.addWidget(self.s5_font, 1, 1)
        gs.addWidget(QLabel("字号"), 1, 2)
        gs.addWidget(self.s5_size, 1, 3)
        gs.addWidget(QLabel("主色"), 2, 0)
        gs.addWidget(self.s5_color, 2, 1)
        gs.addWidget(QLabel("描边色"), 2, 2)
        gs.addWidget(self.s5_outline_color, 2, 3)
        gs.addWidget(QLabel("描边宽"), 3, 0)
        gs.addWidget(self.s5_outline_w, 3, 1)
        gs.addWidget(QLabel("底边距"), 3, 2)
        gs.addWidget(self.s5_margin, 3, 3)
        gs.addWidget(QLabel("画面方向"), 4, 0)
        gs.addWidget(self.s5_orient, 4, 1)
        gs.addWidget(self.s5_shadow, 4, 2, 1, 2)
        gs.setColumnStretch(1, 1)
        gs.setColumnStretch(3, 1)
        c_sty.body.addLayout(gs)
        cols.addWidget(c_sty, 1)

        layout.addLayout(cols)

        # Live Preview Card
        pv_card = SectionCard("实时字幕样式预览")
        self.s5_preview = SubtitlePreviewBox()
        pv_card.body.addWidget(self.s5_preview)
        layout.addWidget(pv_card)
        layout.addStretch(1)
        return page

    def _on_s5_preset_changed(self, name: str):
        pair = COLOR_PRESETS.get(name)
        if pair:
            self.s5_color.setText(pair[0])
            self.s5_outline_color.setText(pair[1])

    def _update_subtitle_preview(self):
        if hasattr(self, "s5_preview"):
            self.s5_preview.update_style(
                self.s5_font.currentText(),
                self.s5_size.value(),
                self.s5_color.text(),
            )

    def _run_step5(self):
        slices_dir = self._resolve_slices_dir(self.top_dir.text())
        eng = self.s5_engine.currentData() or "firered"
        model_map = {
            "firered": "FireRedASR2-AED",
            "portable": "sensevoice",
            "qwen3": "Qwen3-ASR-1.7B",
            "moss": "MOSS-Transcribe-Diarize-0.9B",
            "belle": "belle-whisper-large-v3-turbo-zh",
            "whisper": os.path.join(WHISPER_MODEL_DIR, "large-v3-turbo.pt"),
        }
        self._start_worker("subtitles_burn", {
            "input_dir": slices_dir,
            "srt_dir": slices_dir,
            "asr_engine": eng,
            "asr_model": model_map.get(eng, "FireRedASR2-AED"),
            "asr_language": self.s5_lang.currentText(),
            "skip_asr": self.s5_skip_asr.isChecked(),
            "speed": self.s5_speed.currentText(),
            "font_family": self.s5_font.currentText(),
            "font_size": self.s5_size.value(),
            "primary_color": self.s5_color.text().strip(),
            "outline_color": self.s5_outline_color.text().strip(),
            "outline_width": self.s5_outline_w.value(),
            "shadow": self.s5_shadow.isChecked(),
            "margin_v": self.s5_margin.value(),
            "orientation": self.s5_orient.currentText(),
        })

    # ------------------------------------------------------------------
    # Page 6: Cover Generation + Thumbnail Gallery
    # ------------------------------------------------------------------

    def _build_page_step6(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 18, 24, 24)
        layout.setSpacing(14)

        btn_run = QPushButton("▶ 执行封面生成")
        btn_run.setProperty("role", "primary")
        btn_run.clicked.connect(lambda: self._start_worker("covers", {
            "input_dir": self.top_dir.text(),
            "style": self.s6_style.currentData(),
            "font": self.s6_font.currentData() or self.s6_font.currentText(),
        }))
        layout.addLayout(self._page_header("步骤 6 · 封面生成", "为切片批量抽取关键帧并渲染标题封面", btn_run))

        card = SectionCard("样式与字体")
        g = QGridLayout()
        g.setHorizontalSpacing(14)
        self.s6_style = QComboBox()
        for label, val in [
            ("随机风格 1–4 (推荐)", "random_1_4"),
            ("风格 1 (居中大字)", "style1"),
            ("风格 2 (左上强调)", "style2"),
            ("风格 3 (底栏渐变)", "style3"),
            ("风格 4 (双色撞色)", "style4"),
            ("风格 5 (极简卡片)", "style5"),
        ]:
            self.s6_style.addItem(label, val)

        self.s6_font = QComboBox()
        self._populate_fonts(self.s6_font, with_full_path=True)

        g.addWidget(QLabel("封面样式"), 0, 0)
        g.addWidget(self.s6_style, 0, 1)
        g.addWidget(QLabel("封面字体"), 0, 2)
        g.addWidget(self.s6_font, 0, 3)
        g.setColumnStretch(1, 1)
        g.setColumnStretch(3, 1)
        card.body.addLayout(g)
        layout.addWidget(card)

        gal_card = SectionCard("已生成封面预览", "显示当前目录 切片/封面 下的最新封面图")
        self.s6_gallery_grid = QGridLayout()
        self.s6_gallery_grid.setSpacing(10)
        gal_card.body.addLayout(self.s6_gallery_grid)
        layout.addWidget(gal_card)
        layout.addStretch(1)
        return page

    # ------------------------------------------------------------------
    # Page 7: Built-in Upload Manifest & Batch Upload
    # ------------------------------------------------------------------

    def _build_page_step7(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 18, 24, 24)
        layout.setSpacing(14)

        btn_batch = QPushButton("🚀 批量投稿已选条目")
        btn_batch.setProperty("role", "secondary")
        btn_batch.clicked.connect(self._run_batch_upload)
        layout.addLayout(self._page_header("步骤 7 · 投稿管理", "管理 upload_manifest.json，已完成条目默认不勾选，失败条目保留错误信息可重试", btn_batch))

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        b_sel = QPushButton("全选未投")
        b_sel.clicked.connect(self._select_pending_uploads)
        b_inv = QPushButton("反选")
        b_inv.clicked.connect(self._invert_uploads)
        b_ref = QPushButton("刷新清单")
        b_ref.clicked.connect(self._refresh_manifest_view)
        self.s7_count_label = QLabel("0 / 0 已选")
        self.s7_count_label.setProperty("muted", True)
        toolbar.addWidget(b_sel)
        toolbar.addWidget(b_inv)
        toolbar.addWidget(b_ref)
        toolbar.addStretch()
        toolbar.addWidget(self.s7_count_label)
        layout.addLayout(toolbar)

        self.s7_list_card = SectionCard("投稿清单")
        self.s7_items_layout = QVBoxLayout()
        self.s7_items_layout.setSpacing(8)
        self.s7_list_card.body.addLayout(self.s7_items_layout)
        layout.addWidget(self.s7_list_card)
        layout.addStretch(1)
        return page

    def _refresh_manifest_view(self):
        while self.s7_items_layout.count():
            item = self.s7_items_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        self._manifest_rows = []
        self._manifest_items = []

        input_dir = self.top_dir.text()
        manifest_path = os.path.join(input_dir, "upload_manifest.json") if input_dir else ""
        if not manifest_path or not os.path.exists(manifest_path):
            lbl = QLabel("当前目录尚无 upload_manifest.json，请先运行「一键全流程」生成投稿清单。")
            lbl.setProperty("muted", True)
            self.s7_items_layout.addWidget(lbl)
            self.s7_count_label.setText("0 / 0 已选")
            return

        try:
            with open(manifest_path, "r", encoding="utf-8") as f:
                items = json.load(f)
        except Exception as exc:
            lbl = QLabel(f"读取投稿清单失败: {exc}")
            lbl.setProperty("pill", "error")
            self.s7_items_layout.addWidget(lbl)
            return

        if not isinstance(items, list) or not items:
            lbl = QLabel("投稿清单为空。")
            lbl.setProperty("muted", True)
            self.s7_items_layout.addWidget(lbl)
            return

        self._manifest_items = items
        for item in items:
            row_frame = QFrame()
            row_frame.setProperty("stepCard", True)
            rl = QHBoxLayout(row_frame)
            rl.setContentsMargins(10, 8, 10, 8)
            rl.setSpacing(10)

            status = item.get("upload_status", "pending")
            cb = QCheckBox()
            cb.setChecked(status != "success")
            cb.stateChanged.connect(self._update_manifest_count)
            self._manifest_rows.append(cb)
            rl.addWidget(cb)

            thumb = QLabel("无封面")
            thumb.setFixedSize(96, 54)
            thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cover = item.get("cover_path", "")
            if cover and os.path.exists(cover):
                pix = QPixmap(cover).scaled(96, 54, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                thumb.setPixmap(pix)
            rl.addWidget(thumb)

            info = QVBoxLayout()
            info.setSpacing(3)
            t_lbl = QLabel(str(item.get("title", "无标题")))
            t_lbl.setProperty("title", True)
            meta = QLabel(f"{os.path.basename(item.get('video_path', ''))}  |  分区 {item.get('tid', '?')}  |  尝试 {item.get('upload_attempts', 0)} 次")
            meta.setProperty("muted", True)
            info.addWidget(t_lbl)
            info.addWidget(meta)
            if item.get("bvid"):
                bv = QLabel(f"BV: {item['bvid']}")
                bv.setProperty("muted", True)
                info.addWidget(bv)
            if status in ("failed", "skipped") and item.get("last_error"):
                err = QLabel(f"错误: {str(item['last_error'])[:100]}")
                err.setProperty("pill", "error")
                info.addWidget(err)
            rl.addLayout(info, 1)

            pill_state = {"success": "done", "failed": "error", "uploading": "active", "pending": "pending"}.get(status, "idle")
            pill_text = {"success": "已投稿", "failed": "失败", "uploading": "投稿中", "pending": "待投稿", "skipped": "已跳过"}.get(status, status)
            pill = QLabel(pill_text)
            pill.setProperty("pill", pill_state)
            rl.addWidget(pill)

            self.s7_items_layout.addWidget(row_frame)
        self._update_manifest_count()

    def _update_manifest_count(self):
        sel = sum(1 for cb in self._manifest_rows if cb.isChecked())
        self.s7_count_label.setText(f"{sel} / {len(self._manifest_rows)} 已选")

    def _select_pending_uploads(self):
        for cb, item in zip(self._manifest_rows, self._manifest_items):
            cb.setChecked(item.get("upload_status", "pending") != "success")

    def _invert_uploads(self):
        for cb in self._manifest_rows:
            cb.setChecked(not cb.isChecked())

    def _run_batch_upload(self):
        selected = [it for cb, it in zip(self._manifest_rows, self._manifest_items) if cb.isChecked()]
        if not selected:
            QMessageBox.information(self, "提示", "请先勾选至少一个待投稿视频")
            return
        reply = QMessageBox.question(
            self,
            "确认批量投稿",
            f"即将按限流分组投稿 {len(selected)} 个视频，确认开始？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self._start_worker("batch_upload", {
            "items": selected,
            "manifest_path": os.path.join(self.top_dir.text(), "upload_manifest.json"),
        })

    # ------------------------------------------------------------------
    # Page 9: Settings & Bilibili Account
    # ------------------------------------------------------------------

    def _build_page_settings(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 18, 24, 24)
        layout.setSpacing(14)

        btn_save = QPushButton("保存设置")
        btn_save.setProperty("role", "primary")
        btn_save.clicked.connect(lambda: (self._save_gui_config(), self.log("设置已保存", "success")))
        layout.addLayout(self._page_header("设置与账号", "管理 LLM 服务商凭证与 B 站投稿登录态", btn_save))

        c_llm = SectionCard("LLM 高光分析服务")
        gl = QGridLayout()
        gl.setHorizontalSpacing(14)
        gl.setVerticalSpacing(10)

        self.set_provider = QComboBox()
        for label, key in [
            ("硅基流动 (SiliconFlow)", "siliconflow"),
            ("DeepSeek 官方", "deepseek"),
            ("OpenCode Go (Zen)", "opencode-go"),
            ("智谱 (Zhipu)", "zhipu"),
            ("智谱 Coding", "zhipu-coding"),
        ]:
            self.set_provider.addItem(label, key)
        self.set_provider.currentIndexChanged.connect(self._on_provider_changed)

        self.set_api_key = QLineEdit()
        self.set_api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.set_api_key.setPlaceholderText("sk-...")

        self.set_model = QComboBox()
        self.set_model.setEditable(True)
        self.set_model.addItems([
            "deepseek-ai/DeepSeek-V4-Flash",
            "deepseek-ai/DeepSeek-V3",
            "deepseek-chat",
        ])

        gl.addWidget(QLabel("服务商"), 0, 0)
        gl.addWidget(self.set_provider, 0, 1)
        gl.addWidget(QLabel("API Key"), 1, 0)
        gl.addWidget(self.set_api_key, 1, 1)
        gl.addWidget(QLabel("默认模型"), 2, 0)
        gl.addWidget(self.set_model, 2, 1)
        gl.setColumnStretch(1, 1)
        c_llm.body.addLayout(gl)
        layout.addWidget(c_llm)

        c_bili = SectionCard("B 站账号与登录态")
        self.set_bili_status = QLabel("检测中...")
        self.set_bili_status.setProperty("muted", True)
        c_bili.body.addWidget(self.set_bili_status)

        brow = QHBoxLayout()
        brow.setSpacing(8)
        b_ref = QPushButton("刷新登录态")
        b_ref.clicked.connect(self._refresh_bili_status)
        b_cookie = QPushButton("手动导入 Cookie")
        b_cookie.clicked.connect(self._import_bili_cookie)
        brow.addWidget(b_ref)
        brow.addWidget(b_cookie)
        brow.addStretch()
        c_bili.body.addLayout(brow)
        layout.addWidget(c_bili)
        layout.addStretch(1)
        return page

    def _sync_model_options_for_provider(self, prov: str, preferred: str = ""):
        from utils.llm_config import LLM_PROVIDER_MODELS, LLM_PROVIDER_MODEL_OPTIONS
        opts = list(LLM_PROVIDER_MODEL_OPTIONS.get(prov) or ["deepseek-ai/DeepSeek-V4-Flash"])
        default_m = LLM_PROVIDER_MODELS.get(prov, opts[0])
        self.set_model.blockSignals(True)
        self.set_model.clear()
        self.set_model.addItems(opts)
        # 若旧保存的模型名明显属于其他供应商（如 deepseek 官方下残存 deepseek-ai/ 前缀），自动纠偏到当前供应商默认模型
        chosen = (preferred or "").strip()
        if not chosen or (prov == "deepseek" and "/" in chosen) or (prov == "siliconflow" and chosen in ("deepseek-flash", "deepseek-v4-pro", "deepseek-v4-flash")):
            chosen = default_m
        self.set_model.setCurrentText(chosen)
        self.set_model.blockSignals(False)

    def _on_provider_changed(self):
        new_prov = self.set_provider.currentData() or "siliconflow"
        self._llm_keys[self._last_provider] = self.set_api_key.text().strip()
        self._last_provider = new_prov
        self.set_api_key.setText(self._llm_keys.get(new_prov, ""))
        self._sync_model_options_for_provider(new_prov)

    def _refresh_bili_status(self):
        try:
            from utils.bilibili_login import check_and_refresh_credential
            info = check_and_refresh_credential(CONFIG_FILE)
            if info.get("logged_in"):
                uname = info.get("uname") or info.get("uid") or "已登录"
                self.set_bili_status.setText(f"已登录: {uname}")
                self._set_pill(self.rail_bili_pill, "done", f"B站: {uname}")
            else:
                self.set_bili_status.setText("未登录或 Cookie 已失效")
                self._set_pill(self.rail_bili_pill, "pending", "B站: 未登录")
        except Exception as exc:
            self.set_bili_status.setText(f"检测异常: {exc}")
            self._set_pill(self.rail_bili_pill, "idle", "B站: 未知")

    def _import_bili_cookie(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("导入 B 站 Cookie")
        dlg.setMinimumWidth(460)
        dl = QVBoxLayout(dlg)
        dl.addWidget(QLabel("粘贴 SESSDATA / bili_jct / DedeUserID（格式：k=v; k=v）"))
        ed = QTextEdit()
        ed.setFixedHeight(90)
        dl.addWidget(ed)
        btn = QPushButton("保存并验证")
        btn.setProperty("role", "primary")
        dl.addWidget(btn)

        def _save():
            raw = ed.toPlainText().strip()
            kv = {}
            for part in raw.split(";"):
                if "=" in part:
                    k, v = part.split("=", 1)
                    kv[k.strip()] = v.strip()
            if not kv.get("SESSDATA") or not kv.get("bili_jct"):
                QMessageBox.warning(dlg, "格式不足", "至少需要包含 SESSDATA 和 bili_jct")
                return
            try:
                from utils.bilibili_login import save_credential_to_config
                save_credential_to_config(
                    sessdata=kv.get("SESSDATA", ""),
                    bili_jct=kv.get("bili_jct", ""),
                    buvid3=kv.get("buvid3", ""),
                    dedeuserid=kv.get("DedeUserID", ""),
                    config_path=CONFIG_FILE,
                )
                dlg.accept()
                self._refresh_bili_status()
                self.log("B 站 Cookie 已保存", "success")
            except Exception as exc:
                QMessageBox.critical(dlg, "保存失败", str(exc))

        btn.clicked.connect(_save)
        dlg.exec()

    # ------------------------------------------------------------------
    # Bottom Collapsible Status & Log Dock
    # ------------------------------------------------------------------

    def _build_bottom_dock(self) -> QFrame:
        dock = QFrame()
        dock.setObjectName("studioBottomDock")
        self._bottom_dock = dock

        outer = QVBoxLayout(dock)
        outer.setContentsMargins(16, 6, 16, 6)
        outer.setSpacing(6)

        bar = QHBoxLayout()
        bar.setSpacing(10)
        self.dock_stage = QLabel("● 就绪")
        self.dock_stage.setStyleSheet("font-size:12px;font-weight:700;")
        self.dock_file = QLabel("—")
        self.dock_file.setProperty("muted", True)
        self.dock_file.setMaximumWidth(320)
        self.dock_progress = QProgressBar()
        self.dock_progress.setRange(0, 100)
        self.dock_progress.setValue(0)
        self.dock_progress.setFixedWidth(180)

        self.btn_stop = QPushButton("中断")
        self.btn_stop.setProperty("role", "danger")
        self.btn_stop.setVisible(False)
        self.btn_stop.clicked.connect(self._stop_worker)

        self.btn_log_toggle = QToolButton()
        self.btn_log_toggle.setText("▲ 日志")
        self.btn_log_toggle.setCheckable(True)
        self.btn_log_toggle.toggled.connect(self._set_log_expanded)

        bar.addWidget(self.dock_stage)
        bar.addWidget(self.dock_file)
        bar.addWidget(self.dock_progress)
        bar.addStretch(1)
        bar.addWidget(self.btn_stop)
        bar.addWidget(self.btn_log_toggle)
        outer.addLayout(bar)

        self.log_panel = QWidget()
        lp = QVBoxLayout(self.log_panel)
        lp.setContentsMargins(0, 4, 0, 2)
        lp.setSpacing(6)

        trow = QHBoxLayout()
        b_all = QPushButton("全部")
        b_all.setProperty("role", "ghost")
        b_all.clicked.connect(lambda: self._set_log_filter("all"))
        b_err = QPushButton("警告 / 错误")
        b_err.setProperty("role", "ghost")
        b_err.clicked.connect(lambda: self._set_log_filter("warn_err"))
        b_cp = QPushButton("复制")
        b_cp.setProperty("role", "ghost")
        b_cp.clicked.connect(lambda: QApplication.clipboard().setText(self.log_text.toPlainText()))
        b_cl = QPushButton("清空")
        b_cl.setProperty("role", "ghost")
        b_cl.clicked.connect(self._clear_log)
        trow.addWidget(b_all)
        trow.addWidget(b_err)
        trow.addStretch()
        trow.addWidget(b_cp)
        trow.addWidget(b_cl)
        lp.addLayout(trow)

        self.log_text = QPlainTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setMaximumBlockCount(2000)
        self.log_text.setMinimumHeight(140)
        self._log_hl = StudioLogHighlighter(self.log_text.document())
        lp.addWidget(self.log_text, 1)

        outer.addWidget(self.log_panel, 1)
        return dock

    def _set_log_expanded(self, expanded: bool):
        self.log_panel.setVisible(expanded)
        self.btn_log_toggle.setText("▼ 收起日志" if expanded else "▲ 日志")
        self._bottom_dock.setMinimumHeight(210 if expanded else 42)
        self._bottom_dock.setMaximumHeight(420 if expanded else 42)

    def _set_log_filter(self, mode: str):
        self._log_filter = mode
        self.log_text.clear()
        for ts, level, msg in self._log_entries:
            if mode == "warn_err" and level not in ("warning", "error"):
                continue
            self.log_text.appendPlainText(f"[{ts}] [{level.upper()}] {msg}")

    def _clear_log(self):
        self._log_entries.clear()
        self.log_text.clear()

    def log(self, msg: str, level: str = "info"):
        ts = datetime.now().strftime("%H:%M:%S")
        self._log_entries.append((ts, level, msg))
        if len(self._log_entries) > 2000:
            self._log_entries = self._log_entries[-2000:]
        if level == "error" and not self.btn_log_toggle.isChecked():
            self.btn_log_toggle.setChecked(True)
        if self._log_filter == "warn_err" and level not in ("warning", "error"):
            return
        self.log_text.appendPlainText(f"[{ts}] [{level.upper()}] {msg}")

    # ------------------------------------------------------------------
    # Task Execution (Pure Backend WorkerThread)
    # ------------------------------------------------------------------

    def _start_worker(self, task_type: str, params: dict):
        if self.worker and self.worker.isRunning():
            QMessageBox.warning(self, "任务进行中", "当前已有任务在运行，请等待完成或先点击「中断」。")
            return
        if task_type != "batch_upload":
            d = params.get("input_dir", "").strip()
            if not d or not os.path.isdir(d):
                QMessageBox.warning(self, "目录无效", "请先在顶部选择有效的录播目录。")
                return
        self._save_gui_config()
        self.dock_stage.setText(f"● 运行中: {task_type}")
        self.dock_progress.setValue(0)
        self.btn_stop.setVisible(True)
        if not self.btn_log_toggle.isChecked():
            self.btn_log_toggle.setChecked(True)

        self.worker = WorkerThread(task_type, params)
        self.worker.log_signal.connect(self.log)
        self.worker.progress_signal.connect(self._on_worker_progress)
        self.worker.finished_signal.connect(self._on_worker_finished)
        self.worker.start()

    def _stop_worker(self):
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            self.log("正在中断当前任务...", "warning")

    def _on_worker_progress(self, data: dict):
        if "percent" in data:
            self.dock_progress.setValue(max(0, min(100, int(data["percent"]))))
        if data.get("stage"):
            self.dock_stage.setText(f"● {data['stage']}")
        if data.get("current_file"):
            self.dock_file.setText(str(data["current_file"]))

    def _on_worker_finished(self, ok: bool, msg: str):
        self.btn_stop.setVisible(False)
        self.dock_stage.setText("● 已完成" if ok else "● 失败/中断")
        if ok:
            self.dock_progress.setValue(100)
        self.log(msg or ("任务完成" if ok else "任务失败"), "success" if ok else "error")
        self._refresh_all_views()

    def _run_full_pipeline(self):
        self._start_worker("auto_pipeline", {
            "input_dir": self.top_dir.text(),
            "streamer": self.top_streamer.currentText().strip(),
        })

    def _run_step(self, step_no: int):
        self._navigate(f"step_{step_no}")
        actions = {
            1: lambda: self._start_worker("convert_flv", {"input_dir": self.top_dir.text()}),
            2: self._run_step2,
            3: self._run_step3,
            4: lambda: self._start_worker("clips", {"input_dir": self.top_dir.text(), "output_dir": self.s4_out.text()}),
            5: self._run_step5,
            6: lambda: self._start_worker("covers", {
                "input_dir": self.top_dir.text(),
                "style": self.s6_style.currentData(),
                "font": self.s6_font.currentData() or self.s6_font.currentText(),
            }),
            7: self._run_batch_upload,
        }
        fn = actions.get(step_no)
        if fn:
            fn()

    def _open_meme_dialog(self):
        streamer = self.top_streamer.currentText().strip()
        if not streamer:
            QMessageBox.information(self, "提示", "请先在顶部选择主播")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"主播梗词搜索 - {streamer}")
        dlg.setMinimumSize(500, 360)
        dl = QVBoxLayout(dlg)
        log_box = QPlainTextEdit()
        log_box.setReadOnly(True)
        dl.addWidget(log_box, 1)
        btn = QPushButton("开始搜索并合并到主播配置")
        btn.setProperty("role", "primary")
        dl.addWidget(btn)

        def _go():
            btn.setEnabled(False)
            self._meme_worker = MemeSearchThread(
                streamer=streamer,
                months=3,
                max_results=50,
                api_key=self.set_api_key.text().strip(),
                model=self.set_model.currentText().strip(),
            )
            self._meme_worker.log_signal.connect(lambda m, _: log_box.appendPlainText(m))
            self._meme_worker.finished_signal.connect(lambda ok, msg, kws: (
                log_box.appendPlainText(msg),
                btn.setEnabled(True),
                self.streamer_editor.load_streamer(streamer),
            ))
            self._meme_worker.start()

        btn.clicked.connect(_go)
        dlg.exec()

    # ------------------------------------------------------------------
    # Navigation, Artifact Scanning & Theme
    # ------------------------------------------------------------------

    def _navigate(self, key: str):
        if key not in self._page_keys:
            return
        self._current_nav = key
        self.stack.setCurrentIndex(self._page_keys.index(key))
        for k, btn in self._nav_buttons.items():
            btn.setProperty("active", k == key)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        if key == "streamer_cfg" and self.top_streamer.currentText().strip():
            self.streamer_editor.load_streamer(self.top_streamer.currentText().strip())
        elif key == "step_3":
            self._refresh_pending_corrections()
        elif key == "step_7":
            self._refresh_manifest_view()
        elif key == "step_6":
            self._refresh_cover_gallery()

    def _reload_streamers(self):
        cur = self.top_streamer.currentText().strip()
        names = []
        if os.path.isdir(STREAMER_CONFIG_DIR):
            names = [f[:-5] for f in sorted(os.listdir(STREAMER_CONFIG_DIR)) if f.endswith(".json")]
        self.top_streamer.blockSignals(True)
        self.top_streamer.clear()
        self.top_streamer.addItems(names)
        if cur:
            self.top_streamer.setCurrentText(cur)
        self.top_streamer.blockSignals(False)

    def _on_streamer_changed(self, name: str):
        if name and hasattr(self, "streamer_editor"):
            self.streamer_editor.load_streamer(name)
        self._refresh_all_views()

    def _on_streamer_saved(self, name: str):
        self._reload_streamers()
        self._refresh_all_views()
        self.log(f"主播配置已保存: {name}", "success")

    def _populate_fonts(self, combo: QComboBox, with_full_path: bool = False):
        combo.clear()
        font_dir = os.path.join(PROJECT_ROOT, "assets", "font")
        if os.path.isdir(font_dir):
            for fn in sorted(os.listdir(font_dir)):
                if fn.lower().endswith((".ttf", ".otf")):
                    val = os.path.join(font_dir, fn) if with_full_path else fn
                    combo.addItem(fn, val)
        if combo.count() == 0:
            combo.addItem("抖音美好体.otf", "抖音美好体.otf")

    @staticmethod
    def _set_pill(lbl: QLabel, state: str, text: str):
        lbl.setText(text)
        lbl.setProperty("pill", state)
        lbl.style().unpolish(lbl)
        lbl.style().polish(lbl)

    def _resolve_slices_dir(self, root_dir: str) -> str:
        if not root_dir:
            return ""
        for cand in (os.path.join(root_dir, "切片", "视频"), os.path.join(root_dir, "切片"), root_dir):
            if os.path.isdir(cand):
                return cand
        return root_dir

    def _get_streamer_cfg(self) -> dict:
        name = self.top_streamer.currentText().strip()
        path = os.path.join(STREAMER_CONFIG_DIR, f"{name}.json") if name else ""
        if path and os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8-sig") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def _scan_step_stats(self, root_dir: str) -> dict:
        stats = {i: (0, 0) for i in range(1, 8)}
        if not root_dir or not os.path.isdir(root_dir):
            return stats
        entries = [f for f in os.listdir(root_dir) if os.path.isfile(os.path.join(root_dir, f))]

        # Step 1: FLV -> MP4
        flvs = [f for f in entries if f.lower().endswith(".flv")]
        flv_done = sum(1 for f in flvs if os.path.exists(os.path.join(root_dir, os.path.splitext(f)[0] + ".mp4")))
        stats[1] = (flv_done, len(flvs))

        # Step 2: Video -> SRT
        videos = [f for f in entries if f.lower().endswith((".mp4", ".mkv", ".avi", ".mov"))]
        srt_done = sum(
            1 for f in videos
            if os.path.exists(os.path.join(root_dir, os.path.splitext(f)[0] + ".srt"))
            or os.path.exists(os.path.join(root_dir, os.path.splitext(f)[0].replace("-弹幕版", "") + ".srt"))
        )
        stats[2] = (srt_done, len(videos))

        # Step 3: Data_source.txt
        ds_path = os.path.join(root_dir, "Data_source.txt")
        has_srt = any(f.lower().endswith(".srt") for f in entries)
        stats[3] = (1 if os.path.exists(ds_path) else 0, 1 if (has_srt or os.path.exists(ds_path)) else 0)

        # Step 4: Clips
        slices_dir = self._resolve_slices_dir(root_dir)
        cut_mp4s = []
        subbed_mp4s = []
        if os.path.isdir(slices_dir):
            for f in os.listdir(slices_dir):
                fl = f.lower()
                if fl.endswith("_subbed.mp4"):
                    subbed_mp4s.append(f)
                elif fl.endswith(".mp4"):
                    cut_mp4s.append(f)
        clip_total = 0
        if os.path.exists(ds_path):
            try:
                data = json.load(open(ds_path, "r", encoding="utf-8"))
                clip_total = len(data) if isinstance(data, list) else 1
            except Exception:
                pass
        stats[4] = (min(len(cut_mp4s), clip_total) if clip_total else len(cut_mp4s), clip_total or len(cut_mp4s))

        # Step 5: Subbed
        stats[5] = (len(subbed_mp4s), len(cut_mp4s))

        # Step 6: Covers
        cov_dir = os.path.join(root_dir, "切片", "封面")
        cov_count = 0
        if os.path.isdir(cov_dir):
            cov_count = sum(1 for f in os.listdir(cov_dir) if f.lower().endswith((".jpg", ".jpeg", ".png")))
        stats[6] = (cov_count, len(subbed_mp4s) or len(cut_mp4s))

        # Step 7: Manifest
        mf_path = os.path.join(root_dir, "upload_manifest.json")
        if os.path.exists(mf_path):
            try:
                items = json.load(open(mf_path, "r", encoding="utf-8"))
                if isinstance(items, list):
                    done = sum(1 for it in items if it.get("upload_status") == "success")
                    stats[7] = (done, len(items))
            except Exception:
                pass
        return stats

    def _refresh_all_views(self):
        root_dir = self.top_dir.text()
        scfg = self._get_streamer_cfg()
        s5_on = bool(scfg.get("step5_burn", {}).get("enabled", False))
        s2_eng = scfg.get("step2_subtitle", {}).get("engine", "—")
        s5_eng = scfg.get("step5_burn", {}).get("engine", "—")

        self.ov_streamer_info.setText(
            f"主播: {self.top_streamer.currentText().strip() or '未选'}   |   "
            f"步骤2 引擎: {s2_eng}   |   步骤5 引擎: {s5_eng} ({'启用' if s5_on else '禁用'})"
        )
        self._set_pill(
            self.s5_streamer_banner,
            "active" if s5_on else "idle",
            "一键流转中步骤 5 已启用（跟随主播配置）" if s5_on else "一键流转中步骤 5 已禁用（跟随主播配置，可在此页手动执行）",
        )

        stats = self._scan_step_stats(root_dir)
        self.kpi_videos.set_metric(str(stats[2][1]), f"FLV 待转 {max(0, stats[1][1] - stats[1][0])}")
        self.kpi_srts.set_metric(f"{stats[2][0]}/{stats[2][1]}", "SRT 覆盖")
        self.kpi_clips.set_metric(str(stats[4][0]), f"已烧录 {stats[5][0]}")
        self.kpi_uploads.set_metric(str(max(0, stats[7][1] - stats[7][0])), f"已投 {stats[7][0]}/{stats[7][1]}")

        self.s3_ds_status.setText("Data_source.txt: 已生成" if stats[3][0] else "Data_source.txt: 尚未生成")
        self.s4_status.setText(f"当前切片进度: {stats[4][0]} / {stats[4][1]}")

        for step_no in range(1, 8):
            done, total = stats[step_no]
            if step_no == 5 and not s5_on:
                st, btxt, ctxt = "idle", "禁用", "已禁用"
            elif total == 0:
                st, btxt, ctxt = "idle", "0/0", "未开始"
            elif done >= total:
                st, btxt, ctxt = "done", f"{done}/{total}", "已完成"
            else:
                st, btxt, ctxt = "pending", f"{done}/{total}", "待处理"
            self._set_pill(self._rail_badges[step_no], st, btxt)
            self._set_pill(self._overview_cards[step_no]["pill"], st, ctxt)
            self._overview_cards[step_no]["metric"].setText(f"真实产物: {done} / {total}")

        self._populate_file_tables(root_dir)
        if self._current_nav == "step_7":
            self._refresh_manifest_view()
        elif self._current_nav == "step_6":
            self._refresh_cover_gallery()

    def _populate_file_tables(self, root_dir: str):
        rows = []
        if root_dir and os.path.isdir(root_dir):
            for fn in sorted(os.listdir(root_dir)):
                fp = os.path.join(root_dir, fn)
                if not os.path.isfile(fp):
                    continue
                ext = os.path.splitext(fn)[1].lower().lstrip(".").upper() or "FILE"
                size_mb = os.path.getsize(fp) / (1024 * 1024)
                size_str = f"{size_mb:.1f} MB" if size_mb >= 0.1 else f"{os.path.getsize(fp) // 1024} KB"
                rows.append((fn, ext, size_str))
        for tbl in (self.ov_table, self.s1_table):
            tbl.setRowCount(len(rows))
            for r, (fn, ext, sz) in enumerate(rows):
                tbl.setItem(r, 0, QTableWidgetItem(fn))
                tbl.setItem(r, 1, QTableWidgetItem(ext))
                tbl.setItem(r, 2, QTableWidgetItem(sz))

    def _refresh_cover_gallery(self):
        while self.s6_gallery_grid.count():
            it = self.s6_gallery_grid.takeAt(0)
            if it.widget() is not None:
                it.widget().deleteLater()
        cov_dir = os.path.join(self.top_dir.text(), "切片", "封面") if self.top_dir.text() else ""
        imgs = []
        if cov_dir and os.path.isdir(cov_dir):
            imgs = [
                os.path.join(cov_dir, f) for f in sorted(os.listdir(cov_dir))
                if f.lower().endswith((".jpg", ".jpeg", ".png"))
            ][:8]
        if not imgs:
            lbl = QLabel("暂无封面图，执行封面生成后将在此展示预览。")
            lbl.setProperty("muted", True)
            self.s6_gallery_grid.addWidget(lbl, 0, 0)
            return
        for idx, path in enumerate(imgs):
            card = QFrame()
            card.setProperty("stepCard", True)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(6, 6, 6, 6)
            img_lbl = QLabel()
            img_lbl.setFixedSize(220, 124)
            img_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            img_lbl.setPixmap(QPixmap(path).scaled(220, 124, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            name_lbl = QLabel(os.path.basename(path)[:26])
            name_lbl.setProperty("muted", True)
            cl.addWidget(img_lbl)
            cl.addWidget(name_lbl)
            self.s6_gallery_grid.addWidget(card, idx // 4, idx % 4)

    def _toggle_theme(self):
        self._apply_theme("light" if self._theme_name == "dark" else "dark", persist=True)

    def _apply_theme(self, name: str, persist: bool = False):
        self._theme_name = "dark" if name == "dark" else "light"
        set_studio_theme(self._theme_name)
        qss = build_studio_qss(STUDIO_TOKENS)
        t = STUDIO_TOKENS
        app = QApplication.instance()
        if app is not None:
            pal = QPalette()
            pal.setColor(QPalette.ColorRole.Window, QColor(t["canvas"]))
            pal.setColor(QPalette.ColorRole.WindowText, QColor(t["text"]))
            pal.setColor(QPalette.ColorRole.Base, QColor(t["input"]))
            pal.setColor(QPalette.ColorRole.AlternateBase, QColor(t["surface_alt"]))
            pal.setColor(QPalette.ColorRole.Text, QColor(t["text"]))
            pal.setColor(QPalette.ColorRole.Button, QColor(t["surface"]))
            pal.setColor(QPalette.ColorRole.ButtonText, QColor(t["text"]))
            app.setPalette(pal)
            app.setStyleSheet(qss)
        else:
            self.setStyleSheet(qss)
        self.btn_theme.setText("浅色" if self._theme_name == "dark" else "深色")
        self.log_text.setStyleSheet(
            f"QPlainTextEdit{{background:{t['log_bg']};color:{t['text']};"
            f"border:1px solid {t['border']};border-radius:6px;"
            "font-family:Consolas,'Microsoft YaHei UI';font-size:12px;padding:8px;}}"
        )
        self._log_hl.refresh()
        self.update()
        if persist:
            self._save_gui_config()


def main():
    app = QApplication(sys.argv)
    app.setFont(QFont("Microsoft YaHei UI", 10))
    win = AutoClipStudioWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
