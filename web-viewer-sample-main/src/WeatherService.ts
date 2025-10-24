/*
 * SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
 * SPDX-License-Identifier: LicenseRef-NvidiaProprietary
 *
 * NVIDIA CORPORATION, its affiliates and licensors retain all intellectual
 * property and proprietary rights in and to this material, related
 * documentation and any modifications thereto. Any use, reproduction,
 * disclosure or distribution of this material and related documentation
 * without an express license agreement from NVIDIA CORPORATION or
 * its affiliates is strictly prohibited.
 */

export interface WeatherData {
  temperature: number;
  condition: string;
  icon: string;
  description: string;
  city: string;
  isRaining: boolean;
  rainIntensity: number; // 0-1 scale for rain intensity
}

export class WeatherService {
  private static readonly GOTEBORG_COORDS = { lat: 57.7089, lon: 11.9746 };
  
  static async getCurrentWeather(): Promise<WeatherData> {
    try {
      const response = await fetch(
        `https://api.met.no/weatherapi/locationforecast/2.0/compact?lat=${this.GOTEBORG_COORDS.lat}&lon=${this.GOTEBORG_COORDS.lon}`,
        {
          headers: {
            'User-Agent': 'Göteborg-Weather-App/1.0 (contact@example.com)'
          }
        }
      );
      
      if (!response.ok) {
        throw new Error('Weather API request failed');
      }
      
      const data = await response.json();
      const current = data.properties.timeseries[0].data.instant.details;
      const nextHour = data.properties.timeseries[0].data.next_1_hours;
      
      const symbolCode = nextHour?.summary?.symbol_code || 'clearsky_day';
      const isRaining = this.isRainingCondition(symbolCode);
      const rainIntensity = this.getRainIntensity(symbolCode);
      
      return {
        temperature: Math.round(current.air_temperature),
        condition: this.mapCondition(symbolCode),
        icon: this.getWeatherIcon(symbolCode),
        description: this.getDescription(symbolCode),
        city: 'Göteborg',
        isRaining: isRaining,
        rainIntensity: rainIntensity
      };
    } catch (error) {
      console.error('Failed to fetch weather:', error);
      // Return default weather data
      return {
        temperature: 15,
        condition: 'clear',
        icon: '☀️',
        description: 'Clear sky',
        city: 'Göteborg',
        isRaining: false,
        rainIntensity: 0
      };
    }
  }
  
  private static isRainingCondition(symbolCode: string): boolean {
    const rainConditions = [
      'rain', 'heavyrain', 'lightrain', 'rainshowers_day', 'rainshowers_night',
      'lightrainshowers_day', 'lightrainshowers_night', 'heavyrainshowers_day', 'heavyrainshowers_night'
    ];
    return rainConditions.some(condition => symbolCode.includes(condition));
  }
  
  private static getRainIntensity(symbolCode: string): number {
    if (symbolCode.includes('heavyrain') || symbolCode.includes('heavyrainshowers')) {
      return 1.0; // Heavy rain
    } else if (symbolCode.includes('rain') || symbolCode.includes('rainshowers')) {
      return 0.7; // Moderate rain
    } else if (symbolCode.includes('lightrain') || symbolCode.includes('lightrainshowers')) {
      return 0.3; // Light rain
    }
    return 0; // No rain
  }
  
  private static mapCondition(symbolCode: string): string {
    if (symbolCode.includes('rain')) return 'rainy';
    if (symbolCode.includes('snow')) return 'snowy';
    if (symbolCode.includes('cloud')) return 'cloudy';
    if (symbolCode.includes('clear')) return 'clear';
    if (symbolCode.includes('fog')) return 'foggy';
    return 'clear';
  }
  
  private static getWeatherIcon(symbolCode: string): string {
    const iconMap: { [key: string]: string } = {
      'clearsky_day': '☀️',
      'clearsky_night': '🌙',
      'fair_day': '⛅',
      'fair_night': '☁️',
      'partlycloudy_day': '⛅',
      'partlycloudy_night': '☁️',
      'cloudy': '☁️',
      'rainshowers_day': '🌦️',
      'rainshowers_night': '🌧️',
      'rain': '🌧️',
      'heavyrain': '🌧️',
      'lightrainshowers_day': '🌦️',
      'lightrainshowers_night': '🌧️',
      'heavyrainshowers_day': '🌧️',
      'heavyrainshowers_night': '🌧️',
      'snow': '❄️',
      'heavysnow': '❄️',
      'snowshowers_day': '🌨️',
      'snowshowers_night': '🌨️',
      'fog': '🌫️',
      'lightrain': '🌦️'
    };
    
    return iconMap[symbolCode] || '☀️';
  }
  
  private static getDescription(symbolCode: string): string {
    const descriptions: { [key: string]: string } = {
      'clearsky_day': 'Clear sky',
      'clearsky_night': 'Clear sky',
      'fair_day': 'Fair weather',
      'fair_night': 'Fair weather',
      'partlycloudy_day': 'Partly cloudy',
      'partlycloudy_night': 'Partly cloudy',
      'cloudy': 'Cloudy',
      'rainshowers_day': 'Rain showers',
      'rainshowers_night': 'Rain showers',
      'rain': 'Rain',
      'heavyrain': 'Heavy rain',
      'lightrainshowers_day': 'Light rain showers',
      'lightrainshowers_night': 'Light rain showers',
      'heavyrainshowers_day': 'Heavy rain showers',
      'heavyrainshowers_night': 'Heavy rain showers',
      'snow': 'Snow',
      'heavysnow': 'Heavy snow',
      'snowshowers_day': 'Snow showers',
      'snowshowers_night': 'Snow showers',
      'fog': 'Fog',
      'lightrain': 'Light rain'
    };
    
    return descriptions[symbolCode] || 'Clear sky';
  }
}
