"""Studio-grade dark bilingual (EN / IT) PySide6 desktop GUI for EOS Webcam 60."""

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
from .i18n import (
    SUPPORTED_LANGUAGES,
    create_dot_icon,
    create_flag_icon,
    create_gear_icon,
    tr,
)
from .interpolator import MODE_LABELS, InterpMode
from .pipeline import CapturePipeline, PipelineSettings, TelemetrySnapshot
from .zadig_helper import download_and_launch_zadig

STUDIO_STYLESHEET = """
QMainWindow, QDialog {
    background-color: #0c0e13;
    color: #e6ecf5;
    font-family: "Segoe UI", sans-serif;
    font-size: 13px;
}
QWidget {
    background-color: transparent;
    color: #e6ecf5;
    font-family: "Segoe UI", sans-serif;
    font-size: 13px;
}
QScrollArea {
    border: none;
    background-color: transparent;
}
QScrollBar:vertical {
    background: #0f1219;
    width: 6px;
    border-radius: 3px;
}
QScrollBar::handle:vertical {
    background: #2b3345;
    min-height: 28px;
    border-radius: 3px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

/* Top Studio Header */
QFrame#headerBar {
    background-color: #11141c;
    border-bottom: 1px solid #1f2533;
}
QLabel#brandTitle {
    font-size: 15px;
    font-weight: 700;
    color: #f3f6fb;
    letter-spacing: 0.2px;
}
QLabel#headerCameraPill {
    background-color: #181d28;
    border: 1px solid #262e40;
    border-radius: 11px;
    padding: 3px 10px;
    font-size: 12px;
    font-weight: 600;
    color: #9fb0c9;
}
QLabel#headerLabel {
    color: #7d8ba3;
    font-size: 12px;
    font-weight: 600;
}

/* Studio Cards */
QFrame#studioCard {
    background-color: #141821;
    border: 1px solid #222938;
    border-radius: 12px;
}
QLabel#cardTitle {
    color: #7c8ba4;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.9px;
}
QLabel#fieldLabel {
    color: #92a1b8;
    font-size: 12px;
    font-weight: 600;
}
QLabel#sliderValue {
    color: #dce5f2;
    font-size: 12px;
    font-weight: 700;
}

/* Telemetry Footer */
QFrame#telemetryBar {
    background-color: #131720;
    border: 1px solid #202736;
    border-radius: 10px;
}
QLabel#teleCaption {
    color: #6f7e96;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.8px;
}
QLabel#teleValue {
    color: #e6ecf5;
    font-size: 13px;
    font-weight: 700;
}
QLabel#teleValueAccent {
    color: #38bdf8;
    font-size: 13px;
    font-weight: 700;
}
QLabel#teleValueLive {
    color: #10b981;
    font-size: 13px;
    font-weight: 700;
}
QFrame#vSep {
    background-color: #232b3b;
    max-width: 1px;
    min-width: 1px;
}
QLabel#statusPillLive {
    background-color: rgba(16, 185, 129, 0.16);
    border: 1px solid rgba(16, 185, 129, 0.45);
    border-radius: 10px;
    padding: 3px 10px;
    color: #34d399;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.6px;
}
QLabel#statusPillStandby {
    background-color: rgba(245, 158, 11, 0.14);
    border: 1px solid rgba(245, 158, 11, 0.4);
    border-radius: 10px;
    padding: 3px 10px;
    color: #fbbf24;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.6px;
}
QLabel#statusPillStopped {
    background-color: rgba(100, 116, 139, 0.16);
    border: 1px solid rgba(100, 116, 139, 0.35);
    border-radius: 10px;
    padding: 3px 10px;
    color: #94a3b8;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.6px;
}

/* Inline WinUSB Warning Banner */
QFrame#warningBanner {
    background-color: rgba(245, 158, 11, 0.12);
    border: 1px solid rgba(245, 158, 11, 0.4);
    border-radius: 10px;
}
QLabel#warningText {
    color: #fcd34d;
    font-weight: 600;
    font-size: 12px;
}

/* Mode Dial Pill */
QLabel#modeDialNormal {
    background-color: #10141d;
    border: 1px solid #263147;
    border-radius: 7px;
    padding: 6px 10px;
    color: #93c5fd;
    font-size: 12px;
    font-weight: 600;
}
QLabel#modeDialLocked {
    background-color: rgba(245, 158, 11, 0.09);
    border: 1px solid rgba(245, 158, 11, 0.35);
    border-radius: 7px;
    padding: 6px 10px;
    color: #fcd34d;
    font-size: 12px;
    font-weight: 600;
}

/* Buttons */
QPushButton {
    background-color: #1d2330;
    border: 1px solid #2e374a;
    border-radius: 8px;
    padding: 7px 13px;
    min-height: 20px;
    font-weight: 600;
    color: #e6ecf5;
}
QPushButton:hover {
    background-color: #262e3f;
    border-color: #414e68;
}
QPushButton:pressed {
    background-color: #171c27;
}
QPushButton:disabled {
    background-color: #161a23;
    border-color: #222836;
    color: #5e6b82;
}
QPushButton#primaryBtn {
    background-color: #2563eb;
    border: 1px solid #3b82f6;
    color: #ffffff;
}
QPushButton#primaryBtn:hover {
    background-color: #3b82f6;
}
QPushButton#dangerBtn {
    background-color: #be123c;
    border: 1px solid #e11d48;
    color: #ffffff;
}
QPushButton#dangerBtn:hover {
    background-color: #e11d48;
}
QPushButton#vcamOnBtn {
    background-color: #059669;
    border: 1px solid #10b981;
    color: #ffffff;
}
QPushButton#vcamOnBtn:hover {
    background-color: #10b981;
}
QPushButton#ghostBtn {
    background-color: transparent;
    border: 1px solid transparent;
    padding: 3px 8px;
    min-height: 16px;
    font-size: 11px;
    color: #7d8da6;
}
QPushButton#ghostBtn:hover {
    background-color: #1f2636;
    border-color: #2f394e;
    color: #dce5f2;
}
QPushButton#togglePill {
    background-color: #1a202c;
    border: 1px solid #2a3345;
    border-radius: 7px;
    padding: 6px 8px;
    font-size: 12px;
    font-weight: 600;
    color: #93a3bc;
}
QPushButton#togglePill:hover {
    border-color: #3e4b66;
    color: #dce5f2;
}
QPushButton#togglePill:checked {
    background-color: rgba(59, 130, 246, 0.18);
    border: 1px solid #3b82f6;
    color: #e8f1ff;
}
QPushButton#focusBtn {
    background-color: #1a202c;
    border: 1px solid #2b3447;
    border-radius: 7px;
    padding: 7px 6px;
    font-size: 12px;
    font-weight: 600;
}
QPushButton#focusBtn:hover {
    background-color: #242c3d;
    border-color: #414f6b;
}
QPushButton#langChoiceBtn {
    padding: 16px 24px;
    font-size: 15px;
    min-width: 175px;
    border-radius: 10px;
}

/* Combos */
QComboBox {
    background-color: #1a202c;
    border: 1px solid #2c3548;
    border-radius: 7px;
    padding: 6px 10px;
    min-height: 20px;
    color: #e6ecf5;
}
QComboBox:hover {
    border-color: #43516e;
}
QComboBox:disabled {
    background-color: #12161f;
    border-color: #1f2533;
    color: #606d84;
}
QComboBox::drop-down {
    border: none;
    width: 22px;
}
QComboBox QAbstractItemView {
    background-color: #171c27;
    border: 1px solid #323c52;
    selection-background-color: #2563eb;
    padding: 4px;
    outline: none;
}

/* Checkboxes (used inside dialogs) */
QCheckBox {
    spacing: 8px;
    padding: 3px 0;
    color: #dce4f0;
}

/* Studio Sliders */
QSlider::groove:horizontal {
    height: 5px;
    background: #232b3b;
    border-radius: 2px;
}
QSlider::sub-page:horizontal {
    background: #3b82f6;
    height: 5px;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    background: #f1f5f9;
    border: 2px solid #3b82f6;
    width: 12px;
    height: 12px;
    margin: -5px 0;
    border-radius: 8px;
}
QSlider::handle:horizontal:hover {
    background: #ffffff;
    border-color: #60a5fa;
}

QTextBrowser {
    background-color: #141821;
    border: 1px solid #232a38;
    border-radius: 8px;
    padding: 12px;
    color: #dce4f0;
}
QLabel#mutedNote {
    color: #7d8ba3;
    font-size: 12px;
}
"""

MODE_I18N_KEYS: dict[InterpMode, str] = {
    "eco": "mode_eco",
    "blend": "mode_blend",
    "optical_flow": "mode_optical_flow",
    "ai_directml": "mode_ai_directml",
}


def _create_app_icon(size: int = 64) -> QIcon:
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pad = max(2, size // 16)
    rad = max(6, size // 4)
    p.setBrush(QColor("#2563eb"))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(pad, pad, size - 2 * pad, size - 2 * pad, rad, rad)
    p.setBrush(QColor("#0c0e13"))
    p.drawEllipse(size // 4, size // 4, size // 2, size // 2)
    p.setBrush(QColor("#38bdf8"))
    p.drawEllipse(int(size * 0.37), int(size * 0.37), int(size * 0.26), int(size * 0.26))
    p.end()
    return QIcon(pix)


def _find_bundled_doc(project_root: Path, filename: str) -> Optional[Path]:
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidate = Path(meipass) / filename
        if candidate.exists():
            return candidate
    candidate = project_root / filename
    if candidate.exists():
        return candidate
    return None


def _make_card(title_text: str = "") -> tuple[QFrame, QVBoxLayout, QLabel]:
    card = QFrame()
    card.setObjectName("studioCard")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(14, 13, 14, 14)
    layout.setSpacing(10)
    lbl = QLabel(title_text)
    lbl.setObjectName("cardTitle")
    return card, layout, lbl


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
        btn_zadig.clicked.connect(self._on_launch_zadig)
        btn_row.addWidget(btn_zadig)

        btn_continue = QPushButton(tr(lang, "guide_btn_continue"))
        btn_continue.clicked.connect(self.accept)
        btn_row.addWidget(btn_continue)

        layout.addLayout(btn_row)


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


class SettingsDialog(QDialog):
    """Dedicated App Settings, USB Driver, Diagnostics, and Licenses dialog."""

    def __init__(self, main_win: "MainWindow") -> None:
        super().__init__(main_win)
        self._main = main_win
        self.setWindowIcon(main_win._icon)
        self.setModal(True)
        self.setFixedWidth(520)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 16)
        root.setSpacing(12)

        # Card 1 — General
        card_gen, gen_lay, self.lbl_sec_gen = _make_card()
        gen_lay.addWidget(self.lbl_sec_gen)

        lang_row = QHBoxLayout()
        lang_row.setSpacing(10)
        self.lbl_lang = QLabel()
        self.lbl_lang.setObjectName("fieldLabel")
        lang_row.addWidget(self.lbl_lang)
        self.combo_lang = QComboBox()
        self.combo_lang.setIconSize(QSize(24, 16))
        self.combo_lang.setMinimumWidth(180)
        for code, name in SUPPORTED_LANGUAGES:
            self.combo_lang.addItem(create_flag_icon(code, 24, 16), f" {name}", code)
        self.combo_lang.setCurrentIndex(0 if main_win._lang == "en" else 1)
        self.combo_lang.currentIndexChanged.connect(self._on_lang_changed)
        lang_row.addWidget(self.combo_lang)
        gen_lay.addLayout(lang_row)

        self.chk_tray = QCheckBox()
        self.chk_tray.setChecked(main_win._minimize_to_tray)
        self.chk_tray.toggled.connect(main_win._on_minimize_to_tray_toggled)
        gen_lay.addWidget(self.chk_tray)

        self.chk_demo = QCheckBox()
        self.chk_demo.setChecked(main_win._pipeline.settings.demo_mode)
        self.chk_demo.toggled.connect(main_win._on_demo_toggled)
        gen_lay.addWidget(self.chk_demo)

        root.addWidget(card_gen)

        # Card 2 — USB Driver & Diagnostics
        card_usb, usb_lay, self.lbl_sec_usb = _make_card()
        usb_lay.addWidget(self.lbl_sec_usb)

        self.btn_diag = QPushButton()
        self.btn_diag.clicked.connect(main_win._show_diagnostics)
        usb_lay.addWidget(self.btn_diag)

        usb_row = QHBoxLayout()
        usb_row.setSpacing(8)
        self.btn_zadig = QPushButton()
        self.btn_zadig.setObjectName("primaryBtn")
        self.btn_zadig.clicked.connect(main_win._launch_zadig_helper)
        usb_row.addWidget(self.btn_zadig)

        self.btn_guide = QPushButton()
        self.btn_guide.clicked.connect(main_win._show_setup_guide)
        usb_row.addWidget(self.btn_guide)
        usb_lay.addLayout(usb_row)

        root.addWidget(card_usb)

        # Card 3 — About & Legal
        card_about, about_lay, self.lbl_sec_about = _make_card()
        about_lay.addWidget(self.lbl_sec_about)

        about_row = QHBoxLayout()
        about_row.setSpacing(10)
        self.lbl_version = QLabel(f"{__app_name__} v{__version__}  ·  GPL-3.0-or-later")
        self.lbl_version.setObjectName("fieldLabel")
        about_row.addWidget(self.lbl_version, 1)

        self.btn_licenses = QPushButton()
        self.btn_licenses.clicked.connect(main_win._show_about_licenses)
        about_row.addWidget(self.btn_licenses)
        about_lay.addLayout(about_row)

        self.lbl_tip = QLabel()
        self.lbl_tip.setObjectName("mutedNote")
        self.lbl_tip.setWordWrap(True)
        about_lay.addWidget(self.lbl_tip)

        root.addWidget(card_about)

        # Footer Done button
        footer = QHBoxLayout()
        footer.addStretch(1)
        self.btn_close = QPushButton()
        self.btn_close.setMinimumWidth(110)
        self.btn_close.clicked.connect(self.accept)
        footer.addWidget(self.btn_close)
        root.addLayout(footer)

        self.retranslate()

    def _on_lang_changed(self, idx: int) -> None:
        lang = str(self.combo_lang.itemData(idx) or "en")
        self._main.set_language(lang)
        self.retranslate()

    def retranslate(self) -> None:
        t = self._main._t
        self.setWindowTitle(t("settings_title"))
        self.lbl_sec_gen.setText(t("sec_general").upper())
        self.lbl_lang.setText(t("language_label"))
        self.chk_tray.setText(t("close_to_tray"))
        self.chk_tray.setToolTip(t("close_to_tray_tip"))
        self.chk_demo.setText(t("test_signal"))
        self.chk_demo.setToolTip(t("test_signal_tip"))

        self.lbl_sec_usb.setText(t("sec_usb").upper())
        self.btn_diag.setText(t("btn_diag"))
        self.btn_zadig.setText(t("btn_zadig"))
        self.btn_guide.setText(t("btn_guide"))

        self.lbl_sec_about.setText(t("sec_about").upper())
        self.btn_licenses.setText(t("btn_licenses"))
        self.lbl_tip.setText(t("tip_discord"))
        self.btn_close.setText(t("btn_close"))


class MainWindow(QMainWindow):
    """Main studio desktop window for EOS Webcam 60."""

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
        self._icon = _create_app_icon(64)
        self._dot_green = create_dot_icon("#34d399", 10)
        self._dot_gray = create_dot_icon("#64748b", 10)

        self.setWindowTitle(f"{__app_name__} v{__version__}")
        self.setWindowIcon(self._icon)
        self.resize(1300, 770)
        self.setMinimumSize(1020, 620)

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
        self.status_override.connect(self.lbl_status_msg.setText)
        self.zadig_result.connect(self._on_zadig_result)

        QTimer.singleShot(250, self._start_pipeline)

    def _t(self, key: str, **kwargs) -> str:
        return tr(self._lang, key, **kwargs)

    def set_language(self, lang: str) -> None:
        if lang in ("en", "it") and lang != self._lang:
            self._lang = lang
            self._qsettings.setValue("language", lang)
            self._apply_language()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # === 1. TOP STUDIO HEADER BAR ===
        header = QFrame()
        header.setObjectName("headerBar")
        header.setFixedHeight(58)
        h_lay = QHBoxLayout(header)
        h_lay.setContentsMargins(16, 8, 16, 8)
        h_lay.setSpacing(10)

        # Brand icon + title + connected camera pill
        logo_lbl = QLabel()
        logo_lbl.setPixmap(self._icon.pixmap(26, 26))
        h_lay.addWidget(logo_lbl)

        brand = QLabel(__app_name__)
        brand.setObjectName("brandTitle")
        h_lay.addWidget(brand)

        self.lbl_header_cam = QLabel()
        self.lbl_header_cam.setObjectName("headerCameraPill")
        h_lay.addWidget(self.lbl_header_cam)

        h_lay.addStretch(1)

        # Engine & Resolution selectors
        self.lbl_mode = QLabel()
        self.lbl_mode.setObjectName("headerLabel")
        h_lay.addWidget(self.lbl_mode)

        self.combo_mode = QComboBox()
        self.combo_mode.setMinimumWidth(215)
        mode_keys = list(MODE_LABELS.keys())
        for key in mode_keys:
            self.combo_mode.addItem("", userData=key)
        self.combo_mode.setCurrentIndex(mode_keys.index(self._pipeline.settings.mode))
        self.combo_mode.currentIndexChanged.connect(self._on_mode_changed)
        h_lay.addWidget(self.combo_mode)

        self.lbl_output = QLabel()
        self.lbl_output.setObjectName("headerLabel")
        h_lay.addWidget(self.lbl_output)

        self.combo_res = QComboBox()
        self.combo_res.setMinimumWidth(145)
        self.combo_res.addItem("", (1280, 720))
        self.combo_res.addItem("", (1920, 1080))
        if self._pipeline.settings.width == 1920:
            self.combo_res.setCurrentIndex(1)
        self.combo_res.currentIndexChanged.connect(self._on_res_changed)
        h_lay.addWidget(self.combo_res)

        sep = QFrame()
        sep.setObjectName("vSep")
        sep.setFixedHeight(26)
        h_lay.addWidget(sep)

        # Primary studio action buttons
        self.btn_vcam = QPushButton()
        self.btn_vcam.setIcon(self._dot_gray)
        self.btn_vcam.setIconSize(QSize(10, 10))
        self.btn_vcam.setMinimumWidth(148)
        self.btn_vcam.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.btn_vcam.clicked.connect(self._toggle_vcam)
        h_lay.addWidget(self.btn_vcam)

        self.btn_connect = QPushButton()
        self.btn_connect.setObjectName("primaryBtn")
        self.btn_connect.setMinimumWidth(88)
        self.btn_connect.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.btn_connect.clicked.connect(self._toggle_pipeline)
        h_lay.addWidget(self.btn_connect)

        # Separate Settings button (replaces the cluttered 3rd sidebar card)
        self.btn_settings = QPushButton()
        self.btn_settings.setIcon(create_gear_icon(16))
        self.btn_settings.setIconSize(QSize(16, 16))
        self.btn_settings.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.btn_settings.clicked.connect(self._open_settings_dialog)
        h_lay.addWidget(self.btn_settings)

        root.addWidget(header)

        # === 2. MAIN WORKSPACE (Cinema Preview + Streamlined 2-Card Inspector) ===
        workspace = QWidget()
        body = QHBoxLayout(workspace)
        body.setContentsMargins(16, 14, 16, 14)
        body.setSpacing(14)

        # --- Left: Cinema Preview Stage + Docked Telemetry Footer ---
        left_col = QVBoxLayout()
        left_col.setSpacing(10)

        # Conditional WinUSB warning banner (hidden unless needed)
        self.warning_banner = QFrame()
        self.warning_banner.setObjectName("warningBanner")
        wb_lay = QHBoxLayout(self.warning_banner)
        wb_lay.setContentsMargins(14, 8, 12, 8)
        self.lbl_warn_text = QLabel()
        self.lbl_warn_text.setObjectName("warningText")
        wb_lay.addWidget(self.lbl_warn_text, 1)
        self.btn_warn_zadig = QPushButton()
        self.btn_warn_zadig.setObjectName("primaryBtn")
        self.btn_warn_zadig.clicked.connect(self._launch_zadig_helper)
        wb_lay.addWidget(self.btn_warn_zadig)
        self.warning_banner.setVisible(False)
        left_col.addWidget(self.warning_banner)

        # Rounded 16:9 Cinema Stage
        self.preview_label = QLabel()
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setStyleSheet(
            "background-color: #080a0f; border: 1px solid #1e2432; "
            "border-radius: 12px; color: #71819c; font-size: 14px; font-weight: 500;"
        )
        self.preview_label.setMinimumSize(620, 350)
        left_col.addWidget(self.preview_label, 1)

        # Studio Telemetry Footer
        tele = QFrame()
        tele.setObjectName("telemetryBar")
        tele.setFixedHeight(54)
        t_lay = QHBoxLayout(tele)
        t_lay.setContentsMargins(14, 6, 14, 6)
        t_lay.setSpacing(14)

        self.lbl_status_pill = QLabel()
        self.lbl_status_pill.setObjectName("statusPillStandby")
        t_lay.addWidget(self.lbl_status_pill)

        def _add_metric(value_obj_name: str = "teleValue"):
            col = QVBoxLayout()
            col.setSpacing(1)
            cap = QLabel()
            cap.setObjectName("teleCaption")
            val = QLabel("—")
            val.setObjectName(value_obj_name)
            col.addWidget(cap)
            col.addWidget(val)
            t_lay.addLayout(col)
            return cap, val

        def _add_sep():
            s = QFrame()
            s.setObjectName("vSep")
            s.setFixedHeight(28)
            t_lay.addWidget(s)

        _add_sep()
        self.lbl_cap_usb, self.lbl_val_usb = _add_metric("teleValue")
        _add_sep()
        self.lbl_cap_out, self.lbl_val_out = _add_metric("teleValueAccent")
        _add_sep()
        self.lbl_cap_vcam, self.lbl_val_vcam = _add_metric("teleValue")

        t_lay.addStretch(1)

        self.lbl_status_msg = QLabel()
        self.lbl_status_msg.setObjectName("mutedNote")
        t_lay.addWidget(self.lbl_status_msg)

        left_col.addWidget(tele)
        body.addLayout(left_col, 1)

        # --- Right: Clean 2-Card Inspector (ONLY Framing & Camera Controls) ---
        inspector_inner = QWidget()
        right_col = QVBoxLayout(inspector_inner)
        right_col.setContentsMargins(0, 0, 4, 0)
        right_col.setSpacing(12)

        # CARD 1: FRAMING & IMAGE
        card_img, img_lay, self.lbl_card_img = _make_card()
        img_hdr = QHBoxLayout()
        img_hdr.addWidget(self.lbl_card_img)
        img_hdr.addStretch(1)
        self.btn_reset_img = QPushButton()
        self.btn_reset_img.setObjectName("ghostBtn")
        self.btn_reset_img.clicked.connect(self._reset_framing)
        img_hdr.addWidget(self.btn_reset_img)
        img_lay.addLayout(img_hdr)

        # Tactile toggle pills row
        pill_row = QHBoxLayout()
        pill_row.setSpacing(6)
        self.btn_mirror = QPushButton()
        self.btn_mirror.setObjectName("togglePill")
        self.btn_mirror.setCheckable(True)
        self.btn_mirror.setChecked(self._pipeline.settings.mirror)
        self.btn_mirror.toggled.connect(self._on_mirror_toggled)
        pill_row.addWidget(self.btn_mirror)

        self.btn_crop = QPushButton()
        self.btn_crop.setObjectName("togglePill")
        self.btn_crop.setCheckable(True)
        self.btn_crop.setChecked(self._pipeline.settings.crop_16_9)
        self.btn_crop.toggled.connect(self._on_crop_toggled)
        pill_row.addWidget(self.btn_crop)

        self.btn_lcd = QPushButton()
        self.btn_lcd.setObjectName("togglePill")
        self.btn_lcd.setCheckable(True)
        self.btn_lcd.setChecked(self._pipeline.settings.keep_lcd_on)
        self.btn_lcd.toggled.connect(self._on_lcd_toggled)
        pill_row.addWidget(self.btn_lcd)
        img_lay.addLayout(pill_row)

        # Clean studio sliders (label + right value readout, full-width slider underneath)
        def _add_slider_block(min_v: int, max_v: int, init_v: int, slot):
            block = QVBoxLayout()
            block.setSpacing(5)
            row = QHBoxLayout()
            lbl = QLabel()
            lbl.setObjectName("fieldLabel")
            val_lbl = QLabel()
            val_lbl.setObjectName("sliderValue")
            row.addWidget(lbl)
            row.addStretch(1)
            row.addWidget(val_lbl)
            block.addLayout(row)
            sld = QSlider(Qt.Orientation.Horizontal)
            sld.setRange(min_v, max_v)
            sld.setValue(init_v)
            sld.valueChanged.connect(slot)
            block.addWidget(sld)
            img_lay.addLayout(block)
            return lbl, val_lbl, sld

        self.lbl_zoom_cap, self.lbl_zoom_val, self.sld_zoom = _add_slider_block(
            100, 220, 100, self._on_zoom_changed
        )
        self.lbl_bright_cap, self.lbl_bright_val, self.sld_bright = _add_slider_block(
            -40, 40, 0, self._on_bright_changed
        )
        self.lbl_contrast_cap, self.lbl_contrast_val, self.sld_contrast = _add_slider_block(
            70, 140, 100, self._on_contrast_changed
        )

        right_col.addWidget(card_img)

        # CARD 2: CANON EOS CONTROLS
        card_eos, eos_lay, self.lbl_card_eos = _make_card()
        eos_lay.addWidget(self.lbl_card_eos)

        self.lbl_mode_dial = QLabel()
        self.lbl_mode_dial.setObjectName("modeDialNormal")
        self.lbl_mode_dial.setWordWrap(True)
        eos_lay.addWidget(self.lbl_mode_dial)

        # 2x2 Exposure Grid (Elgato / Camo style: compact caption above combo)
        exp_grid = QGridLayout()
        exp_grid.setHorizontalSpacing(8)
        exp_grid.setVerticalSpacing(10)

        def _add_combo_cell(row_i: int, col_i: int, slot):
            box = QVBoxLayout()
            box.setSpacing(4)
            lbl = QLabel()
            lbl.setObjectName("fieldLabel")
            cmb = QComboBox()
            cmb.setEnabled(False)
            cmb.currentIndexChanged.connect(slot)
            box.addWidget(lbl)
            box.addWidget(cmb)
            exp_grid.addLayout(box, row_i, col_i)
            return lbl, cmb

        self.lbl_iso, self.combo_iso = _add_combo_cell(0, 0, self._on_iso_selected)
        self.lbl_tv, self.combo_tv = _add_combo_cell(0, 1, self._on_shutter_selected)
        self.lbl_av, self.combo_av = _add_combo_cell(1, 0, self._on_aperture_selected)
        self.lbl_wb, self.combo_wb = _add_combo_cell(1, 1, self._on_wb_selected)
        eos_lay.addLayout(exp_grid)

        # Autofocus primary CTA
        self.btn_af = QPushButton()
        self.btn_af.setObjectName("primaryBtn")
        self.btn_af.clicked.connect(self._on_autofocus_clicked)
        eos_lay.addWidget(self.btn_af)

        # Manual Focus 2x2 tactile deck
        self.lbl_manual_focus = QLabel()
        self.lbl_manual_focus.setObjectName("fieldLabel")
        eos_lay.addWidget(self.lbl_manual_focus)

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
        eos_lay.addLayout(focus_grid)

        right_col.addWidget(card_eos)
        right_col.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(inspector_inner)
        scroll.setFixedWidth(345)
        body.addWidget(scroll)

        root.addWidget(workspace, 1)

    def _build_tray(self) -> None:
        self._tray = QSystemTrayIcon(self._icon, self)
        menu = QMenu()
        self.act_show = QAction(self)
        self.act_show.triggered.connect(self._restore_from_tray)
        self.act_vcam = QAction(self)
        self.act_vcam.triggered.connect(self._toggle_vcam)
        self.act_settings = QAction(self)
        self.act_settings.triggered.connect(self._open_settings_dialog)
        self.act_quit = QAction(self)
        self.act_quit.triggered.connect(self._quit_app)
        menu.addAction(self.act_show)
        menu.addAction(self.act_vcam)
        menu.addAction(self.act_settings)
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
        self.btn_settings.setText(f" {self._t('settings_btn')}")
        self.btn_settings.setToolTip(self._t("settings_tip"))

        with QSignalBlocker(self.combo_mode):
            for idx in range(self.combo_mode.count()):
                key: InterpMode = self.combo_mode.itemData(idx)
                self.combo_mode.setItemText(idx, self._t(MODE_I18N_KEYS[key]))

        with QSignalBlocker(self.combo_res):
            self.combo_res.setItemText(0, self._t("res_720"))
            self.combo_res.setItemText(1, self._t("res_1080"))

        self.lbl_warn_text.setText(self._t("banner_winusb"))
        self.btn_warn_zadig.setText(self._t("banner_winusb_btn"))

        if self._latest_pixmap is None:
            self.preview_label.setText(self._t("waiting_stream"))

        self.lbl_cap_usb.setText(self._t("usb_fps_label"))
        self.lbl_cap_out.setText(self._t("out_fps_label"))
        self.lbl_cap_vcam.setText(self._t("vcam_label"))

        # Card 1 — Framing
        self.lbl_card_img.setText(self._t("grp_framing"))
        self.btn_reset_img.setText(f"↺ {self._t('btn_reset_img')}")
        self.btn_reset_img.setToolTip(self._t("btn_reset_img_tip"))
        self.btn_mirror.setText(self._t("mirror"))
        self.btn_crop.setText(self._t("crop_16_9"))
        self.btn_lcd.setText(self._t("keep_lcd"))
        self.btn_lcd.setToolTip(self._t("keep_lcd_tip"))
        self.lbl_zoom_cap.setText(self._t("zoom_label"))
        self.lbl_zoom_val.setText(f"{self.sld_zoom.value() / 100.0:.2f}×")
        self.lbl_bright_cap.setText(self._t("brightness_label"))
        self.lbl_bright_val.setText(f"{self.sld_bright.value():+d}")
        self.lbl_contrast_cap.setText(self._t("contrast_label"))
        self.lbl_contrast_val.setText(f"{self.sld_contrast.value() / 100.0:.2f}")

        # Card 2 — Camera
        self.lbl_card_eos.setText(self._t("grp_camera"))
        self.lbl_iso.setText(self._t("iso"))
        self.lbl_tv.setText(self._t("shutter"))
        self.lbl_av.setText(self._t("aperture"))
        self.lbl_wb.setText(self._t("wb"))
        self.btn_af.setText(self._t("af_running") if self._af_running else self._t("af_btn"))
        self.btn_af.setToolTip(self._t("af_tip"))
        self.lbl_manual_focus.setText(self._t("manual_focus_label"))
        for btn, key in self._focus_buttons:
            btn.setText(self._t(key))

        # Tray
        self.act_show.setText(self._t("tray_show"))
        self.act_vcam.setText(self._t("tray_vcam"))
        self.act_settings.setText(self._t("tray_settings"))
        self.act_quit.setText(self._t("tray_quit"))

        if self._last_telemetry is not None:
            self._last_props_version = -999
            self._update_telemetry(self._last_telemetry)
        else:
            self.lbl_header_cam.setText(self._t("not_connected"))
            self.lbl_status_pill.setText(self._t("standby_pill"))
            self.lbl_val_usb.setText("0.0 fps")
            self.lbl_val_out.setText("0.0 fps")
            self.lbl_val_vcam.setText(self._t("inactive"))
            self.lbl_status_msg.setText(self._t("ready"))
            self._last_props_version = -999
            self._sync_camera_props(None)

    def _restore_from_tray(self) -> None:
        self.showNormal()
        self.activateWindow()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self._restore_from_tray()

    def _open_settings_dialog(self) -> None:
        dlg = SettingsDialog(self)
        dlg.exec()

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
                self.lbl_mode_dial.setObjectName("modeDialNormal")
                self.lbl_mode_dial.style().unpolish(self.lbl_mode_dial)
                self.lbl_mode_dial.style().polish(self.lbl_mode_dial)
                for combo in (self.combo_iso, self.combo_tv, self.combo_av, self.combo_wb):
                    self._sync_combo(combo, [], None, "—")
            return

        if props.version == self._last_props_version:
            return
        self._last_props_version = props.version

        locked_both = not props.shutter_choices and not props.aperture_choices
        if locked_both:
            dial_hint = self._t("dial_locked_both", mode=props.ae_mode_label)
        elif not props.shutter_choices:
            dial_hint = self._t("dial_av_only", mode=props.ae_mode_label)
        elif not props.aperture_choices:
            dial_hint = self._t("dial_tv_only", mode=props.ae_mode_label)
        else:
            dial_hint = self._t("dial_full_manual", mode=props.ae_mode_label)

        self.lbl_mode_dial.setText(dial_hint)
        self.lbl_mode_dial.setObjectName("modeDialLocked" if locked_both else "modeDialNormal")
        self.lbl_mode_dial.style().unpolish(self.lbl_mode_dial)
        self.lbl_mode_dial.style().polish(self.lbl_mode_dial)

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
        self.lbl_header_cam.setText(self._t("camera_badge", value=cam_label))

        self.lbl_val_usb.setText(f"{snap.usb_fps:.1f} fps")
        self.lbl_val_out.setText(f"{snap.output_fps:.1f} fps")
        self.lbl_val_vcam.setText(
            snap.vcam_device if snap.vcam_active else self._t("inactive")
        )
        self.lbl_val_vcam.setObjectName("teleValueLive" if snap.vcam_active else "teleValue")
        self.lbl_val_vcam.style().unpolish(self.lbl_val_vcam)
        self.lbl_val_vcam.style().polish(self.lbl_val_vcam)

        if not self._pipeline.is_running:
            self.lbl_status_pill.setText(self._t("stopped_pill"))
            self.lbl_status_pill.setObjectName("statusPillStopped")
        elif snap.connected and snap.usb_fps > 0.5:
            self.lbl_status_pill.setText(self._t("live_pill"))
            self.lbl_status_pill.setObjectName("statusPillLive")
        else:
            self.lbl_status_pill.setText(self._t("standby_pill"))
            self.lbl_status_pill.setObjectName("statusPillStandby")
        self.lbl_status_pill.style().unpolish(self.lbl_status_pill)
        self.lbl_status_pill.style().polish(self.lbl_status_pill)

        # Compact status message
        msg = snap.status_text
        if len(msg) > 58:
            msg = msg[:55] + "..."
        self.lbl_status_msg.setText(msg)

        self.warning_banner.setVisible(snap.driver_hint)
        self._sync_camera_props(snap.camera_props)

        if snap.vcam_active:
            self.btn_vcam.setText(self._t("vcam_on"))
            self.btn_vcam.setIcon(self._dot_green)
            self.btn_vcam.setObjectName("vcamOnBtn")
        else:
            self.btn_vcam.setText(self._t("vcam_off"))
            self.btn_vcam.setIcon(self._dot_gray)
            self.btn_vcam.setObjectName("")
        self.btn_vcam.style().unpolish(self.btn_vcam)
        self.btn_vcam.style().polish(self.btn_vcam)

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

    def _reset_framing(self) -> None:
        self.sld_zoom.setValue(100)
        self.sld_bright.setValue(0)
        self.sld_contrast.setValue(100)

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
        self.lbl_zoom_val.setText(f"{z:.2f}×")

    def _on_bright_changed(self, val: int) -> None:
        self._pipeline.settings.brightness = val
        self.lbl_bright_val.setText(f"{val:+d}")

    def _on_contrast_changed(self, val: int) -> None:
        c = val / 100.0
        self._pipeline.settings.contrast = c
        self.lbl_contrast_val.setText(f"{c:.2f}")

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
    app.setStyleSheet(STUDIO_STYLESHEET)

    icon = _create_app_icon(64)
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
