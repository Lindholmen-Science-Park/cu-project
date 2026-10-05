/**
 * Canonical Figma glyph registry — component names match Figma layer names
 * (snake_case → PascalCase). One SVG file per glyph under `@icons/figma/`.
 */
import React from 'react';
import {
    CuSvgFromRaw,
    FIGMA_BOOKMARK_ARROW_ICON_PX,
    FIGMA_BOOKMARK_CARD_RIBBON_HEIGHT_PX,
    FIGMA_BOOKMARK_CARD_RIBBON_WIDTH_PX,
    FIGMA_CHECKED_BOX_ICON_CONTAINER_PX,
    FIGMA_FONT_SIZE_ICON_CONTAINER_PX,
    FIGMA_ICON_CONTAINER_PX,
    FIGMA_EVENT_CALENDAR_WIDTH_PX,
    FIGMA_EVENT_CALENDAR_HEIGHT_PX,
    FIGMA_SEARCH_CARD_ICON_PX,
    FIGMA_MENU_ACTION_ICON_PX,
    FIGMA_SENSORY_MODE_ICON_PX,
} from './cuSvgFromRaw';
import personWalkingRaw from '@icons/figma/person_walking.svg?raw';
import wheelchairMovingRaw from '@icons/figma/wheelchair_moving.svg?raw';
import destinationRaw from '@icons/figma/destination.svg?raw';
import inverseRaw from '@icons/figma/inverse.svg?raw';
import directionsRaw from '@icons/figma/directions.svg?raw';
import teleportMeRaw from '@icons/figma/Teleport me.svg?raw';
import navigationRaw from '@icons/figma/navigation.svg?raw';
import navigationIntroRaw from '@icons/figma/navigation_intro.svg?raw';
import locationPinRaw from '@icons/figma/location_pin.svg?raw';
import playRaw from '@icons/figma/play.svg?raw';
import pauseRaw from '@icons/figma/pause.svg?raw';
import durationRaw from '@icons/figma/duration.svg?raw';
import hourglassDurationRaw from '@icons/figma/hourglass-duration.svg?raw';
import distanceRaw from '@icons/figma/distance.svg?raw';
import arrowTurnLeftRaw from '@icons/figma/arrow_turn_left.svg?raw';
import arrowTurnRightRaw from '@icons/figma/arrow_turn_right.svg?raw';
import crossRaw from '@icons/figma/cross.svg?raw';
import cross02Raw from '@icons/figma/cross_02.svg?raw';
import personWalkingOutRaw from '@icons/figma/person_walking_out.svg?raw';
import feedbackRaw from '@icons/figma/feedback.svg?raw';
import funnelRaw from '@icons/figma/funnel.svg?raw';
import checkedBoxRaw from '@icons/figma/checked_box.svg?raw';
import boxUncheckedRaw from '@icons/figma/box_unchecked.svg?raw';
import clockRaw from '@icons/figma/clock.svg?raw';
import chatRaw from '@icons/figma/chat.svg?raw';
import whatsappRaw from '@icons/figma/whatsapp.svg?raw';
import mailRaw from '@icons/figma/mail.svg?raw';
import messengerFacebookRaw from '@icons/figma/messenger_facebook.svg?raw';
import copyRaw from '@icons/figma/copy.svg?raw';
import binRaw from '@icons/figma/bin.svg?raw';
import exportRaw from '@icons/figma/export.svg?raw';
import mainMenuBarsRaw from '@icons/figma/main_menu_bars.svg?raw';
import menuSearchRaw from '@icons/figma/menu_search.svg?raw';
import menuVenueMapRaw from '@icons/figma/menu_venue_map.svg?raw';
import menuBookmarkRaw from '@icons/figma/menu_bookmark.svg?raw';
import menuSettingsRaw from '@icons/figma/menu_settings.svg?raw';
import settingsRaw from '@icons/figma/settings.svg?raw';
import globeLanguageRaw from '@icons/figma/globe_language.svg?raw';
import caretUpRaw from '@icons/figma/caret_up.svg?raw';
import caretDownRaw from '@icons/figma/caret_down.svg?raw';
import fontSizeSmallRaw from '@icons/figma/font_size_small.svg?raw';
import fontSizeBigRaw from '@icons/figma/font_size_big.svg?raw';
import volumeMuteRaw from '@icons/figma/volume_mute.svg?raw';
import volumeOnRaw from '@icons/figma/volume_on.svg?raw';
import cameraHeightLowRaw from '@icons/figma/camera_height_low.svg?raw';
import cameraHeightHighRaw from '@icons/figma/camera_height_high.svg?raw';
import moonRaw from '@icons/figma/moon.svg?raw';
import sunHorizonRaw from '@icons/figma/sun_horizon.svg?raw';
import narrationOnRaw from '@icons/figma/narration_on.svg?raw';
import narrationOffRaw from '@icons/figma/narration_off.svg?raw';
import logoRaw from '@icons/figma/logo.svg?raw';
import quickSettingsRaw from '@icons/figma/quick_settings.svg?raw';
import overviewRaw from '@icons/figma/overview.svg?raw';
import searchRaw from '@icons/figma/search.svg?raw';
import microphoneRaw from '@icons/figma/microphone.svg?raw';
import bookmarkRaw from '@icons/figma/bookmark.svg?raw';
import bookmarkCardRibbonRaw from '@icons/figma/bookmark_card_ribbon.svg?raw';
import reorderRaw from '@icons/figma/reorder.svg?raw';
import dragHandleRaw from '@icons/figma/drag_handle.svg?raw';
import editRaw from '@icons/figma/edit.svg?raw';
import checkMarkRaw from '@icons/figma/check_mark.svg?raw';
import arrowLeftRaw from '@icons/figma/arrow_left.svg?raw';
import arrowRightRaw from '@icons/figma/arrow_right.svg?raw';
import backReverseRaw from '@icons/figma/back_reverse.svg?raw';
import weatherRainRaw from '@icons/figma/weather_rain.svg?raw';
import weatherFogRaw from '@icons/figma/weather_fog.svg?raw';
import seasonSnowflakeRaw from '@icons/figma/season_snowflake.svg?raw';
import seasonSunRaw from '@icons/figma/season_sun.svg?raw';
import seasonTulipRaw from '@icons/figma/season_tulip.svg?raw';
import seasonLeafRaw from '@icons/figma/season_leaf.svg?raw';
import sunOverHorizonRaw from '@icons/figma/sun_over_horizon.svg?raw';
import moonStarsRaw from '@icons/figma/moon_stars.svg?raw';
import eventCalendarRaw from '@icons/figma/event_calendar.svg?raw';
import unisexToiletsRaw from '@icons/figma/unisex_toilets.svg?raw';
import accessibleToiletsRaw from '@icons/figma/accessible_toilets.svg?raw';
import maleToiletsRaw from '@icons/figma/male_toilets.svg?raw';
import femaleToiletsRaw from '@icons/figma/female_toilets.svg?raw';
import changingTableRaw from '@icons/figma/changing_table.svg?raw';
import kioskRaw from '@icons/figma/kiosk.svg?raw';
import elevatorRaw from '@icons/figma/elevator.svg?raw';
import emergencyExitsRaw from '@icons/figma/emergency_exits.svg?raw';
import ticketRaw from '@icons/figma/ticket.svg?raw';
import quietAreaRaw from '@icons/figma/quiet_area.svg?raw';
import creditCardRaw from '@icons/figma/credit_card.svg?raw';
import cleanRaw from '@icons/figma/clean.svg?raw';
import toiletSeatRaw from '@icons/figma/toilet_seat.svg?raw';
import cardFindSeatRaw from '@icons/figma/card_find_seat.svg?raw';
import cardQuietAreaRaw from '@icons/figma/card_quiet_area.svg?raw';
import cardUnisexToiletsRaw from '@icons/figma/card_unisex_toilets.svg?raw';
import skipRaw from '@icons/figma/skip.svg?raw';
import captionsRaw from '@icons/figma/captions.svg?raw';
import videoBookRaw from '@icons/figma/video_book.svg?raw';
import videoBookMenuChaptersRaw from '@icons/figma/video_book_menu_chapters.svg?raw';
import videoBookMenuPlayerRaw from '@icons/figma/video_book_menu_player.svg?raw';
import video360Raw from '@icons/figma/360_video.svg?raw';
import headphonesRaw from '@icons/figma/headphones.svg?raw';
import headphonesMediaPlayerRaw from '@icons/figma/headphones_media_player.svg?raw';
import rotate3dGyroRaw from '@icons/figma/rotate_3d_gyro.svg?raw';
import playbackSpeedTurtleRaw from '@icons/figma/playback_speed_turtle.svg?raw';
import playbackSpeedRabbitRaw from '@icons/figma/playback_speed_rabbit.svg?raw';
import loudRaw from '@icons/figma/loud.svg?raw';
import layersRaw from '@icons/figma/layers.svg?raw';
import crowdRaw from '@icons/figma/crowd.svg?raw';

export type FigmaIconProps = {
    width?: number | string;
    height?: number | string;
    fit?: 'fill' | 'contain';
} & React.HTMLAttributes<HTMLSpanElement>;

function figmaIcon(
    raw: string,
    defaultClassName: string,
    {
        className,
        width = FIGMA_ICON_CONTAINER_PX,
        height = FIGMA_ICON_CONTAINER_PX,
        fit,
        ...rest
    }: FigmaIconProps,
) {
    return (
        <CuSvgFromRaw
            raw={raw}
            className={className ? `${defaultClassName} ${className}` : defaultClassName}
            width={width}
            height={height}
            fit={fit}
            {...rest}
        />
    );
}

// —— Navigation / directions ——
export function PersonWalkingIcon(props: FigmaIconProps) {
    return figmaIcon(personWalkingRaw, 'figma-icon figma-icon--person_walking', props);
}

export function WheelchairMovingIcon(props: FigmaIconProps) {
    return figmaIcon(wheelchairMovingRaw, 'figma-icon figma-icon--wheelchair_moving', props);
}

export function DestinationIcon(props: FigmaIconProps) {
    return figmaIcon(destinationRaw, 'figma-icon figma-icon--destination', props);
}

export function InverseIcon(props: FigmaIconProps) {
    return figmaIcon(inverseRaw, 'figma-icon figma-icon--inverse', props);
}

export function DirectionsIcon(props: FigmaIconProps) {
    return figmaIcon(directionsRaw, 'figma-icon figma-icon--directions', props);
}

/** Find my seat — “Teleport me” pill. Artboard is 20×20; lemon via parent CSS. */
export function TeleportMeIcon(props: FigmaIconProps) {
    return figmaIcon(teleportMeRaw, 'figma-icon figma-icon--teleport-me', props);
}

/** Start navigation CTA — circle compass. */
export function NavigationIcon(props: FigmaIconProps) {
    return figmaIcon(navigationRaw, 'figma-icon figma-icon--navigation', props);
}

/** Onboarding “How do I navigate?” — distinct intro artwork. */
export function NavigationIntroIcon(props: FigmaIconProps) {
    return figmaIcon(navigationIntroRaw, 'figma-icon figma-icon--navigation_intro', props);
}

export function LocationPinIcon(props: FigmaIconProps) {
    return figmaIcon(locationPinRaw, 'figma-icon figma-icon--location_pin', props);
}

// —— Wayfinding card ——
export function PlayIcon(props: FigmaIconProps) {
    return figmaIcon(playRaw, 'figma-icon figma-icon--play', props);
}

export function PauseIcon(props: FigmaIconProps) {
    return figmaIcon(pauseRaw, 'figma-icon figma-icon--pause', props);
}

// —— Rich media (videobook / 360° / spatial sound) ——
export function SkipIcon(props: FigmaIconProps) {
    return figmaIcon(skipRaw, 'figma-icon figma-icon--skip', props);
}

export function CaptionsIcon(props: FigmaIconProps) {
    return figmaIcon(captionsRaw, 'figma-icon figma-icon--captions', props);
}

export function VideoBookIcon(props: FigmaIconProps) {
    return figmaIcon(videoBookRaw, 'figma-icon figma-icon--video_book', props);
}

export function VideoBookMenuChaptersIcon(props: FigmaIconProps) {
    return figmaIcon(videoBookMenuChaptersRaw, 'figma-icon figma-icon--video_book_menu_chapters', props);
}

export function VideoBookMenuPlayerIcon(props: FigmaIconProps) {
    return figmaIcon(videoBookMenuPlayerRaw, 'figma-icon figma-icon--video_book_menu_player', props);
}

export function Video360Icon(props: FigmaIconProps) {
    return figmaIcon(video360Raw, 'figma-icon figma-icon--360_video', props);
}

export function HeadphonesIcon(props: FigmaIconProps) {
    return figmaIcon(headphonesRaw, 'figma-icon figma-icon--headphones', props);
}

/** Spatial sound player hero artwork — detailed illustration (not the 24×24 pill glyph). */
export function HeadphonesMediaPlayerIcon(props: FigmaIconProps) {
    return figmaIcon(headphonesMediaPlayerRaw, 'figma-icon figma-icon--headphones_media_player', props);
}

export function Rotate3dGyroIcon(props: FigmaIconProps) {
    return figmaIcon(rotate3dGyroRaw, 'figma-icon figma-icon--rotate_3d_gyro', props);
}

export function PlaybackSpeedTurtleIcon(props: FigmaIconProps) {
    return figmaIcon(playbackSpeedTurtleRaw, 'figma-icon figma-icon--playback_speed_turtle', props);
}

export function PlaybackSpeedRabbitIcon(props: FigmaIconProps) {
    return figmaIcon(playbackSpeedRabbitRaw, 'figma-icon figma-icon--playback_speed_rabbit', props);
}

export function DurationIcon(props: FigmaIconProps) {
    return figmaIcon(durationRaw, 'figma-icon figma-icon--duration', props);
}

/** 16×16 hourglass — language-switch confirm CTAs in avatar chat. */
export function HourglassDurationIcon(props: FigmaIconProps) {
    return figmaIcon(hourglassDurationRaw, 'figma-icon figma-icon--hourglass-duration', {
        width: 16,
        height: 16,
        fit: 'contain',
        ...props,
    });
}

export function DistanceIcon(props: FigmaIconProps) {
    return figmaIcon(distanceRaw, 'figma-icon figma-icon--distance', props);
}

export function ArrowTurnLeftIcon(props: FigmaIconProps) {
    return figmaIcon(arrowTurnLeftRaw, 'figma-icon figma-icon--arrow_turn_left', props);
}

export function ArrowTurnRightIcon(props: FigmaIconProps) {
    return figmaIcon(arrowTurnRightRaw, 'figma-icon figma-icon--arrow_turn_right', props);
}

export function WayfindingManeuverIcon({
    action,
    ...props
}: FigmaIconProps & { action?: string | null }) {
    if (action === 'turn_left') return <ArrowTurnLeftIcon {...props} />;
    if (action === 'turn_right') return <ArrowTurnRightIcon {...props} />;
    return <DestinationIcon {...props} />;
}

// —— Shared UI chrome ——
export function CrossIcon(props: FigmaIconProps) {
    return figmaIcon(crossRaw, 'figma-icon figma-icon--cross', props);
}

export function Cross02Icon(props: FigmaIconProps) {
    return figmaIcon(cross02Raw, 'figma-icon figma-icon--cross_02', props);
}

export function PersonWalkingOutIcon(props: FigmaIconProps) {
    return figmaIcon(personWalkingOutRaw, 'figma-icon figma-icon--person_walking_out', props);
}

export function FeedbackIcon(props: FigmaIconProps) {
    return figmaIcon(feedbackRaw, 'figma-icon figma-icon--feedback', props);
}

export function FunnelIcon(props: FigmaIconProps) {
    return figmaIcon(funnelRaw, 'figma-icon figma-icon--funnel', props);
}

export function CheckedBoxIcon(props: FigmaIconProps) {
    return figmaIcon(checkedBoxRaw, 'figma-icon figma-icon--checked_box', {
        width: FIGMA_CHECKED_BOX_ICON_CONTAINER_PX,
        height: FIGMA_CHECKED_BOX_ICON_CONTAINER_PX,
        ...props,
    });
}

export function BoxUncheckedIcon(props: FigmaIconProps) {
    return figmaIcon(boxUncheckedRaw, 'figma-icon figma-icon--box_unchecked', {
        width: FIGMA_CHECKED_BOX_ICON_CONTAINER_PX,
        height: FIGMA_CHECKED_BOX_ICON_CONTAINER_PX,
        ...props,
    });
}

export function ClockIcon(props: FigmaIconProps) {
    return figmaIcon(clockRaw, 'figma-icon figma-icon--clock', props);
}

export function ChatIcon(props: FigmaIconProps) {
    return figmaIcon(chatRaw, 'figma-icon figma-icon--chat', props);
}

export function WhatsappIcon(props: FigmaIconProps) {
    return figmaIcon(whatsappRaw, 'figma-icon figma-icon--whatsapp', props);
}

export function MailIcon(props: FigmaIconProps) {
    return figmaIcon(mailRaw, 'figma-icon figma-icon--mail', props);
}

export function MessengerFacebookIcon(props: FigmaIconProps) {
    return figmaIcon(messengerFacebookRaw, 'figma-icon figma-icon--messenger_facebook', props);
}

export function CopyIcon(props: FigmaIconProps) {
    return figmaIcon(copyRaw, 'figma-icon figma-icon--copy', props);
}

export function BinIcon(props: FigmaIconProps) {
    return figmaIcon(binRaw, 'figma-icon figma-icon--bin', props);
}

export function ExportIcon(props: FigmaIconProps) {
    return figmaIcon(exportRaw, 'figma-icon figma-icon--export', props);
}

export function MainMenuBarsIcon(props: FigmaIconProps) {
    return figmaIcon(mainMenuBarsRaw, 'figma-icon figma-icon--main_menu_bars', props);
}

export function SettingsIcon(props: FigmaIconProps) {
    return figmaIcon(settingsRaw, 'figma-icon figma-icon--settings', props);
}

/** Main menu action card — magnifying glass (40×40). */
export function MenuSearchIcon(props: FigmaIconProps) {
    return figmaIcon(menuSearchRaw, 'figma-icon figma-icon--menu_search', {
        fit: 'contain',
        width: FIGMA_MENU_ACTION_ICON_PX,
        height: FIGMA_MENU_ACTION_ICON_PX,
        ...props,
    });
}

/** Main menu action card — venue schematic (40×40). */
export function MenuVenueMapIcon(props: FigmaIconProps) {
    return figmaIcon(menuVenueMapRaw, 'figma-icon figma-icon--menu_venue_map', {
        fit: 'contain',
        width: FIGMA_MENU_ACTION_ICON_PX,
        height: FIGMA_MENU_ACTION_ICON_PX,
        ...props,
    });
}

/** Main menu action card — bookmark ribbon (40×40). */
export function MenuBookmarkIcon(props: FigmaIconProps) {
    return figmaIcon(menuBookmarkRaw, 'figma-icon figma-icon--menu_bookmark', {
        fit: 'contain',
        width: FIGMA_MENU_ACTION_ICON_PX,
        height: FIGMA_MENU_ACTION_ICON_PX,
        ...props,
    });
}

/** Main menu action card — gear (40×40). */
export function MenuSettingsIcon(props: FigmaIconProps) {
    return figmaIcon(menuSettingsRaw, 'figma-icon figma-icon--menu_settings', {
        fit: 'contain',
        width: FIGMA_MENU_ACTION_ICON_PX,
        height: FIGMA_MENU_ACTION_ICON_PX,
        ...props,
    });
}

export function GlobeLanguageIcon(props: FigmaIconProps) {
    return figmaIcon(globeLanguageRaw, 'figma-icon figma-icon--globe_language', props);
}

export function CaretUpIcon(props: FigmaIconProps) {
    return figmaIcon(caretUpRaw, 'figma-icon figma-icon--caret_up', props);
}

export function CaretDownIcon(props: FigmaIconProps) {
    return figmaIcon(caretDownRaw, 'figma-icon figma-icon--caret_down', props);
}

export function FontSizeSmallIcon(props: FigmaIconProps) {
    return figmaIcon(fontSizeSmallRaw, 'figma-icon figma-icon--font_size_small', {
        width: FIGMA_FONT_SIZE_ICON_CONTAINER_PX,
        height: FIGMA_FONT_SIZE_ICON_CONTAINER_PX,
        ...props,
    });
}

export function FontSizeBigIcon(props: FigmaIconProps) {
    return figmaIcon(fontSizeBigRaw, 'figma-icon figma-icon--font_size_big', {
        width: FIGMA_FONT_SIZE_ICON_CONTAINER_PX,
        height: FIGMA_FONT_SIZE_ICON_CONTAINER_PX,
        ...props,
    });
}

export function VolumeMuteIcon(props: FigmaIconProps) {
    return figmaIcon(volumeMuteRaw, 'figma-icon figma-icon--volume_mute', props);
}

export function VolumeOnIcon(props: FigmaIconProps) {
    return figmaIcon(volumeOnRaw, 'figma-icon figma-icon--volume_on', props);
}

export function CameraHeightLowIcon(props: FigmaIconProps) {
    return figmaIcon(cameraHeightLowRaw, 'figma-icon figma-icon--camera_height_low', props);
}

export function CameraHeightHighIcon(props: FigmaIconProps) {
    return figmaIcon(cameraHeightHighRaw, 'figma-icon figma-icon--camera_height_high', props);
}

export function MoonIcon(props: FigmaIconProps) {
    return figmaIcon(moonRaw, 'figma-icon figma-icon--moon', props);
}

export function SunHorizonIcon(props: FigmaIconProps) {
    return figmaIcon(sunHorizonRaw, 'figma-icon figma-icon--sun_horizon', props);
}

// —— Intro / onboarding / chrome ——
export function NarrationOnIcon(props: FigmaIconProps) {
    return figmaIcon(narrationOnRaw, 'figma-icon figma-icon--narration_on', props);
}

export function NarrationOffIcon(props: FigmaIconProps) {
    return figmaIcon(narrationOffRaw, 'figma-icon figma-icon--narration_off', props);
}

export function LogoIcon(props: FigmaIconProps) {
    return figmaIcon(logoRaw, 'figma-icon figma-icon--logo', props);
}

export function QuickSettingsIcon(props: FigmaIconProps) {
    return figmaIcon(quickSettingsRaw, 'figma-icon figma-icon--quick_settings', props);
}

export function OverviewIcon(props: FigmaIconProps) {
    return figmaIcon(overviewRaw, 'figma-icon figma-icon--overview', props);
}

export function SearchIcon(props: FigmaIconProps) {
    return figmaIcon(searchRaw, 'figma-icon figma-icon--search', props);
}

export function MicrophoneIcon(props: FigmaIconProps) {
    return figmaIcon(microphoneRaw, 'figma-icon figma-icon--microphone', props);
}

// —— Weather / seasons / world time ——
/** Clear weather preset + time-of-day slider (day). Distinct from theme `SunHorizonIcon`. */
export function SunOverHorizonIcon(props: FigmaIconProps) {
    return figmaIcon(sunOverHorizonRaw, 'figma-icon figma-icon--sun_over_horizon', props);
}

/** Time-of-day slider (night). Distinct from theme `MoonIcon`. */
export function MoonStarsIcon(props: FigmaIconProps) {
    return figmaIcon(moonStarsRaw, 'figma-icon figma-icon--moon_stars', props);
}

export function WeatherRainIcon(props: FigmaIconProps) {
    return figmaIcon(weatherRainRaw, 'figma-icon figma-icon--weather_rain', { fit: 'contain', ...props });
}

export function WeatherFogIcon(props: FigmaIconProps) {
    return figmaIcon(weatherFogRaw, 'figma-icon figma-icon--weather_fog', { fit: 'contain', ...props });
}

export function SeasonSnowflakeIcon(props: FigmaIconProps) {
    return figmaIcon(seasonSnowflakeRaw, 'figma-icon figma-icon--season_snowflake', { fit: 'contain', ...props });
}

export function SeasonSunIcon(props: FigmaIconProps) {
    return figmaIcon(seasonSunRaw, 'figma-icon figma-icon--season_sun', { fit: 'contain', ...props });
}

export function SeasonTulipIcon(props: FigmaIconProps) {
    return figmaIcon(seasonTulipRaw, 'figma-icon figma-icon--season_tulip', { fit: 'contain', ...props });
}

export function SeasonLeafIcon(props: FigmaIconProps) {
    return figmaIcon(seasonLeafRaw, 'figma-icon figma-icon--season_leaf', { fit: 'contain', ...props });
}

/** Quick settings event selector — calendar with checkmark (18×20). */
export function EventCalendarIcon(props: FigmaIconProps) {
    return figmaIcon(eventCalendarRaw, 'figma-icon figma-icon--event_calendar', {
        fit: 'contain',
        width: FIGMA_EVENT_CALENDAR_WIDTH_PX,
        height: FIGMA_EVENT_CALENDAR_HEIGHT_PX,
        ...props,
    });
}

// —— Venue map filter + POI metadata ——
export function UnisexToiletsIcon(props: FigmaIconProps) {
    return figmaIcon(unisexToiletsRaw, 'figma-icon figma-icon--unisex_toilets', props);
}

export function AccessibleToiletsIcon(props: FigmaIconProps) {
    return figmaIcon(accessibleToiletsRaw, 'figma-icon figma-icon--accessible_toilets', props);
}

export function MaleToiletsIcon(props: FigmaIconProps) {
    return figmaIcon(maleToiletsRaw, 'figma-icon figma-icon--male_toilets', props);
}

export function FemaleToiletsIcon(props: FigmaIconProps) {
    return figmaIcon(femaleToiletsRaw, 'figma-icon figma-icon--female_toilets', props);
}

export function ChangingTableIcon(props: FigmaIconProps) {
    return figmaIcon(changingTableRaw, 'figma-icon figma-icon--changing_table', props);
}

export function KioskIcon(props: FigmaIconProps) {
    return figmaIcon(kioskRaw, 'figma-icon figma-icon--kiosk', props);
}

export function ElevatorIcon(props: FigmaIconProps) {
    return figmaIcon(elevatorRaw, 'figma-icon figma-icon--elevator', props);
}

export function EmergencyExitsIcon(props: FigmaIconProps) {
    return figmaIcon(emergencyExitsRaw, 'figma-icon figma-icon--emergency_exits', props);
}

export function TicketIcon(props: FigmaIconProps) {
    return figmaIcon(ticketRaw, 'figma-icon figma-icon--ticket', props);
}

export function QuietAreaIcon(props: FigmaIconProps) {
    return figmaIcon(quietAreaRaw, 'figma-icon figma-icon--quiet_area', props);
}

/** Venue map sensory footer — stacked layers, 24×24. */
export function LayersIcon(props: FigmaIconProps) {
    return figmaIcon(layersRaw, 'figma-icon figma-icon--layers', props);
}

/** Sensory sheet crowd density, 32×32. */
export function CrowdIcon(props: FigmaIconProps) {
    return figmaIcon(crowdRaw, 'figma-icon figma-icon--crowd', {
        width: FIGMA_SENSORY_MODE_ICON_PX,
        height: FIGMA_SENSORY_MODE_ICON_PX,
        ...props,
    });
}

/** Sensory sheet sound level, 32×32. */
export function LoudIcon(props: FigmaIconProps) {
    return figmaIcon(loudRaw, 'figma-icon figma-icon--loud', {
        width: FIGMA_SENSORY_MODE_ICON_PX,
        height: FIGMA_SENSORY_MODE_ICON_PX,
        ...props,
    });
}

export function CreditCardIcon(props: FigmaIconProps) {
    return figmaIcon(creditCardRaw, 'figma-icon figma-icon--credit_card', props);
}

export function CleanIcon(props: FigmaIconProps) {
    return figmaIcon(cleanRaw, 'figma-icon figma-icon--clean', props);
}

export function ToiletSeatIcon(props: FigmaIconProps) {
    return figmaIcon(toiletSeatRaw, 'figma-icon figma-icon--toilet_seat', props);
}

/** Search landing card — seated person (48×48). */
export function CardFindSeatIcon(props: FigmaIconProps) {
    return figmaIcon(cardFindSeatRaw, 'figma-icon figma-icon--card_find_seat', {
        fit: 'contain',
        width: FIGMA_SEARCH_CARD_ICON_PX,
        height: FIGMA_SEARCH_CARD_ICON_PX,
        ...props,
    });
}

/** Search landing card — shush / quiet area (48×48). */
export function CardQuietAreaIcon(props: FigmaIconProps) {
    return figmaIcon(cardQuietAreaRaw, 'figma-icon figma-icon--card_quiet_area', {
        fit: 'contain',
        width: FIGMA_SEARCH_CARD_ICON_PX,
        height: FIGMA_SEARCH_CARD_ICON_PX,
        ...props,
    });
}

/** Search landing card — unisex toilets (48×48). */
export function CardUnisexToiletsIcon(props: FigmaIconProps) {
    return figmaIcon(cardUnisexToiletsRaw, 'figma-icon figma-icon--card_unisex_toilets', {
        fit: 'contain',
        width: FIGMA_SEARCH_CARD_ICON_PX,
        height: FIGMA_SEARCH_CARD_ICON_PX,
        ...props,
    });
}

// —— Bookmarks panel ——
export function BookmarkIcon(props: FigmaIconProps) {
    return figmaIcon(bookmarkRaw, 'figma-icon figma-icon--bookmark', { fit: 'contain', ...props });
}

export function BookmarkCardRibbonIcon(props: FigmaIconProps) {
    return figmaIcon(bookmarkCardRibbonRaw, 'figma-icon figma-icon--bookmark_card_ribbon', {
        fit: 'contain',
        width: FIGMA_BOOKMARK_CARD_RIBBON_WIDTH_PX,
        height: FIGMA_BOOKMARK_CARD_RIBBON_HEIGHT_PX,
        ...props,
    });
}

export function ReorderIcon(props: FigmaIconProps) {
    return figmaIcon(reorderRaw, 'figma-icon figma-icon--reorder', props);
}

export function DragHandleIcon(props: FigmaIconProps) {
    return figmaIcon(dragHandleRaw, 'figma-icon figma-icon--drag_handle', props);
}

export function EditIcon(props: FigmaIconProps) {
    return figmaIcon(editRaw, 'figma-icon figma-icon--edit', props);
}

export function CheckMarkIcon(props: FigmaIconProps) {
    return figmaIcon(checkMarkRaw, 'figma-icon figma-icon--check_mark', props);
}

export function ArrowLeftIcon(props: FigmaIconProps) {
    return figmaIcon(arrowLeftRaw, 'figma-icon figma-icon--arrow_left', {
        width: FIGMA_BOOKMARK_ARROW_ICON_PX,
        height: FIGMA_BOOKMARK_ARROW_ICON_PX,
        ...props,
    });
}

export function ArrowRightIcon(props: FigmaIconProps) {
    return figmaIcon(arrowRightRaw, 'figma-icon figma-icon--arrow_right', {
        width: FIGMA_BOOKMARK_ARROW_ICON_PX,
        height: FIGMA_BOOKMARK_ARROW_ICON_PX,
        ...props,
    });
}

export function BackReverseIcon(props: FigmaIconProps) {
    return figmaIcon(backReverseRaw, 'figma-icon figma-icon--back_reverse', {
        width: 20,
        height: 20,
        fit: 'contain',
        ...props,
    });
}

/** Static URL imports for `<img>` (e.g. bird-eye markers, slider endpoints). */
export { default as destinationUrl } from '@icons/figma/destination.svg';
export { default as locationPinUrl } from '@icons/figma/location_pin.svg';
export { default as cameraHeightLowUrl } from '@icons/figma/camera_height_low.svg';
export { default as cameraHeightHighUrl } from '@icons/figma/camera_height_high.svg';
export { default as caretUpUrl } from '@icons/figma/caret_up.svg';
export { default as caretDownUrl } from '@icons/figma/caret_down.svg';
export { default as sendDarkUrl } from '@icons/figma/send_dark.svg';
export { default as wheelchairMovingUrl } from '@icons/figma/wheelchair_moving.svg';
export { default as sunOverHorizonUrl } from '@icons/figma/sun_over_horizon.svg';
export { default as moonStarsUrl } from '@icons/figma/moon_stars.svg';
export { default as sliderTrack254Url } from '@icons/sliders/track-254.svg';
export { default as eventCalendarUrl } from '@icons/figma/event_calendar.svg';
export { default as venueMapPinUnisexUrl } from '@icons/figma/venue_map_pin_unisex.svg';
export { default as venueMapPinAccessibleUrl } from '@icons/figma/venue_map_pin_accessible.svg';
export { default as venueMapPinWomenUrl } from '@icons/figma/venue_map_pin_women.svg';
export { default as venueMapPinQuietUrl } from '@icons/figma/venue_map_pin_quiet.svg';
export { default as venueMapPinEmergencyExitUrl } from '@icons/figma/venue_map_pin_emergency_exit.svg';
export { default as venueMapPinKioskUrl } from '@icons/figma/venue_map_pin_kiosk.svg';
export { default as venueMapPinTicketOfficeUrl } from '@icons/figma/venue_map_pin_ticket_office.svg';
export { default as venueMapDensityPersonLowUrl } from '@icons/figma/venue_map_density_person_low.svg';
export { default as venueMapDensityPersonHighUrl } from '@icons/figma/venue_map_density_person_high.svg';

export {
    FIGMA_ICON_CONTAINER_PX,
    FIGMA_CHECKED_BOX_ICON_CONTAINER_PX,
    FIGMA_FONT_SIZE_ICON_CONTAINER_PX,
    FIGMA_BOOKMARK_CARD_RIBBON_WIDTH_PX,
    FIGMA_BOOKMARK_CARD_RIBBON_HEIGHT_PX,
    FIGMA_BOOKMARK_ARROW_ICON_PX,
    FIGMA_EVENT_CALENDAR_WIDTH_PX,
    FIGMA_EVENT_CALENDAR_HEIGHT_PX,
    FIGMA_MENU_ACTION_ICON_PX,
    FIGMA_SENSORY_MODE_ICON_PX,
    CuSvgFromRaw,
};
