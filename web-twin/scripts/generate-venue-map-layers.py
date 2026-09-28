#!/usr/bin/env python3
"""Split the embedded Venue Map raster into corridor/mask/foreground layers."""

from __future__ import annotations

import base64
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "src/features/venue/assets"
SOURCE = ASSETS / "venue_map.svg"


def run(*args: str) -> None:
    subprocess.run(args, check=True)


def embedded_png(image_path: Path) -> str:
    return base64.b64encode(image_path.read_bytes()).decode("ascii")


def wrapper(image_path: Path) -> str:
    image_data = embedded_png(image_path)
    return f'''<svg width="390" height="328" viewBox="0 0 390 328" xmlns="http://www.w3.org/2000/svg">
  <image x="15" y="16" width="359" height="288" preserveAspectRatio="none" href="data:image/png;base64,{image_data}"/>
</svg>
'''


def main() -> None:
    source = SOURCE.read_text()
    encoded = re.search(r"base64,([^\"<]+)", source)
    if not encoded:
        raise RuntimeError("venue_map.svg does not contain an embedded PNG")
    with tempfile.TemporaryDirectory() as temp_dir:
        temp = Path(temp_dir)
        original = temp / "original.png"
        grayscale_mask = temp / "mask-gray.png"
        alpha_mask = temp / "mask-alpha.png"
        original.write_bytes(base64.b64decode(encoded.group(1)))

        # Corridors are the neutral light-grey pixels around #E0E0E0. The
        # low-chroma condition avoids selecting coloured seating/POI regions.
        condition = "a>0.1&&r>0.82&&r<0.93&&abs(r-g)<0.025&&abs(g-b)<0.025"
        run("magick", str(original), "-fx", f"{condition}?1:0", str(grayscale_mask))
        # The ice/arena interior contains the same light grey as the concourse.
        # Remove its connected component from a seed point in the arena centre;
        # unlike an estimated ellipse, this follows the actual raster boundary.
        run(
            "magick", str(grayscale_mask), "-fill", "black",
            "-draw", "color 570,458 floodfill", str(grayscale_mask),
        )
        # Remove the remaining inner apron, but keep this exclusion tight to
        # the seating bowl so the visible concourse is not cut away.
        run(
            "magick", str(grayscale_mask), "-fill", "black",
            "-draw", "ellipse 570,458 330,215 0,360", str(grayscale_mask),
        )
        run(
            "magick", str(grayscale_mask), "-alpha", "copy", "-channel", "RGB",
            "-fill", "white", "-colorize", "100", str(alpha_mask),
        )
        run(
            "magick", str(original), str(alpha_mask),
            "-compose", "CopyOpacity", "-composite", str(ASSETS / "venue_map_corridors.png"),
        )
        run(
            "magick", str(original), str(alpha_mask),
            "-compose", "DstOut", "-composite", str(ASSETS / "venue_map_foreground.png"),
        )
        run("magick", str(alpha_mask), str(ASSETS / "venue_map_corridor_mask.png"))

    corridor_png = ASSETS / "venue_map_corridors.png"
    foreground_png = ASSETS / "venue_map_foreground.png"
    mask_png = ASSETS / "venue_map_corridor_mask.png"
    (ASSETS / "venue_map_corridors.svg").write_text(wrapper(corridor_png))
    (ASSETS / "venue_map_foreground.svg").write_text(wrapper(foreground_png))
    (ASSETS / "venue_map_corridor_mask.svg").write_text(wrapper(mask_png))
    corridor_data = embedded_png(corridor_png)
    foreground_data = embedded_png(foreground_png)
    (ASSETS / "venue_map_layers.svg").write_text(
        f'''<svg width="390" height="328" viewBox="0 0 390 328" xmlns="http://www.w3.org/2000/svg">
  <g id="corridors"><image x="15" y="16" width="359" height="288" preserveAspectRatio="none" href="data:image/png;base64,{corridor_data}"/></g>
  <g id="sensor-overlays"/>
  <g id="foreground"><image x="15" y="16" width="359" height="288" preserveAspectRatio="none" href="data:image/png;base64,{foreground_data}"/></g>
</svg>
'''
    )


if __name__ == "__main__":
    main()
