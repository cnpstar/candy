"""Global hotkey listener (F8 pause/resume, F9 one-shot analyze, F10 toggle overlay).

Strictly keyboard-listening only; never synthesizes mouse or keyboard input.
"""

from __future__ import annotations

from typing import Callable, Optional


class GlobalHotkeyManager:
    """Listens for F8 / F9 / F10 globally with safe headless fallback."""

    def __init__(
        self,
        on_toggle_pause: Callable[[], None],
        on_analyze_once: Callable[[], None],
        on_toggle_overlay: Callable[[], None],
    ) -> None:
        self._callbacks = {
            "<f8>": on_toggle_pause,
            "<f9>": on_analyze_once,
            "<f10>": on_toggle_overlay,
        }
        self._listener: Optional[object] = None
        self.active: bool = False

    def start(self) -> bool:
        try:
            from pynput import keyboard

            self._listener = keyboard.GlobalHotKeys(self._callbacks)
            self._listener.start()  # type: ignore[attr-defined]
            self.active = True
            return True
        except Exception:
            # Headless Linux or restricted input environment
            self._listener = None
            self.active = False
            return False

    def stop(self) -> None:
        if self._listener is not None:
            try:
                self._listener.stop()  # type: ignore[attr-defined]
            except Exception:
                pass
            self._listener = None
            self.active = False
