"""NAM path resolver uyumluluk katmanı; eşlemeler asset_registry'dedir."""
from __future__ import annotations

from pathlib import Path

import asset_registry

CAPTURE_MAP = asset_registry.CAPTURE_MAP
AMP_DEMO_KEYS = asset_registry.AMP_DEMO_KEYS


def models_dir() -> Path:
    return asset_registry.models_dir()


def demo_models_dir() -> Path:
    return asset_registry.demo_models_dir()


def resolve_capture(amp_name: str) -> Path:
    return asset_registry.resolve_capture(amp_name)


def capture_gear_type(path) -> str:
    return asset_registry.capture_gear_type(path)
