import carb


class FogService:
    """Controls both RTX Fog and Simple Fog post-process if available."""

    def __init__(self):
        self._init_extensions()

    def _init_extensions(self):
        try:
            # Centralized in StageCore runtime config
            from younite.usd_viewer_stage_core_extension.runtime_config_service import enable_fog_extensions
            enable_fog_extensions()
        except Exception as e:
            print(f"[fog] Error initializing fog extensions: {e}")

    def set_fog(self, *, enabled: bool, intensity: float, mode: str = "auto"):
        settings = carb.settings.get_settings()

        try:
            if intensity is None:
                intensity = 0.0
            intensity = max(0.0, min(1.0, float(intensity)))
        except Exception:
            intensity = 0.0

        if mode in ("simple", "auto"):
            self._try_set_simple_fog(settings, enabled, intensity)

        if mode in ("rtx", "auto"):
            try:
                settings.set("/rtx/fog/enabled", bool(enabled))
                settings.set("/rtx/fog/fogColorIntensity", float(intensity))
            except Exception:
                pass

    def _try_set_simple_fog(self, settings, enabled: bool, intensity: float):
        candidates = [
            ("/app/postprocess/simpleFog/enabled", bool(enabled)),
            ("/app/postprocess/simpleFog/intensity", float(intensity)),
            ("/rtx/post/processing/simpleFog/enabled", bool(enabled)),
            ("/rtx/post/processing/simpleFog/intensity", float(intensity)),
            ("/exts/omni.kit.postprocess.fog/enabled", bool(enabled)),
            ("/exts/omni.kit.postprocess.fog/intensity", float(intensity)),
            ("/exts/omni.kit.simplefog/enabled", bool(enabled)),
            ("/exts/omni.kit.simplefog/intensity", float(intensity)),
            ("/rtx/simpleFog/enabled", bool(enabled)),
            ("/rtx/simpleFog/intensity", float(intensity)),
        ]
        for key, value in candidates:
            try:
                settings.set(key, value)
            except Exception:
                pass

