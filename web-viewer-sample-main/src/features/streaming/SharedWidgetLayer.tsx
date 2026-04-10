import React from 'react';
import ExitsWidget from './widgets/ExitsWidget';
import RestroomWidget from './widgets/RestroomWidget';
import QuietZoneWidget from './widgets/QuietZoneWidget';
import SeatNavigateWidget from './widgets/SeatNavigateWidget';
import CameraPathfindingWidget from './widgets/CameraPathfindingWidget';
import SoundCostWidget from './widgets/SoundCostWidget';
import OsmNavigateWidget from './widgets/OsmNavigateWidget';

const SharedWidgetLayer: React.FC = () => {
    return (
        <>
            <ExitsWidget />
            <RestroomWidget />
            <QuietZoneWidget />
            <SeatNavigateWidget />
            <CameraPathfindingWidget />
            <SoundCostWidget />
            <OsmNavigateWidget />
        </>
    );
};

export default SharedWidgetLayer;
