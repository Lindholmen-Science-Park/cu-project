#!/usr/bin/env python3
"""
Regenerate sublayers/skandi_ov_materials_layer.usda.

The stadium payload is /root only, so Composer-list OmniPBR looks at
/World/Looks are outside payload scope and their MDL-relative maps
(./Concrete_Smooth/*.png) do not resolve on main_scene. This writes a Git
overlay that:

- references /World/Looks from LayerMaterialChanges.usd
- pins HTTPS map URLs parsed from each NVIDIA .mdl
- rebinds /root/... meshes onto /World/Skandinavium/...

Does not edit nucleus/. Run from repo root (Kit USD on PYTHONPATH, or this
script locates omni.usd.libs)::

    python scripts/generate_skandi_ov_materials_layer.py
    python scripts/generate_skandi_ov_materials_layer.py --dry-run

Hooked from pullnucleus.bat (after a successful pull) and runscripts.bat.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = REPO_ROOT / "kit-app-template-main" / "source" / "data"
STADIUM_WRAPPER = DATA_DIR / "Assets" / "Skandinavium" / "scandinavium_asset.usda"
MAIN_SCENE = DATA_DIR / "scenes" / "main_scene.usda"
OUTPUT_PATH = DATA_DIR / "scenes" / "sublayers" / "skandi_ov_materials_layer.usda"
SUBLAYER_REF = "@./sublayers/skandi_ov_materials_layer.usda@"

PAYLOAD_RE = re.compile(r"payload\s*=\s*@([^@]+)@")
MDL_TEX_RE = re.compile(r"(\w+)\s*:\s*texture_2d\(\s*\"(\./[^\"]+)\"")
LOOKS_ROOT = "/World/Looks"
# Local Collect MDLs (`./materials/Concrete_Smooth.mdl`) still need NVIDIA maps;
# OmniPBR looks for ./Concrete_Smooth/*.png next to the .mdl, not SubUSDs/textures/.
NVIDIA_MDL_URLS = {
    "Concrete_Smooth.mdl": "https://omniverse-content-production.s3.us-west-2.amazonaws.com/Materials/2023_2_1/Base/Masonry/Concrete_Smooth.mdl",
    "Stucco.mdl": "https://omniverse-content-production.s3.us-west-2.amazonaws.com/Materials/2023_2_1/Base/Masonry/Stucco.mdl",
    "Steel_Cast.mdl": "https://omniverse-content-production.s3.us-west-2.amazonaws.com/Materials/2023_2_1/Base/Metals/Steel_Cast.mdl",
    "Steel_Stainless.mdl": "https://omniverse-content-production.s3.us-west-2.amazonaws.com/Materials/2023_2_1/Base/Metals/Steel_Stainless.mdl",
    "Paint_Gloss.mdl": "https://omniverse-content-production.s3.us-west-2.amazonaws.com/Materials/2023_2_1/Base/Miscellaneous/Paint_Gloss.mdl",
    "Plastic.mdl": "https://omniverse-content-production.s3.us-west-2.amazonaws.com/Materials/2023_2_1/Base/Plastics/Plastic.mdl",
    "Dull_Glass.mdl": "https://omniverse-content-production.s3.us-west-2.amazonaws.com/Materials/2023_2_1/Base/Glass/Dull_Glass.mdl",
}


def _ensure_pxr() -> None:
    try:
        from pxr import Usd  # noqa: F401

        return
    except ImportError:
        pass
    cache = (
        REPO_ROOT
        / "kit-app-template-main"
        / "_build"
        / "windows-x86_64"
        / "release"
        / "extscache"
    )
    matches = sorted(cache.glob("omni.usd.libs-*")) if cache.is_dir() else []
    if not matches:
        raise SystemExit(
            "Could not import pxr. Run with Kit USD on PYTHONPATH, or build "
            "kit-app-template-main so extscache/omni.usd.libs-* exists."
        )
    lib = matches[-1]
    sys.path.insert(0, str(lib))
    os.environ["PATH"] = str(lib / "bin") + os.pathsep + os.environ.get("PATH", "")


def _usda_rel(from_file: Path, to_file: Path) -> str:
    rel = os.path.relpath(to_file, from_file.parent).replace("\\", "/")
    if not rel.startswith("."):
        rel = "./" + rel
    return rel


def _find_material_layer():
    from pxr import Sdf

    if not STADIUM_WRAPPER.is_file():
        return None
    text = STADIUM_WRAPPER.read_text(encoding="utf-8", errors="replace")
    match = PAYLOAD_RE.search(text)
    if not match:
        return None
    stadium_usd = (STADIUM_WRAPPER.parent / match.group(1)).resolve()
    if not stadium_usd.is_file():
        return None
    layer = Sdf.Layer.FindOrOpen(str(stadium_usd))
    if layer is None:
        return None
    for sl in layer.subLayerPaths:
        if "LayerMaterialChanges" in sl.replace("\\", "/"):
            resolved = Sdf.ComputeAssetPathRelativeToLayer(layer, sl)
            path = Path(resolved)
            if path.is_file():
                return path
    sibling = stadium_usd.parent / "LayerMaterialChanges.usd"
    return sibling if sibling.is_file() else None


def _walk_looks_and_binds(layer):
    from pxr import Sdf

    looks: list[tuple[str, str]] = []
    binds: list[tuple[str, str, str]] = []

    looks_spec = layer.GetPrimAtPath(LOOKS_ROOT)
    if looks_spec is not None:
        for child in looks_spec.nameChildren.values():
            shader = child.nameChildren.get("Shader")
            if shader is None:
                continue
            src = shader.attributes.get("info:mdl:sourceAsset")
            if src is not None and isinstance(src.default, Sdf.AssetPath) and src.default.path:
                looks.append((child.name, src.default.path))

    def walk_binds(spec):
        if not isinstance(spec, Sdf.PrimSpec):
            return
        path = str(spec.path)
        if path == LOOKS_ROOT or path.startswith(LOOKS_ROOT + "/"):
            return
        rel = spec.relationships.get("material:binding")
        if rel is not None and rel.targetPathList:
            tgts = list(rel.targetPathList.prependedItems) or list(
                rel.targetPathList.GetAddedOrExplicitItems()
            )
            if tgts:
                try:
                    bma = rel.GetInfo("bindMaterialAs") or "weakerThanDescendants"
                except Exception:
                    bma = "weakerThanDescendants"
                binds.append((path, str(tgts[0]), str(bma)))
        for child in spec.nameChildren.values():
            walk_binds(child)

    for root in layer.rootPrims.values():
        walk_binds(root)
    return looks, binds


def _nvidia_mdl_url(mdl_url: str) -> str:
    if mdl_url.startswith(("http://", "https://")):
        return mdl_url
    name = Path(mdl_url.replace("\\", "/")).name
    return NVIDIA_MDL_URLS.get(name, "")


def _fetch_mdl_maps(mdl_url: str, cache: dict[str, dict[str, str]]) -> dict[str, str]:
    if mdl_url in cache:
        return cache[mdl_url]
    maps: dict[str, str] = {}
    fetch_url = _nvidia_mdl_url(mdl_url)
    if not fetch_url:
        cache[mdl_url] = maps
        return maps
    try:
        req = urllib.request.Request(fetch_url, headers={"User-Agent": "goteverse-ov-materials"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            text = resp.read().decode("utf-8", errors="replace")
    except Exception as exc:
        print(f"  WARNING: could not fetch MDL {fetch_url}: {exc}")
        cache[mdl_url] = maps
        return maps
    base = fetch_url.rsplit("/", 1)[0]
    for name, rel in MDL_TEX_RE.findall(text):
        maps[name] = base + "/" + rel[2:]
    cache[mdl_url] = maps
    return maps


class _Node:
    def __init__(self) -> None:
        self.children: dict[str, _Node] = {}
        self.bind: tuple[str, str] | None = None

    def child(self, name: str) -> _Node:
        self.children.setdefault(name, _Node())
        return self.children[name]


def _emit_binds(node: _Node, indent: int, lines: list[str]) -> None:
    sp = "    " * indent
    for name, child in node.children.items():
        if child.bind:
            tgt, bma = child.bind
            lines.append(f'{sp}over "{name}" (')
            lines.append(f'{sp}    prepend apiSchemas = ["MaterialBindingAPI"]')
            lines.append(f"{sp})")
            lines.append(f"{sp}{{")
            lines.append(f"{sp}    rel material:binding = <{tgt}> (")
            lines.append(f'{sp}        bindMaterialAs = "{bma}"')
            lines.append(f"{sp}    )")
            _emit_binds(child, indent + 1, lines)
            lines.append(f"{sp}}}")
            lines.append("")
        else:
            lines.append(f'{sp}over "{name}"')
            lines.append(f"{sp}{{")
            _emit_binds(child, indent + 1, lines)
            lines.append(f"{sp}}}")
            lines.append("")


def write_layer(
    material_layer: Path,
    looks: list[tuple[str, str]],
    binds: list[tuple[str, str, str]],
    look_maps: dict[str, dict[str, str]],
    dest: Path,
) -> None:
    ref = _usda_rel(dest, material_layer)
    lines: list[str] = [
        "#usda 1.0",
        "(",
        '    defaultPrim = "World"',
        '    doc = "Auto-generated. OV OmniPBR Looks rebound onto /World/Skandinavium; HTTPS maps from each NVIDIA .mdl. Re-run: python scripts/generate_skandi_ov_materials_layer.py. Do not edit nucleus/."',
        "    metersPerUnit = 1",
        '    upAxis = "Y"',
        ")",
        "",
        'over "World"',
        "{",
        '    def Scope "Looks" (',
        f"        prepend references = @{ref}@</World/Looks>",
        "    )",
        "    {",
    ]
    for name, _url in looks:
        maps = look_maps.get(name) or {}
        if not maps:
            continue
        lines.append(f'        over "{name}"')
        lines.append("        {")
        lines.append('            over "Shader"')
        lines.append("            {")
        for input_name, url in maps.items():
            lines.append(f"                asset inputs:{input_name} = @{url}@")
        lines.append("            }")
        lines.append("        }")
        lines.append("")
    lines.append("    }")
    lines.append("")
    lines.append('    over "Skandinavium"')
    lines.append("    {")

    tree = _Node()
    for path, tgt, bma in binds:
        parts = [p for p in path.strip("/").split("/") if p]
        if not parts or parts[0] != "root":
            continue
        node = tree
        for part in parts[1:]:
            node = node.child(part)
        node.bind = (tgt, bma)
    _emit_binds(tree, 2, lines)
    lines.append("    }")
    lines.append("}")
    lines.append("")
    dest.write_text("\n".join(lines), encoding="utf-8")


def ensure_main_scene_sublayer() -> None:
    if not MAIN_SCENE.is_file():
        return
    text = MAIN_SCENE.read_text(encoding="utf-8")
    if SUBLAYER_REF in text:
        return
    needle = "    subLayers = [\n"
    if needle not in text:
        print(f"  WARNING: could not insert {SUBLAYER_REF} into {MAIN_SCENE.name}")
        return
    text = text.replace(needle, needle + f"        {SUBLAYER_REF},\n", 1)
    MAIN_SCENE.write_text(text, encoding="utf-8")
    print(f"  inserted {SUBLAYER_REF} on {MAIN_SCENE.name}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    _ensure_pxr()
    from pxr import Sdf

    material_layer = _find_material_layer()
    if material_layer is None:
        print(
            "WARNING: stadium LayerMaterialChanges.usd not found — skip OV material overlay. "
            f"Expected next to the payload in {STADIUM_WRAPPER}."
        )
        return 0

    layer = Sdf.Layer.FindOrOpen(str(material_layer))
    if layer is None:
        print(f"WARNING: could not open {material_layer}")
        return 0

    looks, binds = _walk_looks_and_binds(layer)
    print(f"Looks: {len(looks)}  binds: {len(binds)}  from {material_layer}")
    cache: dict[str, dict[str, str]] = {}
    look_maps: dict[str, dict[str, str]] = {}
    for name, url in looks:
        maps = _fetch_mdl_maps(url, cache)
        look_maps[name] = maps
        print(f"  {name}: {len(maps)} maps from {url.rsplit('/', 1)[-1]}")

    if args.dry_run:
        return 0

    write_layer(material_layer, looks, binds, look_maps, OUTPUT_PATH)
    print(f"wrote {OUTPUT_PATH}")
    ensure_main_scene_sublayer()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
