"""Bilingual (English / Italian) translation catalog and crisp QPainter vector icons."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap

SUPPORTED_LANGUAGES: tuple[tuple[str, str], ...] = (
    ("en", "English"),
    ("it", "Italiano"),
)

TRANSLATIONS: dict[str, dict[str, str]] = {
    "en": {
        # Top Header Bar
        "start_capture": "Start",
        "stop_capture": "Stop",
        "vcam_off": "Virtual Cam: OFF",
        "vcam_on": "Virtual Cam: LIVE",
        "mode_label": "Engine",
        "output_label": "Output",
        "settings_btn": "Settings",
        "settings_tip": "App settings, language, USB drivers, diagnostics, and licenses",
        "res_720": "720p60 (Discord)",
        "res_1080": "1080p60 (Full HD)",
        # Interpolation modes
        "mode_eco": "Gaming / Eco (0% GPU)",
        "mode_blend": "Soft Blend 60 FPS (0% GPU)",
        "mode_optical_flow": "Smooth 60 FPS CPU (0% GPU)",
        "mode_ai_directml": "Ultra Smooth AI (DirectML)",
        # Preview & Telemetry
        "waiting_stream": "Waiting for Canon EOS Live View...",
        "live_pill": "LIVE",
        "standby_pill": "STANDBY",
        "stopped_pill": "STOPPED",
        "camera_badge": "{value}",
        "usb_fps_label": "USB NATIVE",
        "out_fps_label": "OUTPUT",
        "vcam_label": "VIRTUAL CAM",
        "not_connected": "No camera",
        "inactive": "Off",
        "ready": "Ready",
        # Inline driver banner
        "banner_winusb": "Canon camera detected without WinUSB driver.",
        "banner_winusb_btn": "Setup WinUSB (Zadig)",
        # Right Sidebar — Card 1: Framing & Image
        "grp_framing": "FRAMING & IMAGE",
        "btn_reset_img": "Reset",
        "btn_reset_img_tip": "Reset zoom, brightness, and contrast to defaults",
        "mirror": "Mirror",
        "crop_16_9": "16:9 Crop",
        "keep_lcd": "Camera LCD",
        "keep_lcd_tip": "Keep the camera's rear LCD on (off saves battery & lowers sensor heat)",
        "zoom_label": "Digital Zoom",
        "brightness_label": "Brightness",
        "contrast_label": "Contrast",
        # Right Sidebar — Card 2: Canon EOS Controls
        "grp_camera": "CANON EOS CONTROLS",
        "dial_not_connected": "Dial: Disconnected",
        "dial_locked_both": "Dial: {mode} · Turn to M / Av / Tv for manual",
        "dial_av_only": "Dial: {mode} · Aperture editable",
        "dial_tv_only": "Dial: {mode} · Shutter editable",
        "dial_full_manual": "Dial: {mode} · Full manual",
        "iso": "ISO",
        "shutter": "Shutter",
        "aperture": "Aperture",
        "wb": "White Balance",
        "auto_dial_locked": "Auto (Locked)",
        "auto_set_tv": "Auto (M / Tv)",
        "auto_set_av": "Auto (M / Av)",
        "af_btn": "Autofocus (AF)",
        "af_running": "Focusing... (Stop)",
        "af_tip": (
            "Triggers Live View contrast AF (~2.2s sweep while preview stays live). "
            "Make sure your lens switch is set to AF."
        ),
        "manual_focus_label": "Manual Focus",
        "focus_near_fast": "«« Near",
        "focus_near_fine": "« Fine",
        "focus_far_fine": "Fine »",
        "focus_far_fast": "Far »»",
        # Settings Dialog
        "settings_title": "Settings — EOS Webcam 60",
        "sec_general": "General",
        "language_label": "Interface Language",
        "close_to_tray": "Minimize to system tray when closing window",
        "close_to_tray_tip": "Keep streaming in the background when clicking the window X button.",
        "test_signal": "Enable Test Signal (simulated 24 FPS → 60 FPS)",
        "test_signal_tip": "Simulate a 24 FPS camera feed to verify 60 FPS virtual camera output without a camera.",
        "sec_usb": "USB Driver & Diagnostics",
        "btn_diag": "Check USB & Virtual Camera",
        "btn_zadig": "Setup WinUSB Driver (Zadig)",
        "btn_zadig_launching": "Launching Zadig...",
        "btn_guide": "Open First-Run Setup Guide",
        "sec_about": "About & Legal",
        "btn_licenses": "View Third-Party Licenses",
        "tip_discord": "Tip: In Discord, Google Meet, or Zoom, select 'OBS Virtual Camera' as your camera.",
        "btn_close": "Done",
        # Tray
        "tray_show": "Show EOS Webcam 60",
        "tray_vcam": "Toggle Virtual Camera",
        "tray_settings": "Settings...",
        "tray_quit": "Quit",
        "tray_minimized_msg": "Minimized to system tray. Right-click the tray icon to quit.",
        # Dialogs
        "diag_title": "EOS Webcam 60 Diagnostics",
        "zadig_title": "WinUSB Driver Setup (Zadig)",
        "zadig_launched_msg": (
            "Zadig launched ({filename}).\n\n"
            "Quick steps:\n"
            "1. Options -> List All Devices\n"
            "2. Select your Canon EOS camera (USB ID 04A9)\n"
            "3. Choose 'WinUSB' as the target driver\n"
            "4. Click 'Replace Driver'"
        ),
        "zadig_error_title": "Zadig Setup Error",
        "zadig_error_msg": "Could not launch Zadig: {error}",
        "af_error": "Autofocus error: {error}",
        "cmd_error": "Camera command error: {error}",
        # First-run language dialog
        "lang_dialog_title": "Choose Language / Scegli Lingua",
        "lang_dialog_heading": "Welcome to EOS Webcam 60",
        "lang_dialog_sub": "Choose your preferred language / Scegli la lingua dell'interfaccia:",
        # First-run Zadig guide dialog
        "guide_title": "First-Time Setup — WinUSB Driver (Zadig)",
        "guide_heading": "Connect Your Canon EOS via Open-Source WinUSB",
        "guide_body": (
            "<p><b>EOS Webcam 60</b> is 100% open-source and talks directly to your Canon EOS "
            "over USB PTP without proprietary Canon SDK files.</p>"
            "<p><b>One-time Windows USB setup (100% reversible):</b></p>"
            "<ol>"
            "<li>Power on your Canon EOS camera (dial on <b>M</b>, <b>Av</b>, or <b>Tv</b> for manual controls) and connect it via USB.</li>"
            "<li>Close any running <i>Canon EOS Utility</i> or <i>EOS Webcam Utility</i>.</li>"
            "<li>Click <b>Launch Zadig</b> below.</li>"
            "<li>In Zadig, click <b>Options → List All Devices</b>.</li>"
            "<li>Select your <b>Canon EOS</b> camera (USB ID <code>04A9</code>).</li>"
            "<li>Select <b>WinUSB</b> as the target driver and click <b>Replace Driver</b>.</li>"
            "</ol>"
            "<p><i>Tip:</i> Make sure <b>OBS Studio</b> is installed so <b>OBS Virtual Camera</b> "
            "is available in Discord, Google Meet, and Zoom.<br>"
            "To restore the original Canon driver later: Device Manager → Universal Serial Bus devices "
            "→ Uninstall device → replug the camera.</p>"
        ),
        "guide_dont_show": "Don't show this setup guide again on startup",
        "guide_btn_zadig": "Launch Zadig (Download & Run)",
        "guide_btn_continue": "Continue to App",
        # About & Licenses dialog
        "about_title": "About EOS Webcam 60 & Open-Source Licenses",
        "about_header": (
            "EOS Webcam 60 v{version}\n"
            "Licensed under GNU General Public License v3.0 (GPL-3.0-or-later).\n"
            "Canon and EOS are trademarks of Canon Inc. This project is independent and not affiliated with Canon Inc."
        ),
    },
    "it": {
        # Top Header Bar
        "start_capture": "Avvia",
        "stop_capture": "Ferma",
        "vcam_off": "Virtual Cam: OFF",
        "vcam_on": "Virtual Cam: LIVE",
        "mode_label": "Motore",
        "output_label": "Output",
        "settings_btn": "Impostazioni",
        "settings_tip": "Impostazioni app, lingua, driver USB, diagnostica e licenze",
        "res_720": "720p60 (Discord)",
        "res_1080": "1080p60 (Full HD)",
        # Interpolation modes
        "mode_eco": "Gaming / Eco (0% GPU)",
        "mode_blend": "Soft Blend 60 FPS (0% GPU)",
        "mode_optical_flow": "Smooth 60 FPS CPU (0% GPU)",
        "mode_ai_directml": "Ultra Smooth AI (DirectML)",
        # Preview & Telemetry
        "waiting_stream": "In attesa dello stream Live View Canon EOS...",
        "live_pill": "LIVE",
        "standby_pill": "ATTESA",
        "stopped_pill": "FERMO",
        "camera_badge": "{value}",
        "usb_fps_label": "USB REALI",
        "out_fps_label": "OUTPUT",
        "vcam_label": "VIRTUAL CAM",
        "not_connected": "Nessuna camera",
        "inactive": "Off",
        "ready": "Pronto",
        # Inline driver banner
        "banner_winusb": "Fotocamera Canon rilevata senza driver WinUSB.",
        "banner_winusb_btn": "Configura WinUSB (Zadig)",
        # Right Sidebar — Card 1: Framing & Image
        "grp_framing": "INQUADRATURA & IMMAGINE",
        "btn_reset_img": "Reset",
        "btn_reset_img_tip": "Ripristina zoom, luminosità e contrasto predefiniti",
        "mirror": "Specchio",
        "crop_16_9": "Taglio 16:9",
        "keep_lcd": "LCD Camera",
        "keep_lcd_tip": "Tieni acceso lo schermo della camera (spento riduce calore e consumo batteria)",
        "zoom_label": "Zoom Digitale",
        "brightness_label": "Luminosità",
        "contrast_label": "Contrasto",
        # Right Sidebar — Card 2: Canon EOS Controls
        "grp_camera": "CONTROLLI CANON EOS",
        "dial_not_connected": "Ghiera: Disconnessa",
        "dial_locked_both": "Ghiera: {mode} · Gira su M / Av / Tv per manuale",
        "dial_av_only": "Ghiera: {mode} · Diaframma modificabile",
        "dial_tv_only": "Ghiera: {mode} · Tempo modificabile",
        "dial_full_manual": "Ghiera: {mode} · Manuale completo",
        "iso": "ISO",
        "shutter": "Tempo",
        "aperture": "Diaframma",
        "wb": "Bil. Bianco",
        "auto_dial_locked": "Auto (Bloccato)",
        "auto_set_tv": "Auto (M / Tv)",
        "auto_set_av": "Auto (M / Av)",
        "af_btn": "Autofocus (AF)",
        "af_running": "Messa a fuoco... (Stop)",
        "af_tip": (
            "Avvia l'autofocus a contrasto Live View (~2,2s senza bloccare l'anteprima). "
            "Assicurati che lo switch sull'obiettivo sia su AF."
        ),
        "manual_focus_label": "Fuoco Manuale",
        "focus_near_fast": "«« Vicino",
        "focus_near_fine": "« Fine",
        "focus_far_fine": "Fine »",
        "focus_far_fast": "Lontano »»",
        # Settings Dialog
        "settings_title": "Impostazioni — EOS Webcam 60",
        "sec_general": "Generali",
        "language_label": "Lingua Interfaccia",
        "close_to_tray": "Riduci nella tray di sistema alla chiusura della finestra",
        "close_to_tray_tip": "Mantieni attiva la webcam in background quando clicchi sulla X.",
        "test_signal": "Attiva Segnale Test (24 FPS simulati → 60 FPS)",
        "test_signal_tip": "Simula uno stream a 24 FPS per provare i 60 FPS su Discord anche senza fotocamera.",
        "sec_usb": "Driver USB & Diagnostica",
        "btn_diag": "Verifica USB & Webcam Virtuale",
        "btn_zadig": "Configura Driver WinUSB (Zadig)",
        "btn_zadig_launching": "Avvio di Zadig...",
        "btn_guide": "Apri Guida Configurazione Iniziale",
        "sec_about": "Informazioni & Licenze",
        "btn_licenses": "Visualizza Licenze Terze Parti",
        "tip_discord": "Consiglio: in Discord, Google Meet o Zoom seleziona 'OBS Virtual Camera'.",
        "btn_close": "Chiudi",
        # Tray
        "tray_show": "Mostra EOS Webcam 60",
        "tray_vcam": "Attiva/Disattiva Virtual Cam",
        "tray_settings": "Impostazioni...",
        "tray_quit": "Esci",
        "tray_minimized_msg": "Ridotta nella tray di sistema. Tasto destro sull'icona per uscire.",
        # Dialogs
        "diag_title": "Diagnostica EOS Webcam 60",
        "zadig_title": "Configurazione Driver WinUSB (Zadig)",
        "zadig_launched_msg": (
            "Zadig avviato ({filename}).\n\n"
            "Passaggi rapidi:\n"
            "1. Options -> List All Devices\n"
            "2. Seleziona la tua Canon EOS (USB ID 04A9)\n"
            "3. Scegli 'WinUSB' come driver di destinazione\n"
            "4. Clicca 'Replace Driver'"
        ),
        "zadig_error_title": "Errore Avvio Zadig",
        "zadig_error_msg": "Impossibile avviare Zadig: {error}",
        "af_error": "Errore Autofocus: {error}",
        "cmd_error": "Errore comando camera: {error}",
        # First-run language dialog
        "lang_dialog_title": "Choose Language / Scegli Lingua",
        "lang_dialog_heading": "Benvenuto in EOS Webcam 60",
        "lang_dialog_sub": "Choose your preferred language / Scegli la lingua dell'interfaccia:",
        # First-run Zadig guide dialog
        "guide_title": "Configurazione Iniziale — Driver WinUSB (Zadig)",
        "guide_heading": "Collega la tua Canon EOS tramite WinUSB Open-Source",
        "guide_body": (
            "<p><b>EOS Webcam 60</b> è 100% open-source e comunica direttamente con la tua Canon EOS "
            "via USB PTP, senza alcuna DLL proprietaria Canon.</p>"
            "<p><b>Configurazione USB su Windows (una sola volta, 100% reversibile):</b></p>"
            "<ol>"
            "<li>Accendi la Canon EOS (metti la ghiera su <b>M</b>, <b>Av</b> o <b>Tv</b> per i controlli manuali) e collegala via USB.</li>"
            "<li>Chiudi eventuali istanze di <i>Canon EOS Utility</i> o <i>EOS Webcam Utility</i>.</li>"
            "<li>Clicca <b>Avvia Zadig</b> qui sotto.</li>"
            "<li>In Zadig clicca <b>Options → List All Devices</b>.</li>"
            "<li>Seleziona la tua <b>Canon EOS</b> (USB ID <code>04A9</code>).</li>"
            "<li>Imposta <b>WinUSB</b> come driver di destinazione e clicca <b>Replace Driver</b>.</li>"
            "</ol>"
            "<p><i>Suggerimento:</i> Assicurati che <b>OBS Studio</b> sia installato così "
            "<b>OBS Virtual Camera</b> sarà disponibile su Discord, Google Meet e Zoom.<br>"
            "Per ripristinare il driver Canon originale in futuro: Gestione Dispositivi → "
            "Dispositivi Universal Serial Bus → Disinstalla dispositivo → scollega e ricollega la fotocamera.</p>"
        ),
        "guide_dont_show": "Non mostrare più questa guida all'avvio",
        "guide_btn_zadig": "Avvia Zadig (Scarica e Apri)",
        "guide_btn_continue": "Continua nell'App",
        # About & Licenses dialog
        "about_title": "Informazioni su EOS Webcam 60 & Licenze Open-Source",
        "about_header": (
            "EOS Webcam 60 v{version}\n"
            "Rilasciato sotto licenza GNU General Public License v3.0 (GPL-3.0-or-later).\n"
            "Canon ed EOS sono marchi registrati di Canon Inc. Progetto indipendente non affiliato a Canon Inc."
        ),
    },
}


def tr(lang: str, key: str, **kwargs) -> str:
    """Translate a key in the active language, falling back safely to English."""
    table = TRANSLATIONS.get(lang, TRANSLATIONS["en"])
    text = table.get(key, TRANSLATIONS["en"].get(key, key))
    return text.format(**kwargs) if kwargs else text


def create_flag_icon(lang: str, width: int = 24, height: int = 16) -> QIcon:
    """Paint a sharp UK or Italian flag icon (avoids broken emoji flags on Windows)."""
    pix = QPixmap(width, height)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    if lang == "it":
        w3 = width / 3.0
        p.fillRect(0, 0, int(round(w3)), height, QColor("#009246"))
        p.fillRect(int(round(w3)), 0, int(round(w3)), height, QColor("#ffffff"))
        p.fillRect(int(round(2 * w3)), 0, width - int(round(2 * w3)), height, QColor("#ce2b37"))
    else:
        p.fillRect(0, 0, width, height, QColor("#012169"))
        p.setPen(QPen(QColor("#ffffff"), 3.0))
        p.drawLine(QPointF(0, 0), QPointF(width, height))
        p.drawLine(QPointF(width, 0), QPointF(0, height))
        p.setPen(QPen(QColor("#c8102e"), 1.3))
        p.drawLine(QPointF(0, 0), QPointF(width, height))
        p.drawLine(QPointF(width, 0), QPointF(0, height))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#ffffff"))
        p.drawRect(0, int(height * 0.34), width, int(height * 0.32))
        p.drawRect(int(width * 0.39), 0, int(width * 0.22), height)
        p.setBrush(QColor("#c8102e"))
        p.drawRect(0, int(height * 0.41), width, int(height * 0.18))
        p.drawRect(int(width * 0.44), 0, int(width * 0.12), height)

    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor("#3a4559"), 1))
    p.drawRect(0, 0, width - 1, height - 1)
    p.end()
    return QIcon(pix)


def create_gear_icon(size: int = 18, color: str = "#cbd5e1") -> QIcon:
    """Paint a crisp minimalist settings gear icon."""
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    c = QColor(color)
    cx, cy = size / 2.0, size / 2.0

    # 8 gear teeth
    p.setPen(QPen(c, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    for i in range(8):
        angle = i * (math.pi / 4.0)
        x1 = cx + math.cos(angle) * (size * 0.28)
        y1 = cy + math.sin(angle) * (size * 0.28)
        x2 = cx + math.cos(angle) * (size * 0.42)
        y2 = cy + math.sin(angle) * (size * 0.42)
        p.drawLine(QPointF(x1, y1), QPointF(x2, y2))

    # Outer ring & inner hole
    p.setPen(QPen(c, 1.8))
    p.setBrush(QColor("#151922"))
    r = size * 0.26
    p.drawEllipse(QRectF(cx - r, cy - r, r * 2, r * 2))
    p.end()
    return QIcon(pix)


def create_dot_icon(color: str, size: int = 10) -> QIcon:
    """Paint a crisp circular status indicator dot."""
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(1, 1, size - 2, size - 2)
    p.end()
    return QIcon(pix)
