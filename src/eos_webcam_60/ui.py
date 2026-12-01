"""Modern dark bilingual (EN / IT) PySide6 desktop GUI for EOS Webcam 60."""

from __future__ import annotations

import sys
import threading
from pathlib import Path
from typing import Optional

import cv2
import numpy as np
from PySide6.QtCore import QSettings, QSignalBlocker, QSize, Qt, QTimer, Signal, Slot
from PySide6.QtGui import QAction, QColor, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSystemTrayIcon,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from . import __app_name__, __version__
from .canon_eos import CameraPropsState
from .diagnostics import format_report, run_diagnostics
from .i18n import SUPPORTED_LANGUAGES, create_flag_icon, tr
from .interpolator import MODE_LABELS, InterpMode
from .pipeline import CapturePipeline, PipelineSettings, TelemetrySnapshot
from .zadig_helper import download_and_launch_zadig

DARK_STYLESHEET = """
QMainWindow, QDialog, QWidget {
    background-color: #12151b;
    color: #e8edf5;
    font-family: "Segoe UI", sans-serif;
    font-size: 13px;
}
QScrollArea {
    border: none;
    background-color: transparent;
}
QScrollBar:vertical {
    background: #161a22;
    width: 8px;
    border-radius: 4px;
}
QScrollBar::handle:vertical {
    background: #333c4f;
    min-height: 28px;
    border-radius: 4px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QGroupBox {
    background-color: #191e27;
    border: 1px solid #283040;
    border-radius: 10px;
    margin-top: 14px;
    padding: 16px 12px 12px 12px;
    font-weight: 600;
    color: #b7c5db;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 12px;
    top: 2px;
    padding: 0 6px;
}
QPushButton {
    background-color: #252d3c;
    border: 1px solid #384459;
    border-radius: 8px;
    padding: 8px 14px;
    min-height: 20px;
    font-weight: 600;
    color: #eef3fa;
}
QPushButton:hover {
    background-color: #303b4f;
    border-color: #4a5975;
}
QPushButton:pressed {
    background-color: #1d2430;
}
QPushButton:disabled {
    background-color: #1d222d;
    border-color: #2a3140;
    color: #7c899e;
}
QPushButton#primaryBtn {
    background-color: #2b6ef2;
    border: 1px solid #4483ff;
}
QPushButton#primaryBtn:hover {
    background-color: #3d7dff;
}
QPushButton#dangerBtn {
    background-color: #c93b4b;
    border: 1px solid #e05262;
}
QPushButton#dangerBtn:hover {
    background-color: #db4858;
}
QPushButton#vcamOnBtn {
    background-color: #1c9c62;
    border: 1px solid #28b977;
}
QPushButton#vcamOnBtn:hover {
    background-color: #23b070;
}
QPushButton#focusBtn {
    padding: 7px 8px;
    font-size: 12px;
}
QPushButton#langChoiceBtn {
    padding: 16px 24px;
    font-size: 15px;
    min-width: 175px;
    border-radius: 10px;
}
QComboBox {
    background-color: #202634;
    border: 1px solid #354056;
    border-radius: 7px;
    padding: 6px 12px;
    min-height: 22px;
}
QComboBox:hover {
    border-color: #4b5a78;
}
QComboBox:disabled {
    background-color: #171b24;
    border-color: #252c3b;
    color: #76839a;
}
QComboBox::drop-down {
    border: none;
    width: 24px;
}
QComboBox QAbstractItemView {
    background-color: #1c222e;
    border: 1px solid #384459;
    selection-background-color: #2b6ef2;
    padding: 4px;
}
QCheckBox {
    spacing: 8px;
    padding: 2px 0;
}
QSlider::groove:horizontal {
    height: 6px;
    background: #283040;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #4483ff;
    width: 14px;
    height: 14px;
    margin: -4px 0;
    border-radius: 7px;
}
QLabel#badge {
    background-color: #1c222e;
    border: 1px solid #2e384b;
    border-radius: 7px;
    padding: 6px 12px;
    font-weight: 600;
    font-size: 12px;
}
QLabel#modeDialLabel {
    background-color: #141821;
    border: 1px solid #2a3345;
    border-radius: 6px;
    padding: 5px 8px;
    color: #9ec5fe;
    font-size: 12px;
    font-weight: 600;
}
QLabel#statusBarLabel {
    color: #9baac0;
    font-size: 12px;
}
QTextBrowser {
    background-color: #171b23;
    border: 1px solid #283040;
    border-radius: 8px;
    padding: 10px;
    color: #dce4f0;
}
"""

MODE_I18N_KEYS: dict[InterpMode, str] = {
    "eco": "mode_eco",
    "blend": "mode_blend",
    "optical_flow": "mode_optical_flow",
    "ai_directml": "mode_ai_directml",
}


def _create_app_icon() -> QIcon:
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor("#2b6ef2"))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(4, 4, 56, 56, 14, 14)
    p.setBrush(QColor("#12151b"))
    p.drawEllipse(16, 16, 32, 32)
    p.setBrush(QColor("#4cc9f0"))
    p.drawEllipse(24, 24, 16, 16)
    p.end()
    return QIcon(pix)


def _find_bundled_doc(project_root: Path, filename: str) -> Optional[Path]:
    """Locate bundled documentation files in either PyInstaller _MEIPASS or source root."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidate = Path(meipass) / filename
        if candidate.exists():
            return candidate
    candidate = project_root / filename
    if candidate.exists():
        return candidate
    return None


class LanguagePickerDialog(QDialog):
    """First-run language selector with UK and Italian flags."""

    def __init__(self, icon: QIcon, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.selected_lang = "en"
        self.setWindowTitle(tr("en", "lang_dialog_title"))
        self.setWindowIcon(icon)
        self.setModal(True)
        self.setFixedWidth(460)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(14)

        heading = QLabel(tr("en", "lang_dialog_heading"))
        heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        heading.setStyleSheet("font-size: 18px; font-weight: 700; color: #f1f5fb;")
        layout.addWidget(heading)

        sub = QLabel(tr("en", "lang_dialog_sub"))
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setWordWrap(True)
        sub.setStyleSheet("color: #9baac0;")
        layout.addWidget(sub)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(14)

        for code, name in SUPPORTED_LANGUAGES:
            btn = QPushButton(f"  {name}")
            btn.setObjectName("langChoiceBtn")
            btn.setIcon(create_flag_icon(code, 30, 20))
            btn.setIconSize(QSize(30, 20))
            btn.clicked.connect(lambda _=False, c=code: self._choose(c))
            btn_row.addWidget(btn)

        layout.addLayout(btn_row)

    def _choose(self, lang_code: str) -> None:
        self.selected_lang = lang_code
        self.accept()


class ZadigSetupGuideDialog(QDialog):
    """First-run (and re-openable) guide for Windows WinUSB driver setup with Zadig."""

    def __init__(
        self,
        lang: str,
        icon: QIcon,
        on_launch_zadig,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._lang = lang
        self._on_launch_zadig = on_launch_zadig
        self.setWindowTitle(tr(lang, "guide_title"))
        self.setWindowIcon(icon)
        self.setModal(True)
        self.resize(560, 440)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(12)

        heading = QLabel(tr(lang, "guide_heading"))
        heading.setStyleSheet("font-size: 16px; font-weight: 700; color: #f1f5fb;")
        heading.setWordWrap(True)
        layout.addWidget(heading)

        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        browser.setHtml(tr(lang, "guide_body"))
        layout.addWidget(browser, 1)

        self.chk_dont_show = QCheckBox(tr(lang, "guide_dont_show"))
        self.chk_dont_show.setChecked(True)
        layout.addWidget(self.chk_dont_show)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        btn_zadig = QPushButton(tr(lang, "guide_btn_zadig"))
        btn_zadig.setObjectName("primaryBtn")
        btn_zadig.clicked.connect(self._handle_launch_zadig)
        btn_row.addWidget(btn_zadig)

        btn_continue = QPushButton(tr(lang, "guide_btn_continue"))
        btn_continue.clicked.connect(self.accept)
        btn_row.addWidget(btn_continue)

        layout.addLayout(btn_row)

    def _handle_launch_zadig(self) -> None:
        self._on_launch_zadig()


class AboutLicensesDialog(QDialog):
    """Displays EOS Webcam 60 license info and THIRD_PARTY_LICENSES.md."""

    def __init__(
        self,
        lang: str,
        project_root: Path,
        icon: QIcon,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr(lang, "about_title"))
        self.setWindowIcon(icon)
        self.resize(640, 520)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)

        header = QLabel(tr(lang, "about_header", version=__version__))
        header.setWordWrap(True)
        header.setStyleSheet("font-weight: 600; color: #d8e3f2;")
        layout.addWidget(header)

        viewer = QTextBrowser()
        viewer.setOpenExternalLinks(True)
        doc_path = _find_bundled_doc(project_root, "THIRD_PARTY_LICENSES.md")
        if doc_path is not None:
            viewer.setMarkdown(doc_path.read_text(encoding="utf-8", errors="replace"))
        else:
            viewer.setPlainText(
                "See THIRD_PARTY_LICENSES.md and LICENSE in the EOS-Webcam-60 GitHub repository:\n"
                "https://github.com/Hiammat/EOS-Webcam-60"
            )
        layout.addWidget(viewer, 1)

        btn_close = QPushButton("OK")
        btn_close.setFixedWidth(110)
        btn_close.clicked.connect(self.accept)
        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_row.addWidget(btn_close)
        layout.addLayout(btn_row)


class MainWindow(QMainWindow):
    """Main desktop window for EOS Webcam 60."""

    frame_ready = Signal(QImage)
    telemetry_ready = Signal(object)
    af_busy_changed = Signal(bool)
    status_override = Signal(str)
    zadig_result = Signal(bool, str)

    def __init__(self, project_root: Path, initial_lang: str = "en") -> None:
        super().__init__()
        self._project_root = project_root
        self._qsettings = QSettings("EOS-Webcam-60", "EOS-Webcam-60")
        self._lang = initial_lang if initial_lang in ("en", "it") else "en"
        self._icon = _create_app_icon()

        self.setWindowTitle(f"{__app_name__} v{__version__}")
        self.setWindowIcon(self._icon)
        self.resize(1340, 820)
        self.setMinimumSize(1080, 680)

        saved_mode = str(self._qsettings.value("mode", "optical_flow"))
        if saved_mode not in MODE_LABELS:
            saved_mode = "optical_flow"
        saved_w = int(self._qsettings.value("width", 1280))
        saved_h = int(self._qsettings.value("height", 720))
        saved_mirror = self._qsettings.value("mirror", True, type=bool)
        saved_crop = self._qsettings.value("crop_16_9", True, type=bool)
        saved_lcd = self._qsettings.value("keep_lcd_on", False, type=bool)
        self._minimize_to_tray = self._qsettings.value("minimize_to_tray", False, type=bool)

        model_candidate = project_root / "models" / "rife.onnx"
        self._pipeline = CapturePipeline(
            settings=PipelineSettings(
                width=saved_w,
                height=saved_h,
                mode=saved_mode,  # type: ignore[arg-type]
                mirror=saved_mirror,
                crop_16_9=saved_crop,
                keep_lcd_on=saved_lcd,
            ),
            model_path=model_candidate if model_candidate.exists() else None,
            on_preview_frame=self._handle_preview_from_thread,
            on_telemetry=self._handle_telemetry_from_thread,
        )

        self._latest_pixmap: Optional[QPixmap] = None
        self._last_telemetry: Optional[TelemetrySnapshot] = None
        self._af_running = False
        self._af_cancel_event = threading.Event()
        self._last_props_version = -1

        self._build_ui()
        self._build_tray()
        self._apply_language()

        self.frame_ready.connect(self._update_preview_image)
        self.telemetry_ready.connect(self._update_telemetry)
        self.af_busy_changed.connect(self._on_af_busy_changed)
        self.status_override.connect(self.lbl_status.setText)
        self.zadig_result.connect(self._on_zadig_result)

        QTimer.singleShot(250, self._start_pipeline)

    def _t(self, key: str, **kwargs) -> str:
        return tr(self._lang, key, **kwargs)

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 14, 16, 12)
        root.setSpacing(12)

        # --- Top toolbar ---
        top_bar = QHBoxLayout()
        top_bar.setSpacing(10)

        self.btn_connect = QPushButton()
        self.btn_connect.setObjectName("primaryBtn")
        self.btn_connect.setMinimumWidth(145)
        self.btn_connect.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.btn_connect.clicked.connect(self._toggle_pipeline)
        top_bar.addWidget(self.btn_connect)

        self.btn_vcam = QPushButton()
        self.btn_vcam.setMinimumWidth(195)
        self.btn_vcam.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.btn_vcam.clicked.connect(self._toggle_vcam)
        top_bar.addWidget(self.btn_vcam)

        top_bar.addSpacing(6)
        self.lbl_mode = QLabel()
        top_bar.addWidget(self.lbl_mode)

        self.combo_mode = QComboBox()
        self.combo_mode.setMinimumWidth(275)
        mode_keys = list(MODE_LABELS.keys())
        for key in mode_keys:
            self.combo_mode.addItem("", userData=key)
        self.combo_mode.setCurrentIndex(mode_keys.index(self._pipeline.settings.mode))
        self.combo_mode.currentIndexChanged.connect(self._on_mode_changed)
        top_bar.addWidget(self.combo_mode, 1)

        self.lbl_output = QLabel()
        top_bar.addWidget(self.lbl_output)

        self.combo_res = QComboBox()
        self.combo_res.setMinimumWidth(205)
        self.combo_res.addItem("", (1280, 720))
        self.combo_res.addItem("", (1920, 1080))
        if self._pipeline.settings.width == 1920:
            self.combo_res.setCurrentIndex(1)
        self.combo_res.currentIndexChanged.connect(self._on_res_changed)
        top_bar.addWidget(self.combo_res)

        self.chk_demo = QCheckBox()
        self.chk_demo.toggled.connect(self._on_demo_toggled)
        top_bar.addWidget(self.chk_demo)

        root.addLayout(top_bar)

        # --- Center content: Video preview + Scrollable right sidebar ---
        body = QHBoxLayout()
        body.setSpacing(14)

        left_col = QVBoxLayout()
        left_col.setSpacing(10)

        self.preview_label = QLabel()
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setFrameShape(QFrame.Shape.Box)
        self.preview_label.setStyleSheet(
            "background-color: #0b0d12; border: 1px solid #262e3d; "
            "border-radius: 10px; color: #8394ad; font-size: 14px;"
        )
        self.preview_label.setMinimumSize(640, 360)
        left_col.addWidget(self.preview_label, 1)

        badges = QHBoxLayout()
        badges.setSpacing(8)
        self.lbl_camera = QLabel()
        self.lbl_camera.setObjectName("badge")
        self.lbl_usb_fps = QLabel()
        self.lbl_usb_fps.setObjectName("badge")
        self.lbl_out_fps = QLabel()
        self.lbl_out_fps.setObjectName("badge")
        self.lbl_vcam_badge = QLabel()
        self.lbl_vcam_badge.setObjectName("badge")

        for lbl in (self.lbl_camera, self.lbl_usb_fps, self.lbl_out_fps, self.lbl_vcam_badge):
            badges.addWidget(lbl)
        badges.addStretch(1)
        left_col.addLayout(badges)

        body.addLayout(left_col, 1)

        # Right: Scrollable sidebar
        sidebar_inner = QWidget()
        right_col = QVBoxLayout(sidebar_inner)
        right_col.setContentsMargins(0, 0, 8, 0)
        right_col.setSpacing(10)

        # 1. Framing & Image
        self.grp_img = QGroupBox()
        img_grid = QGridLayout(self.grp_img)
        img_grid.setHorizontalSpacing(10)
        img_grid.setVerticalSpacing(9)
        img_grid.setColumnStretch(0, 0)
        img_grid.setColumnStretch(1, 1)

        self.chk_mirror = QCheckBox()
        self.chk_mirror.setChecked(self._pipeline.settings.mirror)
        self.chk_mirror.toggled.connect(self._on_mirror_toggled)
        img_grid.addWidget(self.chk_mirror, 0, 0, 1, 2)

        self.chk_crop = QCheckBox()
        self.chk_crop.setChecked(self._pipeline.settings.crop_16_9)
        self.chk_crop.toggled.connect(self._on_crop_toggled)
        img_grid.addWidget(self.chk_crop, 1, 0, 1, 2)

        self.chk_lcd = QCheckBox()
        self.chk_lcd.setChecked(self._pipeline.settings.keep_lcd_on)
        self.chk_lcd.toggled.connect(self._on_lcd_toggled)
        img_grid.addWidget(self.chk_lcd, 2, 0, 1, 2)

        self.lbl_zoom = QLabel()
        self.lbl_zoom.setMinimumWidth(118)
        self.sld_zoom = QSlider(Qt.Orientation.Horizontal)
        self.sld_zoom.setRange(100, 220)
        self.sld_zoom.setValue(100)
        self.sld_zoom.valueChanged.connect(self._on_zoom_changed)
        img_grid.addWidget(self.lbl_zoom, 3, 0)
        img_grid.addWidget(self.sld_zoom, 3, 1)

        self.lbl_bright = QLabel()
        self.lbl_bright.setMinimumWidth(118)
        self.sld_bright = QSlider(Qt.Orientation.Horizontal)
        self.sld_bright.setRange(-40, 40)
        self.sld_bright.setValue(0)
        self.sld_bright.valueChanged.connect(self._on_bright_changed)
        img_grid.addWidget(self.lbl_bright, 4, 0)
        img_grid.addWidget(self.sld_bright, 4, 1)

        self.lbl_contrast = QLabel()
        self.lbl_contrast.setMinimumWidth(118)
        self.sld_contrast = QSlider(Qt.Orientation.Horizontal)
        self.sld_contrast.setRange(70, 140)
        self.sld_contrast.setValue(100)
        self.sld_contrast.valueChanged.connect(self._on_contrast_changed)
        img_grid.addWidget(self.lbl_contrast, 5, 0)
        img_grid.addWidget(self.sld_contrast, 5, 1)

        right_col.addWidget(self.grp_img)

        # 2. Canon EOS Hardware Controls
        self.grp_eos = QGroupBox()
        eos_grid = QGridLayout(self.grp_eos)
        eos_grid.setHorizontalSpacing(10)
        eos_grid.setVerticalSpacing(9)
        eos_grid.setColumnStretch(0, 0)
        eos_grid.setColumnStretch(1, 1)

        self.lbl_mode_dial = QLabel()
        self.lbl_mode_dial.setObjectName("modeDialLabel")
        self.lbl_mode_dial.setWordWrap(True)
        eos_grid.addWidget(self.lbl_mode_dial, 0, 0, 1, 2)

        self.lbl_iso = QLabel()
        eos_grid.addWidget(self.lbl_iso, 1, 0)
        self.combo_iso = QComboBox()
        self.combo_iso.setEnabled(False)
        self.combo_iso.currentIndexChanged.connect(self._on_iso_selected)
        eos_grid.addWidget(self.combo_iso, 1, 1)

        self.lbl_tv = QLabel()
        eos_grid.addWidget(self.lbl_tv, 2, 0)
        self.combo_tv = QComboBox()
        self.combo_tv.setEnabled(False)
        self.combo_tv.currentIndexChanged.connect(self._on_shutter_selected)
        eos_grid.addWidget(self.combo_tv, 2, 1)

        self.lbl_av = QLabel()
        eos_grid.addWidget(self.lbl_av, 3, 0)
        self.combo_av = QComboBox()
        self.combo_av.setEnabled(False)
        self.combo_av.currentIndexChanged.connect(self._on_aperture_selected)
        eos_grid.addWidget(self.combo_av, 3, 1)

        self.lbl_wb = QLabel()
        eos_grid.addWidget(self.lbl_wb, 4, 0)
        self.combo_wb = QComboBox()
        self.combo_wb.setEnabled(False)
        self.combo_wb.currentIndexChanged.connect(self._on_wb_selected)
        eos_grid.addWidget(self.combo_wb, 4, 1)

        self.btn_af = QPushButton()
        self.btn_af.setObjectName("primaryBtn")
        self.btn_af.clicked.connect(self._on_autofocus_clicked)
        eos_grid.addWidget(self.btn_af, 5, 0, 1, 2)

        focus_grid = QGridLayout()
        focus_grid.setSpacing(6)
        self._focus_buttons: list[tuple[QPushButton, str]] = []
        focus_specs = [
            (0, 0, "focus_near_fast", "near", 3),
            (0, 1, "focus_far_fast", "far", 3),
            (1, 0, "focus_near_fine", "near", 1),
            (1, 1, "focus_far_fine", "far", 1),
        ]
        for row_i, col_i, key, direction, step in focus_specs:
            btn = QPushButton()
            btn.setObjectName("focusBtn")
            btn.clicked.connect(
                lambda _=False, d=direction, s=step: self._run_camera_cmd(
                    self._pipeline.camera.drive_focus, d, s
                )
            )
            focus_grid.addWidget(btn, row_i, col_i)
            self._focus_buttons.append((btn, key))
        eos_grid.addLayout(focus_grid, 6, 0, 1, 2)

        right_col.addWidget(self.grp_eos)

        # 3. App Settings & USB Driver
        self.grp_sys = QGroupBox()
        sys_box = QVBoxLayout(self.grp_sys)
        sys_box.setSpacing(8)

        # Language selector with painted UK & Italian flag icons
        lang_row = QHBoxLayout()
        lang_row.setSpacing(10)
        self.lbl_lang = QLabel()
        lang_row.addWidget(self.lbl_lang)
        self.combo_lang = QComboBox()
        self.combo_lang.setIconSize(QSize(24, 16))
        for code, name in SUPPORTED_LANGUAGES:
            self.combo_lang.addItem(create_flag_icon(code, 24, 16), f" {name}", code)
        self.combo_lang.setCurrentIndex(0 if self._lang == "en" else 1)
        self.combo_lang.currentIndexChanged.connect(self._on_language_changed)
        lang_row.addWidget(self.combo_lang, 1)
        sys_box.addLayout(lang_row)

        self.chk_close_to_tray = QCheckBox()
        self.chk_close_to_tray.setChecked(self._minimize_to_tray)
        self.chk_close_to_tray.toggled.connect(self._on_minimize_to_tray_toggled)
        sys_box.addWidget(self.chk_close_to_tray)

        self.btn_diag = QPushButton()
        self.btn_diag.clicked.connect(self._show_diagnostics)
        sys_box.addWidget(self.btn_diag)

        self.btn_zadig = QPushButton()
        self.btn_zadig.clicked.connect(self._launch_zadig_helper)
        sys_box.addWidget(self.btn_zadig)

        extra_row = QHBoxLayout()
        extra_row.setSpacing(6)
        self.btn_guide = QPushButton()
        self.btn_guide.setObjectName("focusBtn")
        self.btn_guide.clicked.connect(self._show_setup_guide)
        extra_row.addWidget(self.btn_guide)

        self.btn_licenses = QPushButton()
        self.btn_licenses.setObjectName("focusBtn")
        self.btn_licenses.clicked.connect(self._show_about_licenses)
        extra_row.addWidget(self.btn_licenses)
        sys_box.addLayout(extra_row)

        self.lbl_driver_tip = QLabel()
        self.lbl_driver_tip.setWordWrap(True)
        self.lbl_driver_tip.setObjectName("statusBarLabel")
        sys_box.addWidget(self.lbl_driver_tip)

        right_col.addWidget(self.grp_sys)
        right_col.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(sidebar_inner)
        scroll.setFixedWidth(370)
        body.addWidget(scroll)

        root.addLayout(body, 1)

        self.lbl_status = QLabel()
        self.lbl_status.setObjectName("statusBarLabel")
        root.addWidget(self.lbl_status)

    def _build_tray(self) -> None:
        self._tray = QSystemTrayIcon(self._icon, self)
        menu = QMenu()
        self.act_show = QAction(self)
        self.act_show.triggered.connect(self._restore_from_tray)
        self.act_vcam = QAction(self)
        self.act_vcam.triggered.connect(self._toggle_vcam)
        self.act_quit = QAction(self)
        self.act_quit.triggered.connect(self._quit_app)
        menu.addAction(self.act_show)
        menu.addAction(self.act_vcam)
        menu.addSeparator()
        menu.addAction(self.act_quit)
        self._tray.setContextMenu(menu)
        self._tray.activated.connect(self._on_tray_activated)
        self._tray.show()

    def _apply_language(self) -> None:
        """Apply current language strings across all visible widgets immediately."""
        self.btn_connect.setText(
            self._t("stop_capture") if self._pipeline.is_running else self._t("start_capture")
        )
        self.btn_vcam.setText(
            self._t("vcam_on") if self._pipeline.is_vcam_enabled else self._t("vcam_off")
        )
        self.lbl_mode.setText(self._t("mode_label"))
        self.lbl_output.setText(self._t("output_label"))
        self.chk_demo.setText(self._t("test_signal"))
        self.chk_demo.setToolTip(self._t("test_signal_tip"))

        with QSignalBlocker(self.combo_mode):
            for idx in range(self.combo_mode.count()):
                key: InterpMode = self.combo_mode.itemData(idx)
                self.combo_mode.setItemText(idx, self._t(MODE_I18N_KEYS[key]))

        with QSignalBlocker(self.combo_res):
            self.combo_res.setItemText(0, self._t("res_720"))
            self.combo_res.setItemText(1, self._t("res_1080"))

        if self._latest_pixmap is None:
            self.preview_label.setText(self._t("waiting_stream"))

        self.grp_img.setTitle(self._t("grp_framing"))
        self.chk_mirror.setText(self._t("mirror"))
        self.chk_crop.setText(self._t("crop_16_9"))
        self.chk_lcd.setText(self._t("keep_lcd"))
        self.chk_lcd.setToolTip(self._t("keep_lcd_tip"))
        self.lbl_zoom.setText(self._t("zoom", value=self.sld_zoom.value() / 100.0))
        self.lbl_bright.setText(self._t("brightness", value=self.sld_bright.value()))
        self.lbl_contrast.setText(self._t("contrast", value=self.sld_contrast.value() / 100.0))

        self.grp_eos.setTitle(self._t("grp_camera"))
        self.lbl_iso.setText(self._t("iso"))
        self.lbl_tv.setText(self._t("shutter"))
        self.lbl_av.setText(self._t("aperture"))
        self.lbl_wb.setText(self._t("wb"))
        self.btn_af.setText(self._t("af_running") if self._af_running else self._t("af_btn"))
        self.btn_af.setToolTip(self._t("af_tip"))
        for btn, key in self._focus_buttons:
            btn.setText(self._t(key))

        self.grp_sys.setTitle(self._t("grp_settings"))
        self.lbl_lang.setText(self._t("language_label"))
        self.chk_close_to_tray.setText(self._t("close_to_tray"))
        self.chk_close_to_tray.setToolTip(self._t("close_to_tray_tip"))
        self.btn_diag.setText(self._t("btn_diag"))
        if self.btn_zadig.isEnabled():
            self.btn_zadig.setText(self._t("btn_zadig"))
        self.btn_guide.setText(self._t("btn_guide"))
        self.btn_licenses.setText(self._t("btn_licenses"))
        self.lbl_driver_tip.setText(self._t("tip_discord"))

        self.act_show.setText(self._t("tray_show"))
        self.act_vcam.setText(self._t("tray_vcam"))
        self.act_quit.setText(self._t("tray_quit"))

        if self._last_telemetry is not None:
            self._last_props_version = -999
            self._update_telemetry(self._last_telemetry)
        else:
            self.lbl_camera.setText(self._t("camera_badge", value=self._t("not_connected")))
            self.lbl_usb_fps.setText(self._t("usb_fps_badge", value=0.0))
            self.lbl_out_fps.setText(self._t("out_fps_badge", value=0.0))
            self.lbl_vcam_badge.setText(self._t("vcam_badge", value=self._t("inactive")))
            self.lbl_status.setText(self._t("ready"))
            self._last_props_version = -999
            self._sync_camera_props(None)

    def _restore_from_tray(self) -> None:
        self.showNormal()
        self.activateWindow()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self._restore_from_tray()

    # --- Dynamic camera property syncing ---

    def _sync_combo(
        self,
        combo: QComboBox,
        choices: list[tuple[int, str]],
        current_code: Optional[int],
        locked_placeholder: str,
    ) -> None:
        with QSignalBlocker(combo):
            combo.clear()
            if not choices:
                combo.addItem(locked_placeholder, None)
                combo.setEnabled(False)
                return

            combo.setEnabled(True)
            selected_idx = 0
            for idx, (code, label) in enumerate(choices):
                combo.addItem(label, code)
                if current_code is not None and code == current_code:
                    selected_idx = idx
            combo.setCurrentIndex(selected_idx)

    def _sync_camera_props(self, props: Optional[CameraPropsState]) -> None:
        if props is None:
            if self._last_props_version != -2:
                self._last_props_version = -2
                self.lbl_mode_dial.setText(self._t("dial_not_connected"))
                for combo in (self.combo_iso, self.combo_tv, self.combo_av, self.combo_wb):
                    self._sync_combo(combo, [], None, self._t("not_connected"))
            return

        if props.version == self._last_props_version:
            return
        self._last_props_version = props.version

        if not props.shutter_choices and not props.aperture_choices:
            dial_hint = self._t("dial_locked_both", mode=props.ae_mode_label)
        elif not props.shutter_choices:
            dial_hint = self._t("dial_av_only", mode=props.ae_mode_label)
        elif not props.aperture_choices:
            dial_hint = self._t("dial_tv_only", mode=props.ae_mode_label)
        else:
            dial_hint = self._t("dial_full_manual", mode=props.ae_mode_label)
        self.lbl_mode_dial.setText(dial_hint)

        self._sync_combo(
            self.combo_iso, props.iso_choices, props.iso_current, self._t("auto_dial_locked")
        )
        self._sync_combo(
            self.combo_tv, props.shutter_choices, props.shutter_current, self._t("auto_set_tv")
        )
        self._sync_combo(
            self.combo_av, props.aperture_choices, props.aperture_current, self._t("auto_set_av")
        )
        self._sync_combo(
            self.combo_wb, props.wb_choices, props.wb_current, self._t("auto_dial_locked")
        )

    # --- Thread-safe UI bridges ---

    def _handle_preview_from_thread(self, bgr: np.ndarray) -> None:
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb.shape
        qimg = QImage(rgb.data, w, h, ch * w, QImage.Format.Format_RGB888).copy()
        self.frame_ready.emit(qimg)

    def _handle_telemetry_from_thread(self, snap: TelemetrySnapshot) -> None:
        self.telemetry_ready.emit(snap)

    @Slot(QImage)
    def _update_preview_image(self, qimg: QImage) -> None:
        self._latest_pixmap = QPixmap.fromImage(qimg)
        scaled = self._latest_pixmap.scaled(
            self.preview_label.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.FastTransformation,
        )
        self.preview_label.setPixmap(scaled)

    @Slot(object)
    def _update_telemetry(self, snap: TelemetrySnapshot) -> None:
        self._last_telemetry = snap
        cam_label = snap.camera_model if snap.connected else self._t("not_connected")
        self.lbl_camera.setText(self._t("camera_badge", value=cam_label))
        self.lbl_usb_fps.setText(self._t("usb_fps_badge", value=snap.usb_fps))
        self.lbl_out_fps.setText(self._t("out_fps_badge", value=snap.output_fps))
        self.lbl_vcam_badge.setText(
            self._t("vcam_badge", value=snap.vcam_device if snap.vcam_active else self._t("inactive"))
        )
        self.lbl_status.setText(snap.status_text)

        self._sync_camera_props(snap.camera_props)

        if snap.vcam_active:
            self.btn_vcam.setText(self._t("vcam_on"))
            self.btn_vcam.setObjectName("vcamOnBtn")
        else:
            self.btn_vcam.setText(self._t("vcam_off"))
            self.btn_vcam.setObjectName("")
        self.btn_vcam.style().unpolish(self.btn_vcam)
        self.btn_vcam.style().polish(self.btn_vcam)

        if snap.driver_hint:
            self.lbl_driver_tip.setText(self._t("tip_winusb"))
            self.lbl_driver_tip.setStyleSheet("color: #f4a261; font-weight: 600;")
        else:
            self.lbl_driver_tip.setText(self._t("tip_discord"))
            self.lbl_driver_tip.setStyleSheet("color: #9baac0;")

    @Slot(bool)
    def _on_af_busy_changed(self, busy: bool) -> None:
        self._af_running = busy
        if busy:
            self.btn_af.setText(self._t("af_running"))
            self.btn_af.setObjectName("dangerBtn")
        else:
            self.btn_af.setText(self._t("af_btn"))
            self.btn_af.setObjectName("primaryBtn")
        self.btn_af.style().unpolish(self.btn_af)
        self.btn_af.style().polish(self.btn_af)

    @Slot(bool, str)
    def _on_zadig_result(self, ok: bool, message: str) -> None:
        self.btn_zadig.setEnabled(True)
        self.btn_zadig.setText(self._t("btn_zadig"))
        if ok:
            QMessageBox.information(self, self._t("zadig_title"), message)
        else:
            QMessageBox.warning(self, self._t("zadig_error_title"), message)

    # --- Controls ---

    def _start_pipeline(self) -> None:
        self._pipeline.start()
        self.btn_connect.setText(self._t("stop_capture"))
        self.btn_connect.setObjectName("dangerBtn")
        self.btn_connect.style().unpolish(self.btn_connect)
        self.btn_connect.style().polish(self.btn_connect)

    def _stop_pipeline(self) -> None:
        self._af_cancel_event.set()
        self._pipeline.stop()
        self.btn_connect.setText(self._t("start_capture"))
        self.btn_connect.setObjectName("primaryBtn")
        self.btn_connect.style().unpolish(self.btn_connect)
        self.btn_connect.style().polish(self.btn_connect)

    def _toggle_pipeline(self) -> None:
        if self._pipeline.is_running:
            self._stop_pipeline()
        else:
            self._start_pipeline()

    def _toggle_vcam(self) -> None:
        if not self._pipeline.is_running:
            self._start_pipeline()
        self._pipeline.set_virtual_camera(not self._pipeline.is_vcam_enabled)

    def _on_language_changed(self, idx: int) -> None:
        lang = str(self.combo_lang.itemData(idx) or "en")
        if lang != self._lang:
            self._lang = lang
            self._qsettings.setValue("language", lang)
            self._apply_language()

    def _on_mode_changed(self, idx: int) -> None:
        mode: InterpMode = self.combo_mode.itemData(idx)
        self._pipeline.set_mode(mode)
        self._qsettings.setValue("mode", mode)

    def _on_res_changed(self, idx: int) -> None:
        w, h = self.combo_res.itemData(idx)
        self._pipeline.settings.width = w
        self._pipeline.settings.height = h
        self._qsettings.setValue("width", w)
        self._qsettings.setValue("height", h)

    def _on_mirror_toggled(self, checked: bool) -> None:
        self._pipeline.settings.mirror = checked
        self._qsettings.setValue("mirror", checked)

    def _on_crop_toggled(self, checked: bool) -> None:
        self._pipeline.settings.crop_16_9 = checked
        self._qsettings.setValue("crop_16_9", checked)

    def _on_demo_toggled(self, checked: bool) -> None:
        self._pipeline.settings.demo_mode = checked

    def _on_lcd_toggled(self, checked: bool) -> None:
        self._pipeline.settings.keep_lcd_on = checked
        self._qsettings.setValue("keep_lcd_on", checked)
        if self._pipeline.camera.is_connected and self._pipeline.camera.is_live_view_active:
            self._run_camera_cmd(self._pipeline.camera.start_live_view, checked)

    def _on_minimize_to_tray_toggled(self, checked: bool) -> None:
        self._minimize_to_tray = checked
        self._qsettings.setValue("minimize_to_tray", checked)

    def _on_zoom_changed(self, val: int) -> None:
        z = val / 100.0
        self._pipeline.settings.zoom = z
        self.lbl_zoom.setText(self._t("zoom", value=z))

    def _on_bright_changed(self, val: int) -> None:
        self._pipeline.settings.brightness = val
        self.lbl_bright.setText(self._t("brightness", value=val))

    def _on_contrast_changed(self, val: int) -> None:
        c = val / 100.0
        self._pipeline.settings.contrast = c
        self.lbl_contrast.setText(self._t("contrast", value=c))

    def _on_iso_selected(self, idx: int) -> None:
        code = self.combo_iso.itemData(idx)
        if code is not None:
            self._run_camera_cmd(self._pipeline.camera.set_iso_code, code)

    def _on_shutter_selected(self, idx: int) -> None:
        code = self.combo_tv.itemData(idx)
        if code is not None:
            self._run_camera_cmd(self._pipeline.camera.set_shutter_code, code)

    def _on_aperture_selected(self, idx: int) -> None:
        code = self.combo_av.itemData(idx)
        if code is not None:
            self._run_camera_cmd(self._pipeline.camera.set_aperture_code, code)

    def _on_wb_selected(self, idx: int) -> None:
        code = self.combo_wb.itemData(idx)
        if code is not None:
            self._run_camera_cmd(self._pipeline.camera.set_white_balance_code, code)

    def _on_autofocus_clicked(self) -> None:
        if self._af_running:
            self._af_cancel_event.set()
            return
        if not self._pipeline.camera.is_connected:
            return

        self._af_cancel_event.clear()
        self.af_busy_changed.emit(True)

        def worker():
            try:
                self._pipeline.camera.trigger_autofocus(
                    duration_s=2.2,
                    cancel_event=self._af_cancel_event,
                )
            except Exception as exc:
                self.status_override.emit(self._t("af_error", error=exc))
            finally:
                self.af_busy_changed.emit(False)

        threading.Thread(target=worker, name="EOS-AF", daemon=True).start()

    def _run_camera_cmd(self, fn, *args) -> None:
        if not self._pipeline.camera.is_connected:
            return

        def worker():
            try:
                fn(*args)
            except Exception as exc:
                self.status_override.emit(self._t("cmd_error", error=exc))

        threading.Thread(target=worker, daemon=True).start()

    def _show_diagnostics(self) -> None:
        report = run_diagnostics()
        QMessageBox.information(
            self, self._t("diag_title"), format_report(report, lang=self._lang)
        )

    def _show_setup_guide(self) -> None:
        dlg = ZadigSetupGuideDialog(
            lang=self._lang,
            icon=self._icon,
            on_launch_zadig=self._launch_zadig_helper,
            parent=self,
        )
        dlg.exec()
        if dlg.chk_dont_show.isChecked():
            self._qsettings.setValue("first_run_guide_done", True)

    def _show_about_licenses(self) -> None:
        dlg = AboutLicensesDialog(
            lang=self._lang,
            project_root=self._project_root,
            icon=self._icon,
            parent=self,
        )
        dlg.exec()

    def _launch_zadig_helper(self) -> None:
        self.btn_zadig.setEnabled(False)
        self.btn_zadig.setText(self._t("btn_zadig_launching"))

        def worker():
            try:
                path = download_and_launch_zadig(self._project_root)
                self.zadig_result.emit(
                    True,
                    self._t("zadig_launched_msg", filename=path.name),
                )
            except Exception as exc:
                self.zadig_result.emit(
                    False,
                    self._t("zadig_error_msg", error=exc),
                )

        threading.Thread(target=worker, name="Zadig-Setup", daemon=True).start()

    def _quit_app(self) -> None:
        self._af_cancel_event.set()
        self._pipeline.stop()
        self._tray.hide()
        QApplication.quit()

    def closeEvent(self, event) -> None:
        if self._minimize_to_tray:
            self.hide()
            self._tray.showMessage(
                __app_name__,
                self._t("tray_minimized_msg"),
                QSystemTrayIcon.MessageIcon.Information,
                2500,
            )
            event.ignore()
            return
        self._af_cancel_event.set()
        self._pipeline.stop()
        self._tray.hide()
        event.accept()


def launch_gui(project_root: Path) -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(__app_name__)
    app.setStyleSheet(DARK_STYLESHEET)

    icon = _create_app_icon()
    settings = QSettings("EOS-Webcam-60", "EOS-Webcam-60")

    # First-run Step 1: Ask the user to pick English or Italian
    saved_lang = settings.value("language", None)
    if saved_lang not in ("en", "it"):
        lang_dlg = LanguagePickerDialog(icon=icon)
        lang_dlg.exec()
        lang = lang_dlg.selected_lang
        settings.setValue("language", lang)
    else:
        lang = str(saved_lang)

    window = MainWindow(project_root=project_root, initial_lang=lang)
    window.show()

    # First-run Step 2: Show the WinUSB / Zadig setup guide in the chosen language
    guide_done = settings.value("first_run_guide_done", False, type=bool)
    if not guide_done:
        QTimer.singleShot(150, window._show_setup_guide)

    return app.exec()
