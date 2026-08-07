/** Weather & season picker — thin wrappers over `@icons/FigmaIcons`. */
import {
    SeasonLeafIcon,
    SeasonSnowflakeIcon,
    SeasonSunIcon,
    SeasonTulipIcon,
    SunOverHorizonIcon,
    WeatherFogIcon,
    WeatherRainIcon,
    type FigmaIconProps,
} from '@icons/FigmaIcons';

type WeatherIconProps = FigmaIconProps;

function withWeatherClass(className?: string) {
    const base = 'cu-weather-btn-icon cu-weather-btn-svg-html';
    return className ? `${base} ${className}` : base;
}

export const CloudSunIcon = (props: WeatherIconProps) => (
    <SunOverHorizonIcon className={withWeatherClass(props.className)} {...props} />
);

export const CloudRainIcon = (props: WeatherIconProps) => (
    <WeatherRainIcon className={withWeatherClass(props.className)} {...props} />
);

export const CloudFogIcon = (props: WeatherIconProps) => (
    <WeatherFogIcon className={withWeatherClass(props.className)} {...props} />
);

export const CloudSnowIcon = (props: WeatherIconProps) => (
    <SeasonSnowflakeIcon className={withWeatherClass(props.className)} {...props} />
);

export const SeasonSummerIcon = (props: WeatherIconProps) => (
    <SeasonSunIcon className={withWeatherClass(props.className)} {...props} />
);

export const SeasonSpringIcon = (props: WeatherIconProps) => (
    <SeasonTulipIcon className={withWeatherClass(props.className)} {...props} />
);

export const SeasonAutumnIcon = (props: WeatherIconProps) => (
    <SeasonLeafIcon className={withWeatherClass(props.className)} {...props} />
);

export const SeasonWinterIcon = (props: WeatherIconProps) => (
    <SeasonSnowflakeIcon className={withWeatherClass(props.className)} {...props} />
);
