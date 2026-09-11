import mapboxgl, { type Map as MapboxMap } from 'mapbox-gl';

import type { PlayerPose } from '../navigation/routeTypes';

export function readMapPlayerPose(map: MapboxMap): PlayerPose {
  const center = map.getCenter();
  return { lon: center.lng, lat: center.lat, bearing: map.getBearing() };
}

export type WalkPlayerMarkerHandle = {
  detach: () => void;
  setFollowMap: (follow: boolean) => void;
  setPose: (pose: PlayerPose) => void;
};

export function attachWalkPlayerMarker(map: MapboxMap, label: string, pose: PlayerPose): WalkPlayerMarkerHandle {
  const el = document.createElement('div');
  el.className = 'walk-player';
  el.setAttribute('role', 'img');
  el.setAttribute('aria-label', label);
  const arrow = document.createElement('span');
  arrow.className = 'walk-player__arrow';
  arrow.setAttribute('aria-hidden', 'true');
  el.appendChild(arrow);

  const marker = new mapboxgl.Marker({
    element: el,
    anchor: 'center',
    pitchAlignment: 'viewport',
    rotationAlignment: 'map',
  })
    .setLngLat([pose.lon, pose.lat])
    .setRotation(pose.bearing)
    .addTo(map);

  let follow = false;
  const syncFromMap = () => {
    if (!follow) return;
    marker.setLngLat(map.getCenter());
    marker.setRotation(map.getBearing());
  };
  map.on('move', syncFromMap);

  return {
    detach: () => {
      map.off('move', syncFromMap);
      marker.remove();
    },
    setFollowMap: (next) => {
      follow = next;
      if (follow) syncFromMap();
    },
    setPose: (next) => {
      marker.setLngLat([next.lon, next.lat]);
      marker.setRotation(next.bearing);
    },
  };
}
