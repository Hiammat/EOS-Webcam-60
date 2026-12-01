"""Bilingual (English / Italian) translation catalog and crisp QPainter flag icons."""

from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap

SUPPORTED_LANGUAGES: tuple[tuple[str, str], ...] = (
    ("en", "English"),
    ("it", "Italiano"),
)

TRANSLATIONS: dict[str, dict[str, str]] = {
    "en": {
        # Toolbar
        "start_capture": "Start Capture",
        "stop_capture": "Stop Capture",
        "vcam_off": "Virtual Camera: OFF",
        "vcam_on": "Virtual Camera: ON",
        "mode_label": "Mode:",
        "output_label": "Output:",
        "test_signal": "Test Signal",
        "test_signal_tip": "Simulate a 24 FPS camera stream to test 60 FPS output right away",
        "res_720": "1280 × 720 (Discord)",
        "res_1080": "1920 × 1080 (Full HD)",
        # Interpolation modes
        "mode_eco": "Gaming / Eco (0% GPU · Lowest Latency)",
        "mode_blend": "Soft Blend 60 FPS (0% GPU)",
        "mode_optical_flow": "Smooth 60 FPS CPU (0% GPU · DIS Flow)",
        "mode_ai_directml": "Ultra Smooth 60 FPS AI (DirectML GPU)",
        # Preview & Telemetry
        "waiting_stream": "Waiting for Canon EOS Live View stream...",
        "camera_badge": "Camera: {value}",
        "usb_fps_badge": "USB Native: {value:.1f} fps",
        "out_fps_badge": "Output: {value:.1f} fps",
        "vcam_badge": "Virtual Cam: {value}",
        "not_connected": "Not connected",
        "inactive": "Inactive",
        "ready": "Ready.",
        # Sidebar — Framing & Image
        "grp_framing": "Framing & Image",
        "mirror": "Horizontal Mirror (Webcam)",
        "crop_16_9": "Auto 16:9 Crop",
        "keep_lcd": "Keep Camera LCD On",
        "keep_lcd_tip": "Keeping the camera LCD off reduces sensor heat and battery draw",
        "zoom": "Zoom: {value:.2f}×",
        "brightness": "Brightness: {value:+d}",
        "contrast": "Contrast: {value:.2f}",
        # Sidebar — Canon EOS Controls
        "grp_camera": "Canon EOS Camera Controls",
        "dial_not_connected": "Mode Dial: Not connected",
        "dial_locked_both": "Mode Dial: {mode} (Turn to M / Av / Tv for manual)",
        "dial_av_only": "Mode Dial: {mode} (Aperture editable)",
        "dial_tv_only": "Mode Dial: {mode} (Shutter editable)",
        "dial_full_manual": "Mode Dial: {mode} (Full manual active)",
        "iso": "ISO:",
        "shutter": "Shutter:",
        "aperture": "Aperture:",
        "wb": "White Balance:",
        "waiting_camera": "Waiting for camera...",
        "auto_dial_locked": "Auto (Dial locked)",
        "auto_set_tv": "Auto (Set dial to M / Tv)",
        "auto_set_av": "Auto (Set dial to M / Av)",
        "af_btn": "Live View Autofocus (AF)",
        "af_running": "Focusing... (Click to Stop)",
        "af_tip": (
            "Triggers Live View contrast AF (~2.2s sweep while preview stays live). "
            "Make sure your lens switch is set to AF."
        ),
        "focus_near_fast": "«« Near (Fast)",
        "focus_far_fast": "Far (Fast) »»",
        "focus_near_fine": "« Near (Fine)",
        "focus_far_fine": "Far (Fine) »",
        # Sidebar — App Settings & Driver
        "grp_settings": "App Settings & USB Driver",
        "language_label": "Language:",
        "close_to_tray": "Minimize to tray when closing window",
        "close_to_tray_tip": (
            "When enabled, clicking X hides the window to the system tray instead of quitting."
        ),
        "btn_diag": "Check USB & Virtual Camera",
        "btn_zadig": "Setup WinUSB Driver (Zadig)",
        "btn_zadig_launching": "Launching Zadig...",
        "btn_guide": "First-Run Setup Guide",
        "btn_licenses": "About & Licenses",
        "tip_discord": "In Discord / Google Meet / Zoom, select 'OBS Virtual Camera'.",
        "tip_winusb": "WinUSB driver missing: click 'Setup WinUSB Driver (Zadig)' above.",
        # Tray
        "tray_show": "Show EOS Webcam 60",
        "tray_vcam": "Toggle Virtual Camera",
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
        # Toolbar
        "start_capture": "Avvia Cattura",
        "stop_capture": "Ferma Cattura",
        "vcam_off": "Webcam Virtuale: OFF",
        "vcam_on": "Webcam Virtuale: ON",
        "mode_label": "Modalità:",
        "output_label": "Output:",
        "test_signal": "Segnale Test",
        "test_signal_tip": "Simula uno stream 24 FPS per provare subito i 60 FPS su Discord",
        "res_720": "1280 × 720 (Discord)",
        "res_1080": "1920 × 1080 (Full HD)",
        # Interpolation modes
        "mode_eco": "Gaming / Eco (0% GPU · Min Latenza)",
        "mode_blend": "Soft Blend 60 FPS (0% GPU)",
        "mode_optical_flow": "Smooth 60 FPS CPU (0% GPU · DIS Flow)",
        "mode_ai_directml": "Ultra Smooth 60 FPS AI (DirectML GPU)",
        # Preview & Telemetry
        "waiting_stream": "In attesa dello stream Live View Canon EOS...",
        "camera_badge": "Camera: {value}",
        "usb_fps_badge": "USB Reali: {value:.1f} fps",
        "out_fps_badge": "Output: {value:.1f} fps",
        "vcam_badge": "Virtual Cam: {value}",
        "not_connected": "Non connessa",
        "inactive": "Inattiva",
        "ready": "Pronto.",
        # Sidebar — Framing & Image
        "grp_framing": "Inquadratura & Immagine",
        "mirror": "Specchio orizzontale (Webcam)",
        "crop_16_9": "Ritaglio 16:9 automatico",
        "keep_lcd": "Tieni acceso LCD fotocamera",
        "keep_lcd_tip": "Spegnere l'LCD riduce il calore del sensore e risparmia batteria",
        "zoom": "Zoom: {value:.2f}×",
        "brightness": "Luminosità: {value:+d}",
        "contrast": "Contrasto: {value:.2f}",
        # Sidebar — Canon EOS Controls
        "grp_camera": "Controlli Canon EOS",
        "dial_not_connected": "Ghiera Modi: Non connessa",
        "dial_locked_both": "Ghiera: {mode} (Gira su M / Av / Tv per manuale)",
        "dial_av_only": "Ghiera: {mode} (Diaframma modificabile)",
        "dial_tv_only": "Ghiera: {mode} (Tempo modificabile)",
        "dial_full_manual": "Ghiera: {mode} (Controllo manuale completo)",
        "iso": "ISO:",
        "shutter": "Tempo:",
        "aperture": "Diaframma:",
        "wb": "Bilanciamento:",
        "waiting_camera": "In attesa fotocamera...",
        "auto_dial_locked": "Auto (Bloccato da ghiera)",
        "auto_set_tv": "Auto (Metti ghiera su M / Tv)",
        "auto_set_av": "Auto (Metti ghiera su M / Av)",
        "af_btn": "Autofocus Live View (AF)",
        "af_running": "Messa a fuoco... (Clicca per fermare)",
        "af_tip": (
            "Avvia l'autofocus a contrasto Live View (~2,2s senza bloccare l'anteprima). "
            "Assicurati che lo switch sull'obiettivo sia su AF."
        ),
        "focus_near_fast": "«« Vicino (veloce)",
        "focus_far_fast": "Lontano (veloce) »»",
        "focus_near_fine": "« Vicino (fine)",
        "focus_far_fine": "Lontano (fine) »",
        # Sidebar — App Settings & Driver
        "grp_settings": "Impostazioni App & Driver USB",
        "language_label": "Lingua:",
        "close_to_tray": "Riduci nella tray alla chiusura della finestra",
        "close_to_tray_tip": (
            "Se attiva, cliccando la X l'app resta in background nella tray invece di chiudersi."
        ),
        "btn_diag": "Verifica USB & Webcam Virtuale",
        "btn_zadig": "Configura Driver WinUSB (Zadig)",
        "btn_zadig_launching": "Avvio di Zadig...",
        "btn_guide": "Guida Configurazione Iniziale",
        "btn_licenses": "Informazioni & Licenze",
        "tip_discord": "In Discord / Google Meet / Zoom seleziona 'OBS Virtual Camera'.",
        "tip_winusb": "Driver WinUSB mancante: clicca 'Configura Driver WinUSB (Zadig)' sopra.",
        # Tray
        "tray_show": "Mostra EOS Webcam 60",
        "tray_vcam": "Attiva/Disattiva Webcam Virtuale",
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
        # United Kingdom Union Jack
        p.fillRect(0, 0, width, height, QColor("#012169"))
        # White diagonals
        p.setPen(QPen(QColor("#ffffff"), 3.0))
        p.drawLine(QPointF(0, 0), QPointF(width, height))
        p.drawLine(QPointF(width, 0), QPointF(0, height))
        # Red diagonals
        p.setPen(QPen(QColor("#c8102e"), 1.3))
        p.drawLine(QPointF(0, 0), QPointF(width, height))
        p.drawLine(QPointF(width, 0), QPointF(0, height))
        # White cross
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#ffffff"))
        p.drawRect(0, int(height * 0.34), width, int(height * 0.32))
        p.drawRect(int(width * 0.39), 0, int(width * 0.22), height)
        # Red cross
        p.setBrush(QColor("#c8102e"))
        p.drawRect(0, int(height * 0.41), width, int(height * 0.18))
        p.drawRect(int(width * 0.44), 0, int(width * 0.12), height)

    # Subtle border so white regions stay crisp on dark backgrounds
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor("#3a4559"), 1))
    p.drawRect(0, 0, width - 1, height - 1)
    p.end()
    return QIcon(pix)
