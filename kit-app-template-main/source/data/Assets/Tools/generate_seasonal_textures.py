"""
One-time offline tool: generate fall and winter texture variants
from the tree atlas embedded in VEG_10500_Traed_genericTree.usdz.

Run after pulling Nucleus data (pullnucleus.bat) so the USDZ is available.

Texture layout (4096x4096 RGBA):
  Left half  (x < 2048)  — bark / trunk  (keep untouched)
  Right half (x >= 2048) — leaf branch sprites on transparent bg

Fall  → hue-shift leaf pixels toward orange/red
Winter → zero the alpha on leaf region so leaves disappear

Usage:
    python generate_seasonal_textures.py
"""

import os
import sys
import zipfile
import numpy as np
from PIL import Image

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
# SCRIPT_DIR = .../source/data/Assets/Tools/
# Go up two levels to reach .../source/data/
DATA_DIR = os.path.normpath(os.path.join(SCRIPT_DIR, "..", ".."))
NUCLEUS_ASSETS = os.path.join(
    DATA_DIR, "nucleus", "city_tiles", "References", "Assets"
)
USDZ_PATH = os.path.join(NUCLEUS_ASSETS, "VEG_10500_Traed_genericTree.usdz")
OUT_DIR = os.path.join(NUCLEUS_ASSETS, "seasonal_textures")
TEX_NAME_IN_USDZ = "SubUSDs/textures/Maple_Red_Field_Color_dark.png"

SPLIT_X = 2048  # left = bark, right = leaves


def extract_texture() -> np.ndarray:
    """Extract the RGBA texture from the USDZ archive."""
    if not os.path.isfile(USDZ_PATH):
        print(f"ERROR: USDZ not found at {USDZ_PATH}")
        print("       Run pullnucleus.bat first to fetch Nucleus data.")
        sys.exit(1)
    with zipfile.ZipFile(USDZ_PATH, "r") as z:
        with z.open(TEX_NAME_IN_USDZ) as f:
            img = Image.open(f)
            img.load()
    return np.array(img.convert("RGBA"))


def make_fall(arr: np.ndarray) -> np.ndarray:
    """
    Hue-shift the leaf region to autumn orange / red.
    Only touches pixels on the right half that have alpha > 0.
    """
    out = arr.copy()
    right = out[:, SPLIT_X:]
    alpha = right[:, :, 3]
    mask = alpha > 0

    rgb_region = right[:, :, :3].astype(np.float32)
    r, g, b = rgb_region[:, :, 0], rgb_region[:, :, 1], rgb_region[:, :, 2]

    r_new = np.clip(r * 1.25 + 20, 0, 255)
    g_new = np.clip(g * 0.65 - 5, 0, 255)
    b_new = np.clip(b * 0.45, 0, 255)

    right[:, :, 0] = np.where(mask, r_new, right[:, :, 0]).astype(np.uint8)
    right[:, :, 1] = np.where(mask, g_new, right[:, :, 1]).astype(np.uint8)
    right[:, :, 2] = np.where(mask, b_new, right[:, :, 2]).astype(np.uint8)

    out[:, SPLIT_X:] = right
    return out


def make_winter(arr: np.ndarray) -> np.ndarray:
    """Zero the alpha on the right half so leaf geometry disappears."""
    out = arr.copy()
    out[:, SPLIT_X:, 3] = 0
    return out


def save(arr: np.ndarray, name: str) -> str:
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, name)
    Image.fromarray(arr).save(path, optimize=True)
    size_mb = os.path.getsize(path) / (1024 * 1024)
    print(f"  Saved {name} ({size_mb:.1f} MB)")
    return path


def main():
    print("Extracting texture from USDZ …")
    original = extract_texture()
    print(f"  Shape: {original.shape}, dtype: {original.dtype}")

    print("Generating fall variant …")
    fall = make_fall(original)
    save(fall, "Maple_Red_Field_Color_dark_fall.png")

    print("Generating winter variant …")
    winter = make_winter(original)
    save(winter, "Maple_Red_Field_Color_dark_winter.png")

    print("Saving original (summer) copy …")
    save(original, "Maple_Red_Field_Color_dark.png")

    print(f"Done. Output: {OUT_DIR}")


if __name__ == "__main__":
    main()
