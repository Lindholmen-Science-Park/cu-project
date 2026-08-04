"""Wire Cesium Ion token apply on Composer stage events."""

from .cesium_ion_token import apply_cesium_ion_token_from_env, configure_cesium_ion_token_from_env


class ComposerCesiumTokenSetup:
    def __init__(self):
        self._sub = None
        self._applied = False

    def start(self) -> None:
        configure_cesium_ion_token_from_env()
        try:
            import omni.usd

            usd_context = omni.usd.get_context()
            self._sub = usd_context.get_stage_event_stream().create_subscription_to_pop(
                self._on_stage_event,
                name="younite.usd_composer_setup_extension.cesium_token",
            )
            if usd_context.get_stage_state() == omni.usd.StageState.OPENED:
                self.apply_if_needed()
        except Exception as e:
            print(f"[cesium_ion_token] composer stage listener failed: {e}")

    def shutdown(self) -> None:
        self._sub = None

    def _on_stage_event(self, event) -> None:
        import omni.usd

        if event.type == int(omni.usd.StageEventType.ASSETS_LOADED):
            self.apply_if_needed()

    def apply_if_needed(self) -> None:
        if self._applied:
            return
        try:
            if apply_cesium_ion_token_from_env(reload_tileset=True):
                self._applied = True
        except Exception as e:
            print(f"[cesium_ion_token] composer apply failed: {e}")
