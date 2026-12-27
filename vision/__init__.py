"""Vision pipeline for Candy Crush Saga screen capture, grid detection, and cell classification."""

from .calibration import CalibrationConfig, CalibrationManager
from .capture import ROI, ScreenCapturer
from .classifier import CellClassifier, TemplateBank, VisionPipeline
from .grid import GridDetector, GridGeometry
from .stability import StabilityGate, StabilityStatus

__all__ = [
    "ROI",
    "CalibrationConfig",
    "CalibrationManager",
    "CellClassifier",
    "GridDetector",
    "GridGeometry",
    "ScreenCapturer",
    "StabilityGate",
    "StabilityStatus",
    "TemplateBank",
    "VisionPipeline",
]
