"""Modern dark PySide6 desktop GUI for EOS WEBCAM 60."""

from __future__ import annotations

import sys
import threading
from pathlib import Path
from typing import Optional

import cv2
import numpy as np
from PySide6.QtCore import QSettings, QSignalBlocker, Qt, QTimer, Signal, Slot
from PySide6.QtGui import QAction, QColor, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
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
    QVBoxLayout,
    QWidget,
)

from . import __app_name__, __version__
from .canon_eos import CameraPropsState
from .diagnostics import format_report, run_diagnostics
from .interpolator import MODE_LABELS, InterpMode
from .pipeline import CapturePipeline, PipelineSettings, TelemetrySnapshot
from .zadig_helper import download_and_launch_zadig

DARK_STYLESHEET = """
QMainWindow, QWidget {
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
"""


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


class MainWindow(QMainWindow):
    """Main desktop window for EOS WEBCAM 60."""

    frame_ready = Signal(QImage)
    telemetry_ready = Signal(object)
    af_busy_changed = Signal(bool)
    status_override = Signal(str)
    zadig_result = Signal(bool, str)

    def __init__(self, project_root: Path) -> None:
        super().__init__()
        self._project_root = project_root
        self._qsettings = QSettings("EOS-Webcam-60", "EOS-Webcam-60")
        self._icon = _create_app_icon()
        self.setWindowTitle(f"{__app_name__} v{__version__}")
        self.setWindowIcon(self._icon)
        self.resize(1340, 810)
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
        self._af_running = False
        self._af_cancel_event = threading.Event()
        self._last_props_version = -1

        self._build_ui()
        self._build_tray()

        self.frame_ready.connect(self._update_preview_image)
        self.telemetry_ready.connect(self._update_telemetry)
        self.af_busy_changed.connect(self._on_af_busy_changed)
        self.status_override.connect(self.lbl_status.setText)
        self.zadig_result.connect(self._on_zadig_result)

        QTimer.singleShot(250, self._start_pipeline)

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 14, 16, 12)
        root.setSpacing(12)

        # --- Top toolbar ---
        top_bar = QHBoxLayout()
        top_bar.setSpacing(10)

        self.btn_connect = QPushButton("Start Capture")
        self.btn_connect.setObjectName("primaryBtn")
        self.btn_connect.setMinimumWidth(140)
        self.btn_connect.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.btn_connect.clicked.connect(self._toggle_pipeline)
        top_bar.addWidget(self.btn_connect)

        self.btn_vcam = QPushButton("Virtual Camera: OFF")
        self.btn_vcam.setMinimumWidth(185)
        self.btn_vcam.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.btn_vcam.clicked.connect(self._toggle_vcam)
        top_bar.addWidget(self.btn_vcam)

        top_bar.addSpacing(6)
        top_bar.addWidget(QLabel("Mode:"))

        self.combo_mode = QComboBox()
        self.combo_mode.setMinimumWidth(275)
        mode_keys = list(MODE_LABELS.keys())
        for key, label in MODE_LABELS.items():
            self.combo_mode.addItem(label, userData=key)
        self.combo_mode.setCurrentIndex(mode_keys.index(self._pipeline.settings.mode))
        self.combo_mode.currentIndexChanged.connect(self._on_mode_changed)
        top_bar.addWidget(self.combo_mode, 1)

        top_bar.addWidget(QLabel("Output:"))

        self.combo_res = QComboBox()
        self.combo_res.setMinimumWidth(205)
        self.combo_res.addItem("1280 × 720 (Discord)", (1280, 720))
        self.combo_res.addItem("1920 × 1080 (Full HD)", (1920, 1080))
        if self._pipeline.settings.width == 1920:
            self.combo_res.setCurrentIndex(1)
        self.combo_res.currentIndexChanged.connect(self._on_res_changed)
        top_bar.addWidget(self.combo_res)

        self.chk_demo = QCheckBox("Test Signal")
        self.chk_demo.setToolTip("Simulate a 24 FPS camera stream to test 60 FPS output right away")
        self.chk_demo.toggled.connect(self._on_demo_toggled)
        top_bar.addWidget(self.chk_demo)

        root.addLayout(top_bar)

        # --- Center content: Video preview + Scrollable right sidebar ---
        body = QHBoxLayout()
        body.setSpacing(14)

        left_col = QVBoxLayout()
        left_col.setSpacing(10)

        self.preview_label = QLabel("Waiting for Canon EOS Live View stream...")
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
        self.lbl_camera = QLabel("Camera: Not connected")
        self.lbl_camera.setObjectName("badge")
        self.lbl_usb_fps = QLabel("USB Native: 0.0 fps")
        self.lbl_usb_fps.setObjectName("badge")
        self.lbl_out_fps = QLabel("Output: 0.0 fps")
        self.lbl_out_fps.setObjectName("badge")
        self.lbl_vcam_badge = QLabel("Virtual Cam: Inactive")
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
        grp_img = QGroupBox("Framing & Image")
        img_grid = QGridLayout(grp_img)
        img_grid.setHorizontalSpacing(10)
        img_grid.setVerticalSpacing(9)
        img_grid.setColumnStretch(0, 0)
        img_grid.setColumnStretch(1, 1)

        self.chk_mirror = QCheckBox("Horizontal Mirror (Webcam)")
        self.chk_mirror.setChecked(self._pipeline.settings.mirror)
        self.chk_mirror.toggled.connect(self._on_mirror_toggled)
        img_grid.addWidget(self.chk_mirror, 0, 0, 1, 2)

        self.chk_crop = QCheckBox("Auto 16:9 Crop")
        self.chk_crop.setChecked(self._pipeline.settings.crop_16_9)
        self.chk_crop.toggled.connect(self._on_crop_toggled)
        img_grid.addWidget(self.chk_crop, 1, 0, 1, 2)

        self.chk_lcd = QCheckBox("Keep Camera LCD On")
        self.chk_lcd.setChecked(self._pipeline.settings.keep_lcd_on)
        self.chk_lcd.setToolTip("Keeping the camera LCD off reduces sensor heat and battery draw")
        self.chk_lcd.toggled.connect(self._on_lcd_toggled)
        img_grid.addWidget(self.chk_lcd, 2, 0, 1, 2)

        self.lbl_zoom = QLabel("Zoom: 1.00×")
        self.lbl_zoom.setMinimumWidth(115)
        self.sld_zoom = QSlider(Qt.Orientation.Horizontal)
        self.sld_zoom.setRange(100, 220)
        self.sld_zoom.setValue(100)
        self.sld_zoom.valueChanged.connect(self._on_zoom_changed)
        img_grid.addWidget(self.lbl_zoom, 3, 0)
        img_grid.addWidget(self.sld_zoom, 3, 1)

        self.lbl_bright = QLabel("Brightness: +0")
        self.lbl_bright.setMinimumWidth(115)
        self.sld_bright = QSlider(Qt.Orientation.Horizontal)
        self.sld_bright.setRange(-40, 40)
        self.sld_bright.setValue(0)
        self.sld_bright.valueChanged.connect(self._on_bright_changed)
        img_grid.addWidget(self.lbl_bright, 4, 0)
        img_grid.addWidget(self.sld_bright, 4, 1)

        self.lbl_contrast = QLabel("Contrast: 1.00")
        self.lbl_contrast.setMinimumWidth(115)
        self.sld_contrast = QSlider(Qt.Orientation.Horizontal)
        self.sld_contrast.setRange(70, 140)
        self.sld_contrast.setValue(100)
        self.sld_contrast.valueChanged.connect(self._on_contrast_changed)
        img_grid.addWidget(self.lbl_contrast, 5, 0)
        img_grid.addWidget(self.sld_contrast, 5, 1)

        right_col.addWidget(grp_img)

        # 2. Canon EOS Hardware Controls (dynamically populated from camera)
        grp_eos = QGroupBox("Canon EOS Camera Controls")
        eos_grid = QGridLayout(grp_eos)
        eos_grid.setHorizontalSpacing(10)
        eos_grid.setVerticalSpacing(9)
        eos_grid.setColumnStretch(0, 0)
        eos_grid.setColumnStretch(1, 1)

        self.lbl_mode_dial = QLabel("Mode Dial: Not connected")
        self.lbl_mode_dial.setObjectName("modeDialLabel")
        self.lbl_mode_dial.setWordWrap(True)
        eos_grid.addWidget(self.lbl_mode_dial, 0, 0, 1, 2)

        eos_grid.addWidget(QLabel("ISO:"), 1, 0)
        self.combo_iso = QComboBox()
        self.combo_iso.addItem("Waiting for camera...", None)
        self.combo_iso.setEnabled(False)
        self.combo_iso.currentIndexChanged.connect(self._on_iso_selected)
        eos_grid.addWidget(self.combo_iso, 1, 1)

        eos_grid.addWidget(QLabel("Shutter:"), 2, 0)
        self.combo_tv = QComboBox()
        self.combo_tv.addItem("Waiting for camera...", None)
        self.combo_tv.setEnabled(False)
        self.combo_tv.currentIndexChanged.connect(self._on_shutter_selected)
        eos_grid.addWidget(self.combo_tv, 2, 1)

        eos_grid.addWidget(QLabel("Aperture:"), 3, 0)
        self.combo_av = QComboBox()
        self.combo_av.addItem("Waiting for camera...", None)
        self.combo_av.setEnabled(False)
        self.combo_av.currentIndexChanged.connect(self._on_aperture_selected)
        eos_grid.addWidget(self.combo_av, 3, 1)

        eos_grid.addWidget(QLabel("White Balance:"), 4, 0)
        self.combo_wb = QComboBox()
        self.combo_wb.addItem("Waiting for camera...", None)
        self.combo_wb.setEnabled(False)
        self.combo_wb.currentIndexChanged.connect(self._on_wb_selected)
        eos_grid.addWidget(self.combo_wb, 4, 1)

        self.btn_af = QPushButton("Live View Autofocus (AF)")
        self.btn_af.setObjectName("primaryBtn")
        self.btn_af.setToolTip(
            "Triggers Live View contrast AF (~2.2s sweep while preview stays live). "
            "Make sure your lens switch is set to AF."
        )
        self.btn_af.clicked.connect(self._on_autofocus_clicked)
        eos_grid.addWidget(self.btn_af, 5, 0, 1, 2)

        focus_grid = QGridLayout()
        focus_grid.setSpacing(6)
        focus_buttons = [
            (0, 0, "«« Near (Fast)", "near", 3),
            (0, 1, "Far (Fast) »»", "far", 3),
            (1, 0, "« Near (Fine)", "near", 1),
            (1, 1, "Far (Fine) »", "far", 1),
        ]
        for row_i, col_i, label, direction, step in focus_buttons:
            btn = QPushButton(label)
            btn.setObjectName("focusBtn")
            btn.clicked.connect(
                lambda _=False, d=direction, s=step: self._run_camera_cmd(
                    self._pipeline.camera.drive_focus, d, s
                )
            )
            focus_grid.addWidget(btn, row_i, col_i)
        eos_grid.addLayout(focus_grid, 6, 0, 1, 2)

        right_col.addWidget(grp_eos)

        # 3. App Settings & USB Driver
        grp_sys = QGroupBox("App Settings & USB Driver")
        sys_box = QVBoxLayout(grp_sys)
        sys_box.setSpacing(8)

        self.chk_close_to_tray = QCheckBox("Minimize to tray when closing window")
        self.chk_close_to_tray.setChecked(self._minimize_to_tray)
        self.chk_close_to_tray.setToolTip(
            "When enabled, clicking X hides the window to the system tray instead of quitting."
        )
        self.chk_close_to_tray.toggled.connect(self._on_minimize_to_tray_toggled)
        sys_box.addWidget(self.chk_close_to_tray)

        self.btn_diag = QPushButton("Check USB & Virtual Camera")
        self.btn_diag.clicked.connect(self._show_diagnostics)
        sys_box.addWidget(self.btn_diag)

        self.btn_zadig = QPushButton("Setup WinUSB Driver (Zadig)")
        self.btn_zadig.clicked.connect(self._launch_zadig_helper)
        sys_box.addWidget(self.btn_zadig)

        self.lbl_driver_tip = QLabel(
            "In Discord / Google Meet / Zoom, select 'OBS Virtual Camera'."
        )
        self.lbl_driver_tip.setWordWrap(True)
        self.lbl_driver_tip.setObjectName("statusBarLabel")
        sys_box.addWidget(self.lbl_driver_tip)

        right_col.addWidget(grp_sys)
        right_col.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(sidebar_inner)
        scroll.setFixedWidth(365)
        body.addWidget(scroll)

        root.addLayout(body, 1)

        self.lbl_status = QLabel("Ready.")
        self.lbl_status.setObjectName("statusBarLabel")
        root.addWidget(self.lbl_status)

    def _build_tray(self) -> None:
        self._tray = QSystemTrayIcon(self._icon, self)
        menu = QMenu()
        act_show = QAction("Show EOS WEBCAM 60", self)
        act_show.triggered.connect(self._restore_from_tray)
        act_vcam = QAction("Toggle Virtual Camera", self)
        act_vcam.triggered.connect(self._toggle_vcam)
        act_quit = QAction("Quit", self)
        act_quit.triggered.connect(self._quit_app)
        menu.addAction(act_show)
        menu.addAction(act_vcam)
        menu.addSeparator()
        menu.addAction(act_quit)
        self._tray.setContextMenu(menu)
        self._tray.activated.connect(self._on_tray_activated)
        self._tray.show()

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
                self.lbl_mode_dial.setText("Mode Dial: Not connected")
                for combo in (self.combo_iso, self.combo_tv, self.combo_av, self.combo_wb):
                    self._sync_combo(combo, [], None, "Not connected")
            return

        if props.version == self._last_props_version:
            return
        self._last_props_version = props.version

        # Helpful hint if the physical dial locks Shutter or Aperture
        if not props.shutter_choices and not props.aperture_choices:
            dial_hint = f"Mode Dial: {props.ae_mode_label} (Turn to M / Av / Tv for manual)"
        elif not props.shutter_choices:
            dial_hint = f"Mode Dial: {props.ae_mode_label} (Aperture editable)"
        elif not props.aperture_choices:
            dial_hint = f"Mode Dial: {props.ae_mode_label} (Shutter editable)"
        else:
            dial_hint = f"Mode Dial: {props.ae_mode_label} (Full manual active)"
        self.lbl_mode_dial.setText(dial_hint)

        self._sync_combo(self.combo_iso, props.iso_choices, props.iso_current, "Auto (Dial locked)")
        self._sync_combo(
            self.combo_tv,
            props.shutter_choices,
            props.shutter_current,
            "Auto (Set dial to M / Tv)",
        )
        self._sync_combo(
            self.combo_av,
            props.aperture_choices,
            props.aperture_current,
            "Auto (Set dial to M / Av)",
        )
        self._sync_combo(self.combo_wb, props.wb_choices, props.wb_current, "Auto (Dial locked)")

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
        self.lbl_camera.setText(f"Camera: {snap.camera_model}")
        self.lbl_usb_fps.setText(f"USB Native: {snap.usb_fps:.1f} fps")
        self.lbl_out_fps.setText(f"Output: {snap.output_fps:.1f} fps")
        self.lbl_vcam_badge.setText(
            f"Virtual Cam: {snap.vcam_device}" if snap.vcam_active else "Virtual Cam: Inactive"
        )
        self.lbl_status.setText(snap.status_text)

        self._sync_camera_props(snap.camera_props)

        if snap.vcam_active:
            self.btn_vcam.setText("Virtual Camera: ON")
            self.btn_vcam.setObjectName("vcamOnBtn")
        else:
            self.btn_vcam.setText("Virtual Camera: OFF")
            self.btn_vcam.setObjectName("")
        self.btn_vcam.style().unpolish(self.btn_vcam)
        self.btn_vcam.style().polish(self.btn_vcam)

        if snap.driver_hint:
            self.lbl_driver_tip.setText(
                "WinUSB driver missing: click 'Setup WinUSB Driver (Zadig)' above."
            )
            self.lbl_driver_tip.setStyleSheet("color: #f4a261; font-weight: 600;")
        else:
            self.lbl_driver_tip.setText(
                "In Discord / Google Meet / Zoom, select 'OBS Virtual Camera'."
            )
            self.lbl_driver_tip.setStyleSheet("color: #9baac0;")

    @Slot(bool)
    def _on_af_busy_changed(self, busy: bool) -> None:
        self._af_running = busy
        if busy:
            self.btn_af.setText("Focusing... (Click to Stop)")
            self.btn_af.setObjectName("dangerBtn")
        else:
            self.btn_af.setText("Live View Autofocus (AF)")
            self.btn_af.setObjectName("primaryBtn")
        self.btn_af.style().unpolish(self.btn_af)
        self.btn_af.style().polish(self.btn_af)

    @Slot(bool, str)
    def _on_zadig_result(self, ok: bool, message: str) -> None:
        self.btn_zadig.setEnabled(True)
        self.btn_zadig.setText("Setup WinUSB Driver (Zadig)")
        if ok:
            QMessageBox.information(self, "WinUSB Driver Setup (Zadig)", message)
        else:
            QMessageBox.warning(self, "Zadig Setup Error", message)

    # --- Controls ---

    def _start_pipeline(self) -> None:
        self._pipeline.start()
        self.btn_connect.setText("Stop Capture")
        self.btn_connect.setObjectName("dangerBtn")
        self.btn_connect.style().unpolish(self.btn_connect)
        self.btn_connect.style().polish(self.btn_connect)

    def _stop_pipeline(self) -> None:
        self._af_cancel_event.set()
        self._pipeline.stop()
        self.btn_connect.setText("Start Capture")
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
        self.lbl_zoom.setText(f"Zoom: {z:.2f}×")

    def _on_bright_changed(self, val: int) -> None:
        self._pipeline.settings.brightness = val
        self.lbl_bright.setText(f"Brightness: {val:+d}")

    def _on_contrast_changed(self, val: int) -> None:
        c = val / 100.0
        self._pipeline.settings.contrast = c
        self.lbl_contrast.setText(f"Contrast: {c:.2f}")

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
                self.status_override.emit(f"Autofocus error: {exc}")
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
                self.status_override.emit(f"Camera command error: {exc}")

        threading.Thread(target=worker, daemon=True).start()

    def _show_diagnostics(self) -> None:
        report = run_diagnostics()
        QMessageBox.information(self, "EOS WEBCAM 60 Diagnostics", format_report(report))

    def _launch_zadig_helper(self) -> None:
        self.btn_zadig.setEnabled(False)
        self.btn_zadig.setText("Launching Zadig...")

        def worker():
            try:
                path = download_and_launch_zadig(self._project_root)
                self.zadig_result.emit(
                    True,
                    f"Zadig launched ({path.name}).\n\n"
                    "Quick steps:\n"
                    "1. Options -> List All Devices\n"
                    "2. Select your Canon EOS camera (USB ID 04A9)\n"
                    "3. Choose 'WinUSB' as the target driver\n"
                    "4. Click 'Replace Driver'",
                )
            except Exception as exc:
                self.zadig_result.emit(False, f"Could not launch Zadig: {exc}")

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
                "Minimized to system tray. Right-click the tray icon to quit.",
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
    window = MainWindow(project_root=project_root)
    window.show()
    return app.exec()
