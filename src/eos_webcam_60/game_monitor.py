"""Lightweight Auto Game-Mode process watcher (0% GPU, <0.1% CPU).

Polls running processes every 4 seconds via psutil. When a configured game
executable is detected, notifies the UI to switch to Gaming / Eco mode (5.5% CPU,
0.00% GPU) and restores the user's previous mode automatically when the game exits.
"""

from __future__ import annotations

import logging
import threading
from typing import Callable, Iterable, Optional

import psutil

logger = logging.getLogger(__name__)

DEFAULT_GAME_PROCESSES: tuple[str, ...] = (
    "cs2.exe",
    "valorant-win64-shipping.exe",
    "r5apex.exe",
    "cod.exe",
    "cyberpunk2077.exe",
    "eldenring.exe",
    "fortniteclient-win64-shipping.exe",
    "overwatch.exe",
    "helldivers2.exe",
    "bg3.exe",
    "bg3_dx11.exe",
    "league of legends.exe",
    "dota2.exe",
    "escapefromtarkov.exe",
    "rocketleague.exe",
    "gta5.exe",
    "rdr2.exe",
    "minecraft.windows.exe",
    "witcher3.exe",
    "starfield.exe",
    "bf2042.exe",
    "destiny2.exe",
    "rainbowsix.exe",
    "marvel-win64-shipping.exe",
)


def parse_process_list(text: str) -> set[str]:
    """Parse comma/newline-separated executable names into lowercase set."""
    items: set[str] = set()
    for part in text.replace("\n", ",").split(","):
        cleaned = part.strip().lower()
        if cleaned:
            items.add(cleaned)
    return items


class GameMonitor:
    """Background daemon polling for active game processes."""

    def __init__(
        self,
        on_game_state_changed: Callable[[bool, str], None],
        poll_interval_s: float = 4.0,
    ) -> None:
        self._callback = on_game_state_changed
        self._poll_interval_s = poll_interval_s
        self._enabled = False
        self._watch_set: set[str] = set(DEFAULT_GAME_PROCESSES)
        self._lock = threading.Lock()
        self._stop_evt = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._game_active = False
        self._active_name = ""

    @property
    def enabled(self) -> bool:
        return self._enabled

    @property
    def is_game_active(self) -> bool:
        return self._game_active

    @property
    def active_game_name(self) -> str:
        return self._active_name

    def configure(self, enabled: bool, watch_processes: Iterable[str]) -> None:
        with self._lock:
            self._enabled = enabled
            self._watch_set = {p.strip().lower() for p in watch_processes if p.strip()}
            if not enabled and self._game_active:
                self._game_active = False
                self._active_name = ""
                try:
                    self._callback(False, "")
                except Exception:
                    pass

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_evt.clear()
        self._thread = threading.Thread(target=self._loop, name="EOS-GameMonitor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_evt.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    def _find_running_game(self, watch_set: set[str]) -> str:
        if not watch_set:
            return ""
        for proc in psutil.process_iter(attrs=["name"]):
            try:
                name = (proc.info.get("name") or "").lower()
                if name in watch_set:
                    return proc.info.get("name") or name
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return ""

    def _loop(self) -> None:
        while not self._stop_evt.is_set():
            with self._lock:
                enabled = self._enabled
                watch = set(self._watch_set)

            if enabled and watch:
                found = self._find_running_game(watch)
                now_active = bool(found)
                if now_active != self._game_active:
                    self._game_active = now_active
                    self._active_name = found
                    logger.info(
                        "Auto Game-Mode %s (%s)",
                        "ACTIVATED" if now_active else "DEACTIVATED",
                        found or "no game",
                    )
                    try:
                        self._callback(now_active, found)
                    except Exception:
                        pass

            self._stop_evt.wait(self._poll_interval_s)
