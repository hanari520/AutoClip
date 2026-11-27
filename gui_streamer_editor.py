# -*- coding: utf-8 -*-
"""Embedded PyQt6 Streamer Default Config Editor for AutoClip Studio.

Replaces the standalone Tkinter ``config_gui.py`` workflow inside the main Studio window,
reading and writing ``configs/streamers/{name}.json`` while preserving any extra fields.
"""

import json
import os
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from utils.meme_keywords import normalize_keywords

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
STREAMER_CONFIG_DIR = os.path.join(PROJECT_ROOT, "configs", "streamers")

ASR_ENGINES = ["firered", "portable", "funasr", "whisper", "belle", "qwen3", "moss"]
ASR_MODELS = [
    "FireRedASR2-AED",
    "SenseVoiceSmall",
    "Qwen3-ASR-1.7B",
    "Qwen3-ASR-0.6B",
    "large-v3-turbo",
]

TEMPLATES = {
    "vup_firered": {
        "name": "VUP 虚拟主播（FireRedASR2S 推荐）",
        "cfg": {
            "step1_prepare": {
                "convert_flv": True,
                "portrait_to_landscape": True,
                "burn_danmu": False,
            },
            "step2_subtitle": {
                "engine": "firered",
                "model": "FireRedASR2-AED",
                "language": "zh",
                "vad": True,
                "speaker_diarization": False,
            },
            "step3_highlight": {"mode": "llm", "prompt_dir": ""},
            "step4_clip": {"output_dir": "{input_dir}/切片"},
            "step5_burn": {
                "enabled": False,
                "skip_asr": False,
                "engine": "firered",
                "model": "FireRedASR2-AED",
                "language": "zh",
                "vad": True,
                "font": "抖音美好体.otf",
                "font_size": 80,
                "outline": 5,
                "shadow": True,
                "shadow_color": "white",
                "margin_v": 100,
                "color": "&H00FFFFFF",
                "outline_color": "&H00000000",
            },
            "step6_cover": {
                "style": "random_1_4",
                "font": "抖音美好体.otf",
                "output_dir": "{input_dir}/切片/封面",
                "match_subbed_only": True,
            },
            "step7_upload": {
                "tid": 27,
                "copyright": "original",
                "no_reprint": False,
                "tags": ["虚拟主播", "ai切片"],
            },
        },
    },
    "vup_singer": {
        "name": "歌势 VUP（音乐翻唱分区 tid=36）",
        "cfg": {
            "step1_prepare": {
                "convert_flv": True,
                "portrait_to_landscape": True,
                "burn_danmu": False,
            },
            "step2_subtitle": {
                "engine": "firered",
                "model": "FireRedASR2-AED",
                "language": "zh",
                "vad": True,
                "speaker_diarization": False,
            },
            "step3_highlight": {"mode": "llm", "prompt_dir": ""},
            "step4_clip": {"output_dir": "{input_dir}/切片"},
            "step5_burn": {
                "enabled": False,
                "skip_asr": False,
                "engine": "firered",
                "model": "FireRedASR2-AED",
                "language": "zh",
                "vad": True,
                "font": "MaokenAssortedSans",
                "font_size": 80,
                "outline": 8,
                "shadow": False,
                "shadow_color": "black",
                "margin_v": 80,
                "color": "&H00FFFFFF",
                "outline_color": "&H00000000",
            },
            "step6_cover": {
                "style": "random_1_4",
                "font": "MaoKenShiJinHei-2.ttf",
                "output_dir": "{input_dir}/切片/封面",
                "match_subbed_only": True,
            },
            "step7_upload": {
                "tid": 36,
                "copyright": "original",
                "no_reprint": False,
                "tags": ["翻唱", "ai切片"],
            },
        },
    },
}


class StreamerConfigPanel(QWidget):
    """Embedded panel for viewing and editing ``configs/streamers/*.json``."""

    config_saved = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._current_streamer = ""
        self._raw_cfg = {}
        self._keywords = []
        self._build_ui()
        self.reload_streamers()

    def _card(self, title: str):
        card = QFrame()
        card.setProperty("card", True)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)
        lbl = QLabel(title)
        lbl.setProperty("title", True)
        layout.addWidget(lbl)
        return card, layout

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(12)

        # Fixed header bar
        header = QHBoxLayout()
        header.setSpacing(10)
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        h = QLabel("主播默认配置")
        h.setProperty("heading", True)
        sub = QLabel("编辑 configs/streamers/*.json，保存后一键流转与主界面立即生效")
        sub.setProperty("muted", True)
        title_box.addWidget(h)
        title_box.addWidget(sub)
        header.addLayout(title_box, 1)

        self.streamer_combo = QComboBox()
        self.streamer_combo.setMinimumWidth(180)
        self.streamer_combo.currentTextChanged.connect(self._on_streamer_selected)
        header.addWidget(self.streamer_combo)

        btn_new = QPushButton("新建主播")
        btn_new.clicked.connect(self._create_new_streamer)
        header.addWidget(btn_new)

        self.tpl_combo = QComboBox()
        self.tpl_combo.addItem("套用模板...", "")
        for key, tpl in TEMPLATES.items():
            self.tpl_combo.addItem(tpl["name"], key)
        self.tpl_combo.currentIndexChanged.connect(self._apply_template)
        header.addWidget(self.tpl_combo)

        btn_save = QPushButton("保存配置")
        btn_save.setProperty("role", "primary")
        btn_save.clicked.connect(self.save_current_config)
        header.addWidget(btn_save)
        root.addLayout(header)

        self.status_label = QLabel("")
        self.status_label.setProperty("muted", True)
        root.addWidget(self.status_label)

        # Scrollable form body
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 8, 12)
        body_layout.setSpacing(12)

        # 1. Basic Info
        c_basic, l_basic = self._card("基本信息与 B 站链接")
        g_basic = QGridLayout()
        g_basic.setHorizontalSpacing(12)
        g_basic.setVerticalSpacing(8)
        self.ed_desc = QLineEdit()
        self.ed_desc.setPlaceholderText("主播简介或默认配置说明")
        self.ed_space = QLineEdit()
        self.ed_space.setPlaceholderText("https://space.bilibili.com/...")
        self.ed_live = QLineEdit()
        self.ed_live.setPlaceholderText("https://live.bilibili.com/...")
        g_basic.addWidget(QLabel("描述"), 0, 0)
        g_basic.addWidget(self.ed_desc, 0, 1, 1, 3)
        g_basic.addWidget(QLabel("B站空间"), 1, 0)
        g_basic.addWidget(self.ed_space, 1, 1)
        g_basic.addWidget(QLabel("直播间"), 1, 2)
        g_basic.addWidget(self.ed_live, 1, 3)
        g_basic.setColumnStretch(1, 1)
        g_basic.setColumnStretch(3, 1)
        l_basic.addLayout(g_basic)
        body_layout.addWidget(c_basic)

        # 2. Step 1 & Step 2 & Step 3/4
        c_pipe, l_pipe = self._card("步骤 1–4：预处理 / 字幕识别 / 高光与切片")
        g_pipe = QGridLayout()
        g_pipe.setHorizontalSpacing(12)
        g_pipe.setVerticalSpacing(8)

        self.cb_s1_flv = QCheckBox("步骤1: FLV 转 MP4")
        self.cb_s1_portrait = QCheckBox("步骤1: 竖屏转横屏 1080p")
        self.cb_s1_danmu = QCheckBox("步骤1: 压制同名弹幕")
        s1_row = QHBoxLayout()
        s1_row.setSpacing(16)
        s1_row.addWidget(self.cb_s1_flv)
        s1_row.addWidget(self.cb_s1_portrait)
        s1_row.addWidget(self.cb_s1_danmu)
        s1_row.addStretch()
        g_pipe.addLayout(s1_row, 0, 0, 1, 4)

        self.cb_s2_engine = QComboBox()
        self.cb_s2_engine.addItems(ASR_ENGINES)
        self.cb_s2_model = QComboBox()
        self.cb_s2_model.setEditable(True)
        self.cb_s2_model.addItems(ASR_MODELS)
        self.ed_s2_lang = QLineEdit("zh")
        self.cb_s2_dia = QCheckBox("启用说话人分离")

        g_pipe.addWidget(QLabel("步骤2 引擎"), 1, 0)
        g_pipe.addWidget(self.cb_s2_engine, 1, 1)
        g_pipe.addWidget(QLabel("步骤2 模型"), 1, 2)
        g_pipe.addWidget(self.cb_s2_model, 1, 3)
        g_pipe.addWidget(QLabel("步骤2 语言"), 2, 0)
        g_pipe.addWidget(self.ed_s2_lang, 2, 1)
        g_pipe.addWidget(self.cb_s2_dia, 2, 2, 1, 2)

        self.cb_s3_mode = QComboBox()
        self.cb_s3_mode.addItems(["llm", "danmaku", "combined", "multi"])
        self.ed_s3_prompt = QLineEdit()
        self.ed_s3_prompt.setPlaceholderText("可选提示词目录，留空用默认")
        self.ed_s4_out = QLineEdit("{input_dir}/切片")
        g_pipe.addWidget(QLabel("步骤3 模式"), 3, 0)
        g_pipe.addWidget(self.cb_s3_mode, 3, 1)
        g_pipe.addWidget(QLabel("提示词目录"), 3, 2)
        g_pipe.addWidget(self.ed_s3_prompt, 3, 3)
        g_pipe.addWidget(QLabel("步骤4 输出"), 4, 0)
        g_pipe.addWidget(self.ed_s4_out, 4, 1, 1, 3)
        g_pipe.setColumnStretch(1, 1)
        g_pipe.setColumnStretch(3, 1)
        l_pipe.addLayout(g_pipe)
        body_layout.addWidget(c_pipe)

        # 3. Step 5 Burn Subtitles
        c_s5, l_s5 = self._card("步骤 5：字幕烧录（一键流转开关与样式）")
        g_s5 = QGridLayout()
        g_s5.setHorizontalSpacing(12)
        g_s5.setVerticalSpacing(8)
        self.cb_s5_enabled = QCheckBox("一键流转启用步骤 5 字幕烧录")
        self.cb_s5_skip_asr = QCheckBox("跳过 ASR（复用已有 SRT）")
        self.cb_s5_shadow = QCheckBox("启用字幕阴影")
        s5_flags = QHBoxLayout()
        s5_flags.setSpacing(16)
        s5_flags.addWidget(self.cb_s5_enabled)
        s5_flags.addWidget(self.cb_s5_skip_asr)
        s5_flags.addWidget(self.cb_s5_shadow)
        s5_flags.addStretch()
        g_s5.addLayout(s5_flags, 0, 0, 1, 4)

        self.cb_s5_engine = QComboBox()
        self.cb_s5_engine.addItems(ASR_ENGINES)
        self.cb_s5_model = QComboBox()
        self.cb_s5_model.setEditable(True)
        self.cb_s5_model.addItems(ASR_MODELS)
        self.ed_s5_font = QLineEdit("抖音美好体.otf")
        self.sp_s5_size = QSpinBox()
        self.sp_s5_size.setRange(16, 200)
        self.sp_s5_size.setValue(80)
        self.sp_s5_outline = QSpinBox()
        self.sp_s5_outline.setRange(0, 30)
        self.sp_s5_outline.setValue(5)
        self.sp_s5_margin = QSpinBox()
        self.sp_s5_margin.setRange(0, 400)
        self.sp_s5_margin.setValue(100)
        self.ed_s5_color = QLineEdit("&H00FFFFFF")
        self.ed_s5_outline_color = QLineEdit("&H00000000")

        g_s5.addWidget(QLabel("ASR 引擎"), 1, 0)
        g_s5.addWidget(self.cb_s5_engine, 1, 1)
        g_s5.addWidget(QLabel("ASR 模型"), 1, 2)
        g_s5.addWidget(self.cb_s5_model, 1, 3)
        g_s5.addWidget(QLabel("字幕字体"), 2, 0)
        g_s5.addWidget(self.ed_s5_font, 2, 1)
        g_s5.addWidget(QLabel("字号"), 2, 2)
        g_s5.addWidget(self.sp_s5_size, 2, 3)
        g_s5.addWidget(QLabel("描边宽度"), 3, 0)
        g_s5.addWidget(self.sp_s5_outline, 3, 1)
        g_s5.addWidget(QLabel("底部边距"), 3, 2)
        g_s5.addWidget(self.sp_s5_margin, 3, 3)
        g_s5.addWidget(QLabel("主色 (ASS)"), 4, 0)
        g_s5.addWidget(self.ed_s5_color, 4, 1)
        g_s5.addWidget(QLabel("描边色"), 4, 2)
        g_s5.addWidget(self.ed_s5_outline_color, 4, 3)
        g_s5.setColumnStretch(1, 1)
        g_s5.setColumnStretch(3, 1)
        l_s5.addLayout(g_s5)
        body_layout.addWidget(c_s5)

        # 4. Step 6 & 7
        c_s67, l_s67 = self._card("步骤 6–7：封面与 B 站投稿默认值")
        g_s67 = QGridLayout()
        g_s67.setHorizontalSpacing(12)
        g_s67.setVerticalSpacing(8)
        self.cb_s6_style = QComboBox()
        self.cb_s6_style.addItems(["random_1_4", "style1", "style2", "style3", "style4", "style5"])
        self.ed_s6_font = QLineEdit("抖音美好体.otf")
        self.sp_s7_tid = QSpinBox()
        self.sp_s7_tid.setRange(1, 9999)
        self.sp_s7_tid.setValue(27)
        self.cb_s7_cr = QComboBox()
        self.cb_s7_cr.addItems(["original", "reprint"])
        self.ed_s7_tags = QLineEdit()
        self.ed_s7_tags.setPlaceholderText("用逗号分隔，例如：虚拟主播,ai切片")
        g_s67.addWidget(QLabel("封面样式"), 0, 0)
        g_s67.addWidget(self.cb_s6_style, 0, 1)
        g_s67.addWidget(QLabel("封面字体"), 0, 2)
        g_s67.addWidget(self.ed_s6_font, 0, 3)
        g_s67.addWidget(QLabel("分区 TID"), 1, 0)
        g_s67.addWidget(self.sp_s7_tid, 1, 1)
        g_s67.addWidget(QLabel("版权类型"), 1, 2)
        g_s67.addWidget(self.cb_s7_cr, 1, 3)
        g_s67.addWidget(QLabel("默认标签"), 2, 0)
        g_s67.addWidget(self.ed_s7_tags, 2, 1, 1, 3)
        g_s67.setColumnStretch(1, 1)
        g_s67.setColumnStretch(3, 1)
        l_s67.addLayout(g_s67)
        body_layout.addWidget(c_s67)

        # 5. Keywords chips
        c_kw, l_kw = self._card("主播梗词 / 关键词（点击标签可移除）")
        kw_input_row = QHBoxLayout()
        kw_input_row.setSpacing(8)
        self.ed_kw = QLineEdit()
        self.ed_kw.setPlaceholderText("输入新关键词后回车或点击添加")
        self.ed_kw.returnPressed.connect(self._add_keyword)
        btn_add_kw = QPushButton("添加")
        btn_add_kw.clicked.connect(self._add_keyword)
        kw_input_row.addWidget(self.ed_kw, 1)
        kw_input_row.addWidget(btn_add_kw)
        l_kw.addLayout(kw_input_row)

        self.kw_container = QWidget()
        self.kw_grid = QGridLayout(self.kw_container)
        self.kw_grid.setContentsMargins(0, 4, 0, 0)
        self.kw_grid.setSpacing(6)
        l_kw.addWidget(self.kw_container)
        body_layout.addWidget(c_kw)

        body_layout.addStretch(1)
        scroll.setWidget(body)
        root.addWidget(scroll, 1)

    def reload_streamers(self, select_name: str = ""):
        streamers = []
        if os.path.isdir(STREAMER_CONFIG_DIR):
            for fn in sorted(os.listdir(STREAMER_CONFIG_DIR)):
                if fn.endswith(".json"):
                    streamers.append(fn[:-5])
        target = select_name or self._current_streamer
        self.streamer_combo.blockSignals(True)
        self.streamer_combo.clear()
        self.streamer_combo.addItems(streamers)
        if target and target in streamers:
            self.streamer_combo.setCurrentText(target)
        elif streamers:
            self.streamer_combo.setCurrentIndex(0)
        self.streamer_combo.blockSignals(False)
        if self.streamer_combo.currentText():
            self.load_streamer(self.streamer_combo.currentText())

    def load_streamer(self, name: str):
        if not name:
            return
        self._current_streamer = name
        if self.streamer_combo.currentText() != name:
            idx = self.streamer_combo.findText(name)
            if idx >= 0:
                self.streamer_combo.blockSignals(True)
                self.streamer_combo.setCurrentIndex(idx)
                self.streamer_combo.blockSignals(False)
        path = os.path.join(STREAMER_CONFIG_DIR, f"{name}.json")
        if not os.path.exists(path):
            self._raw_cfg = {"streamer_name": name, "version": 1}
            self.status_label.setText(f"新建配置（尚未保存）: {name}")
            return
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                cfg = json.load(f)
            self._raw_cfg = cfg
            self._fill_form(cfg)
            self.status_label.setText(f"已加载: {path}")
        except Exception as exc:
            self.status_label.setText(f"读取失败: {exc}")

    def _on_streamer_selected(self, name: str):
        if name:
            self.load_streamer(name)

    def _create_new_streamer(self):
        name, ok = QInputDialog.getText(self, "新建主播配置", "输入主播名称:")
        name = (name or "").strip()
        if not ok or not name:
            return
        if self.streamer_combo.findText(name) < 0:
            self.streamer_combo.addItem(name)
        self.streamer_combo.setCurrentText(name)
        self._current_streamer = name
        self._raw_cfg = {"streamer_name": name, "version": 1}
        self._fill_form(TEMPLATES["vup_firered"]["cfg"])
        self.ed_desc.setText(f"{name} 默认一键切片+投稿配置")
        self.status_label.setText(f"已创建草稿: {name}（请点击「保存配置」）")

    def _apply_template(self, idx: int):
        key = self.tpl_combo.currentData()
        if not key or key not in TEMPLATES:
            return
        self._fill_form(TEMPLATES[key]["cfg"])
        self.status_label.setText(f"已套用模板: {TEMPLATES[key]['name']}（尚未保存）")
        self.tpl_combo.blockSignals(True)
        self.tpl_combo.setCurrentIndex(0)
        self.tpl_combo.blockSignals(False)

    def _fill_form(self, cfg: dict):
        self.ed_desc.setText(str(cfg.get("description", "")))
        bl = cfg.get("bilibili_links", {}) or {}
        self.ed_space.setText(str(bl.get("space", bl.get("uid", ""))))
        self.ed_live.setText(str(bl.get("live", bl.get("room", ""))))

        s1 = cfg.get("step1_prepare", {}) or {}
        self.cb_s1_flv.setChecked(bool(s1.get("convert_flv", True)))
        self.cb_s1_portrait.setChecked(bool(s1.get("portrait_to_landscape", True)))
        self.cb_s1_danmu.setChecked(bool(s1.get("burn_danmu", False)))

        s2 = cfg.get("step2_subtitle", {}) or {}
        self.cb_s2_engine.setCurrentText(str(s2.get("engine", "firered")))
        self.cb_s2_model.setCurrentText(str(s2.get("model", "FireRedASR2-AED")))
        self.ed_s2_lang.setText(str(s2.get("language", "zh")))
        self.cb_s2_dia.setChecked(bool(s2.get("speaker_diarization", False)))

        s3 = cfg.get("step3_highlight", {}) or {}
        self.cb_s3_mode.setCurrentText(str(s3.get("mode", "llm")))
        self.ed_s3_prompt.setText(str(s3.get("prompt_dir", "")))

        s4 = cfg.get("step4_clip", {}) or {}
        self.ed_s4_out.setText(str(s4.get("output_dir", "{input_dir}/切片")))

        s5 = cfg.get("step5_burn", {}) or {}
        self.cb_s5_enabled.setChecked(bool(s5.get("enabled", False)))
        self.cb_s5_skip_asr.setChecked(bool(s5.get("skip_asr", False)))
        self.cb_s5_shadow.setChecked(bool(s5.get("shadow", True)))
        self.cb_s5_engine.setCurrentText(str(s5.get("engine", "firered")))
        self.cb_s5_model.setCurrentText(str(s5.get("model", "FireRedASR2-AED")))
        self.ed_s5_font.setText(str(s5.get("font", "抖音美好体.otf")))
        self.sp_s5_size.setValue(int(s5.get("font_size", 80) or 80))
        self.sp_s5_outline.setValue(int(s5.get("outline", 5) or 5))
        self.sp_s5_margin.setValue(int(s5.get("margin_v", 100) or 100))
        self.ed_s5_color.setText(str(s5.get("color", "&H00FFFFFF")))
        self.ed_s5_outline_color.setText(str(s5.get("outline_color", "&H00000000")))

        s6 = cfg.get("step6_cover", {}) or {}
        self.cb_s6_style.setCurrentText(str(s6.get("style", "random_1_4")))
        self.ed_s6_font.setText(str(s6.get("font", "抖音美好体.otf")))

        s7 = cfg.get("step7_upload", {}) or {}
        self.sp_s7_tid.setValue(int(s7.get("tid", 27) or 27))
        self.cb_s7_cr.setCurrentText(str(s7.get("copyright", "original")))
        self.ed_s7_tags.setText(", ".join(s7.get("tags", []) or []))

        self._keywords = normalize_keywords(cfg.get("keywords", []) or [])
        self._render_keywords()

    def _add_keyword(self):
        kw = self.ed_kw.text().strip()
        self.ed_kw.clear()
        if kw and kw not in self._keywords:
            self._keywords.append(kw)
            self._render_keywords()

    def _remove_keyword(self, kw: str):
        self._keywords = [k for k in self._keywords if k != kw]
        self._render_keywords()

    def _render_keywords(self):
        while self.kw_grid.count():
            item = self.kw_grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        if not self._keywords:
            lbl = QLabel("暂无关键词")
            lbl.setProperty("muted", True)
            self.kw_grid.addWidget(lbl, 0, 0)
            return
        cols = 5
        for idx, kw in enumerate(self._keywords):
            btn = QPushButton(f"{kw}  ×")
            btn.setProperty("chip", True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, k=kw: self._remove_keyword(k))
            self.kw_grid.addWidget(btn, idx // cols, idx % cols)

    def save_current_config(self):
        name = self._current_streamer or self.streamer_combo.currentText().strip()
        if not name:
            QMessageBox.warning(self, "提示", "请先选择或新建主播")
            return
        # Merge into _raw_cfg so extra custom fields (e.g. title_suffix_name, cover_rule) stay intact.
        cfg = dict(self._raw_cfg) if isinstance(self._raw_cfg, dict) else {}
        cfg["streamer_name"] = name
        cfg.setdefault("version", 1)
        cfg["description"] = self.ed_desc.text().strip()

        bl = dict(cfg.get("bilibili_links") or {})
        bl["space"] = self.ed_space.text().strip()
        bl["live"] = self.ed_live.text().strip()
        cfg["bilibili_links"] = bl

        s1 = dict(cfg.get("step1_prepare") or {})
        s1["convert_flv"] = self.cb_s1_flv.isChecked()
        s1["portrait_to_landscape"] = self.cb_s1_portrait.isChecked()
        s1["burn_danmu"] = self.cb_s1_danmu.isChecked()
        cfg["step1_prepare"] = s1

        s2 = dict(cfg.get("step2_subtitle") or {})
        s2["engine"] = self.cb_s2_engine.currentText().strip()
        s2["model"] = self.cb_s2_model.currentText().strip()
        s2["language"] = self.ed_s2_lang.text().strip() or "zh"
        s2["speaker_diarization"] = self.cb_s2_dia.isChecked()
        cfg["step2_subtitle"] = s2

        s3 = dict(cfg.get("step3_highlight") or {})
        s3["mode"] = self.cb_s3_mode.currentText().strip()
        s3["prompt_dir"] = self.ed_s3_prompt.text().strip()
        cfg["step3_highlight"] = s3

        s4 = dict(cfg.get("step4_clip") or {})
        s4["output_dir"] = self.ed_s4_out.text().strip() or "{input_dir}/切片"
        cfg["step4_clip"] = s4

        s5 = dict(cfg.get("step5_burn") or {})
        s5["enabled"] = self.cb_s5_enabled.isChecked()
        s5["skip_asr"] = self.cb_s5_skip_asr.isChecked()
        s5["shadow"] = self.cb_s5_shadow.isChecked()
        s5["engine"] = self.cb_s5_engine.currentText().strip()
        s5["model"] = self.cb_s5_model.currentText().strip()
        s5["font"] = self.ed_s5_font.text().strip()
        s5["font_size"] = self.sp_s5_size.value()
        s5["outline"] = self.sp_s5_outline.value()
        s5["margin_v"] = self.sp_s5_margin.value()
        s5["color"] = self.ed_s5_color.text().strip()
        s5["outline_color"] = self.ed_s5_outline_color.text().strip()
        cfg["step5_burn"] = s5

        s6 = dict(cfg.get("step6_cover") or {})
        s6["style"] = self.cb_s6_style.currentText().strip()
        s6["font"] = self.ed_s6_font.text().strip()
        cfg["step6_cover"] = s6

        s7 = dict(cfg.get("step7_upload") or {})
        s7["tid"] = self.sp_s7_tid.value()
        s7["copyright"] = self.cb_s7_cr.currentText().strip()
        tags = [t.strip() for t in self.ed_s7_tags.text().replace("，", ",").split(",") if t.strip()]
        s7["tags"] = tags
        cfg["step7_upload"] = s7

        cfg["keywords"] = normalize_keywords(self._keywords)

        os.makedirs(STREAMER_CONFIG_DIR, exist_ok=True)
        path = os.path.join(STREAMER_CONFIG_DIR, f"{name}.json")
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
                f.write("\n")
            self._raw_cfg = cfg
            self.status_label.setText(f"已保存: {path}")
            self.config_saved.emit(name)
        except Exception as exc:
            QMessageBox.critical(self, "保存失败", str(exc))
