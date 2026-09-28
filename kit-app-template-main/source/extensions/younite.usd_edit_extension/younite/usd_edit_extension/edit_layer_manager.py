"""
Shared edit layer manager: creates / loads / saves the persistent
usd_edits.usda sublayer used by both vertex editing and prim transforms.
"""

import os

EDIT_LAYER_FILENAME = "usd_edits.usda"
EDIT_LAYER_SUBDIR = "sublayers"


def _get_stage():
    try:
        import omni.usd
        ctx = omni.usd.get_context()
        return ctx.get_stage() if ctx else None
    except Exception:
        return None


def resolve_layer_filesystem_path(layer, stage=None) -> str:
    """Absolute on-disk path for a non-anonymous ``Sdf.Layer`` (or ``""``)."""
    if layer is None or layer.anonymous:
        return ""

    path = str(getattr(layer, "realPath", "") or "").strip()
    if path:
        return os.path.normpath(path)

    ident = str(layer.identifier or "").strip()
    if ident.startswith("@") and ident.endswith("@"):
        ident = ident[1:-1]
    ident = ident.replace("\\", "/")
    if os.path.isabs(ident):
        return os.path.normpath(ident)

    if stage is None:
        stage = _get_stage()
    if stage:
        root_layer = stage.GetRootLayer()
        if root_layer and root_layer.realPath:
            root_dir = os.path.dirname(root_layer.realPath)
            rel = ident.lstrip("./")
            return os.path.normpath(os.path.join(root_dir, rel))

    return os.path.normpath(ident) if ident else ""


def save_layer_to_disk(layer, stage=None) -> bool:
    """Persist *layer* to its resolved filesystem path.

    Exports to a ``*.usda.tmp`` sibling then ``os.replace`` into place so
    Windows / open editors do not trigger USD emergency files like
    ``user_edits_layer.cqwxxf`` when in-place ``Save()`` / ``Export(path)`` fails.
    """
    if layer is None or layer.anonymous:
        return False
    tmp_path = ""
    try:
        abs_path = os.path.abspath(resolve_layer_filesystem_path(layer, stage=stage))
        if not abs_path:
            print(f"[usd_edit] save failed: no path for layer {layer.identifier!r}")
            return False

        parent = os.path.dirname(abs_path)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent, exist_ok=True)

        tmp_path = abs_path + ".tmp"
        if os.path.isfile(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass

        if not layer.Export(tmp_path):
            print(f"[usd_edit] Export failed: {tmp_path}")
            return False

        os.replace(tmp_path, abs_path)
        tmp_path = ""
        print(f"[usd_edit] saved layer: {abs_path}")
        return True
    except Exception as exc:
        print(f"[usd_edit] save_layer_to_disk error: {exc}")
        return False
    finally:
        if tmp_path and os.path.isfile(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


class EditLayerManager:
    def __init__(self):
        self._edit_layer = None

    @property
    def edit_layer(self):
        return self._edit_layer

    def get_edit_layer_path(self):
        stage = _get_stage()
        if not stage:
            return None
        root_layer = stage.GetRootLayer()
        if not root_layer or not root_layer.realPath:
            return None
        root_dir = os.path.dirname(root_layer.realPath)
        return os.path.join(root_dir, EDIT_LAYER_SUBDIR, EDIT_LAYER_FILENAME).replace("\\", "/")

    def ensure_edit_layer(self):
        """Find or create the edit sublayer and insert it into the stage."""
        if self._edit_layer:
            return self._edit_layer

        from pxr import Sdf

        stage = _get_stage()
        if not stage:
            return None

        edit_path = self.get_edit_layer_path()
        if not edit_path:
            return None

        edit_layer = Sdf.Layer.FindOrOpen(edit_path)
        if not edit_layer:
            edit_layer = Sdf.Layer.CreateNew(edit_path)
            print(f"[usd_edit] created edit layer: {edit_path}")

        root_layer = stage.GetRootLayer()
        rel_path = "./" + EDIT_LAYER_SUBDIR + "/" + EDIT_LAYER_FILENAME
        paths = list(root_layer.subLayerPaths)
        if rel_path not in paths and edit_path not in paths:
            root_layer.subLayerPaths.insert(0, rel_path)
            print("[usd_edit] inserted edit sublayer into stage")

        self._edit_layer = edit_layer
        return edit_layer

    def load_existing_edit_layer(self):
        """Called on startup to auto-load an existing edit sublayer if present."""
        edit_path = self.get_edit_layer_path()
        if not edit_path:
            return
        if os.path.exists(edit_path):
            self.ensure_edit_layer()
            print(f"[usd_edit] auto-loaded edit layer: {edit_path}")

    def save_layer(self):
        """Persist the edit layer to disk."""
        if self._edit_layer:
            save_layer_to_disk(self._edit_layer)

    def clear_layer(self):
        """Erase all content from the edit layer and save."""
        if self._edit_layer:
            self._edit_layer.Clear()
            save_layer_to_disk(self._edit_layer)
            print("[usd_edit] edit layer cleared (hard reset)")

    @property
    def has_edit_layer_file(self) -> bool:
        edit_path = self.get_edit_layer_path()
        return edit_path is not None and os.path.exists(edit_path)
