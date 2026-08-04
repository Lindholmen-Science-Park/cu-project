"""Composer window layout loading."""

from pathlib import Path

import carb
import omni.kit.app
from omni.kit.quicklayout import QuickLayout

DATA_PATH = Path(
    carb.tokens.get_tokens_interface().resolve("${younite.usd_composer_setup_extension}")
)


async def load_layout(layout_file: str, keep_windows_open: bool = False) -> None:
    """Load a layout file after a short delay (avoids mainwindow race)."""
    try:
        for _ in range(3):
            await omni.kit.app.get_app().next_update_async()
        QuickLayout.load_file(layout_file, keep_windows_open)
    except Exception:
        QuickLayout.load_file(layout_file)
