import carb


class WeatherService:
    """Thin wrapper around WeatherEffectsManager living in physics extension.

    We keep the implementation there but expose a clean service API here.
    """

    def __init__(self):
        # Weather effects disabled for now; can be reintroduced later
        self._manager = None

    def handle_weather(self, weather_payload: dict):
        if not self._manager:
            return
        try:
            self._manager.handle_weather_request(weather_payload or {})
        except Exception as e:
            carb.log_error(f"WeatherService error: {e}")


