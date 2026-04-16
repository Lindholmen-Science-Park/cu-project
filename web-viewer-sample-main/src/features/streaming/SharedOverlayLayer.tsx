import React, { type ReactElement } from 'react';
import { useAppUI, useStream } from './contexts';
import WeatherOverlay from './overlays/weather/WeatherOverlay';
import { InteractionBoxesOverlay } from './overlays/interactionBoxes/InteractionBoxesOverlay';
import NpcBubbleOverlay from './overlays/npcBubble/NpcBubbleOverlay';
import IconBubbleOverlay from './overlays/iconBubble/IconBubbleOverlay';
import AvatarChatOverlay from './overlays/avatarChat/AvatarChatOverlay';
import VideoPlayerOverlay from './overlays/videoPlayer/VideoPlayerOverlay';
import SpatialSoundOverlay from './overlays/spatialSound/SpatialSoundOverlay';
import VideoBookOverlay from '../cu/videobook/VideoBookOverlay';
import TriggerZoneToast from './components/TriggerZoneToast';
import SceneLoadingOverlay from './components/SceneLoadingOverlay';
import BirdEyeRouteOverlay from './overlays/birdEyeRoute/BirdEyeRouteOverlay';

interface SharedOverlayLayerProps {
    viewTransitionOverlay: ReactElement | null;
}

const SharedOverlayLayer: React.FC<SharedOverlayLayerProps> = ({ viewTransitionOverlay }) => {
    const stream = useStream();
    const appUI = useAppUI();

    if (appUI.seatArrivalCelebrationVisible) return null;

    return (
        <>
            <WeatherOverlay />

            <InteractionBoxesOverlay />

            <BirdEyeRouteOverlay />

            <NpcBubbleOverlay />

            <IconBubbleOverlay />

            <VideoBookOverlay />

            <SpatialSoundOverlay />

            <AvatarChatOverlay />

            <VideoPlayerOverlay />

            <TriggerZoneToast />

            <SceneLoadingOverlay />

            {stream.streamReady ? viewTransitionOverlay : null}
        </>
    );
};

export default SharedOverlayLayer;
