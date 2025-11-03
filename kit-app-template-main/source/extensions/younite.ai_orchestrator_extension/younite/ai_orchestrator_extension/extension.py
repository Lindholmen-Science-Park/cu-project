import omni.ext
import carb
import carb.eventdispatcher

from .orchestrator import AIOrchestrator


class Extension(omni.ext.IExt):
    """AI Orchestrator extension startup/shutdown"""

    def on_startup(self):
        try:
            print("[AI] Orchestrator starting up")
            self._orchestrator = AIOrchestrator()
            self._orchestrator.start()
            print("[AI] Orchestrator started")
        except Exception as e:
            print(f"[AI] Orchestrator startup error: {e}")

    def on_shutdown(self):
        try:
            if hasattr(self, "_orchestrator") and self._orchestrator:
                self._orchestrator.shutdown()
                self._orchestrator = None
        except Exception:
            pass


