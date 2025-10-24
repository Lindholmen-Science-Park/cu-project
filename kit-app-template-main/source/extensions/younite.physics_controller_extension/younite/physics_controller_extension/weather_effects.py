"""
Weather Effects Handler for Omniverse
Handles real weather data display and basic weather information
"""

from typing import Dict, Any, Optional


class WeatherEffectsManager:
    def __init__(self, controller=None):
        self._controller = controller
        self._current_weather = None
        
    def handle_weather_request(self, weather_data: Dict[str, Any]):
        """Handle weather data requests from the web viewer"""
        try:
            print(f"🌤️ Weather Effects: Received weather data: {weather_data}")
            
            # Store current weather data for display
            self._current_weather = weather_data
            
            # Log weather information
            temperature = weather_data.get('temperature', 15.0)
            condition = weather_data.get('condition', 'clear')
            humidity = weather_data.get('humidity', 50.0)
            wind_speed = weather_data.get('wind_speed', 0.0)
            
            print(f"🌤️ Current Weather: {condition}, {temperature}°C, Humidity: {humidity}%, Wind: {wind_speed} km/h")
                
        except Exception as e:
            print(f"❌ Weather Effects Error: {e}")
            import traceback
            print(f"Traceback: {traceback.format_exc()}")
    
    def get_weather_status(self):
        """Get current weather data"""
        return {
            'current_weather': self._current_weather,
            'has_weather_data': self._current_weather is not None
        }