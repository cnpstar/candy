"""UI components: click-through overlay, ROI selector, mini board preview, control panel, and hotkeys."""

from .board_preview import BoardPreviewWidget
from .control_panel import ControlPanelWindow
from .hotkeys import GlobalHotkeyManager
from .overlay import OverlayWindow
from .roi_selector import ROISelectorDialog

__all__ = [
    "BoardPreviewWidget",
    "ControlPanelWindow",
    "GlobalHotkeyManager",
    "OverlayWindow",
    "ROISelectorDialog",
]
