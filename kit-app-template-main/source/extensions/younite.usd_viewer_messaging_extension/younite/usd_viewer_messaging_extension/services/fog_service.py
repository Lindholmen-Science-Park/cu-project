import carb
import omni.kit.app as kit_app


class FogService:
    """Controls both RTX Fog and Simple Fog post-process if available.

    Strategy:
    - Attempt to enable a post-process fog extension when present
    - Write Simple Fog settings if keys exist
    - Always also set RTX Fog settings as a fallback
    """

    def __init__(self):
        self._init_extensions()

    def _init_extensions(self):
        try:
            app = kit_app.get_app()
            ext_mgr = app.get_extension_manager()
            # Best-effort: enable common fog/post-process extensions if present
            for ext_name in (
                "omni.kit.postprocess.fog",
                "omni.kit.postprocess.core",
                "omni.kit.post.fx",
            ):
                try:
                    if hasattr(ext_mgr, "get_extension_path") and ext_mgr.get_extension_path(ext_name):
                        ext_mgr.set_extension_enabled_immediate(ext_name, True)
                except Exception:
                    pass
        except Exception:
            pass

    def set_fog(self, *, enabled: bool, intensity: float, mode: str = "auto"):
        """Set fog values.

        mode: "simple" | "rtx" | "auto"
        intensity: 0..1 expected from UI
        """
        settings = carb.settings.get_settings()

        # Clamp intensity
        try:
            if intensity is None:
                intensity = 0.0
            intensity = max(0.0, min(1.0, float(intensity)))
        except Exception:
            intensity = 0.0

        # Try Simple Fog (multiple known/likely keys across builds)
        if mode in ("simple", "auto"):
            self._try_set_simple_fog(settings, enabled, intensity)

        # Always set RTX Fog too (fallback or in addition)
        if mode in ("rtx", "auto"):
            try:
                settings.set("/rtx/fog/enabled", bool(enabled))
                settings.set("/rtx/fog/fogColorIntensity", float(intensity))
            except Exception:
                pass

    def _try_set_simple_fog(self, settings, enabled: bool, intensity: float):
        """Attempt to set simple fog across a few potential settings paths.

        Keys vary between builds; we best-effort set multiple candidates.
        """
        candidates = [
            # Common post-process simple fog toggles/intensity
            ("/app/postprocess/simpleFog/enabled", bool(enabled)),
            ("/app/postprocess/simpleFog/intensity", float(intensity)),
            # Alternate post-process namespaces
            ("/rtx/post/processing/simpleFog/enabled", bool(enabled)),
            ("/rtx/post/processing/simpleFog/intensity", float(intensity)),
            # Some builds group under kit.postprocess.fog
            ("/exts/omni.kit.postprocess.fog/enabled", bool(enabled)),
            ("/exts/omni.kit.postprocess.fog/intensity", float(intensity)),
        ]
        for key, value in candidates:
            try:
                settings.set(key, value)
            except Exception:
                pass


