import { useEffect, useRef, useState } from 'react';

import type { EntranceAnchor } from '../../services/cmsEntrance';
import { poseIsAtScandinavium } from '../../services/planWalkingRoute';
import { createRouteSampler, routeDurationSeconds } from './followRoute';
import type { PlayerPose, WalkingRoute } from './routeTypes';

function prefersReducedMotion(): boolean {
  return typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

type UseRouteFollowOptions = {
  route: WalkingRoute | null;
  running: boolean;
  entrance: EntranceAnchor;
  onPose: (pose: PlayerPose) => void;
  onEnterVenue: () => void;
  onArrive: () => void;
};

export function useRouteFollow({
  route,
  running,
  entrance,
  onPose,
  onEnterVenue,
  onArrive,
}: UseRouteFollowOptions): { remainingSeconds: number; remainingMeters: number } {
  const [remainingSeconds, setRemainingSeconds] = useState(0);
  const [remainingMeters, setRemainingMeters] = useState(0);
  const onPoseRef = useRef(onPose);
  onPoseRef.current = onPose;
  const onEnterVenueRef = useRef(onEnterVenue);
  onEnterVenueRef.current = onEnterVenue;
  const onArriveRef = useRef(onArrive);
  onArriveRef.current = onArrive;

  useEffect(() => {
    if (!running || !route) {
      setRemainingSeconds(0);
      setRemainingMeters(0);
      return undefined;
    }
    const indoor = Boolean(route.indoorVenue);
    const sampler = createRouteSampler(route.coordinates, route.worldYCm);
    if (!sampler) {
      if (indoor) onEnterVenueRef.current();
      onArriveRef.current();
      return undefined;
    }
    const duration = routeDurationSeconds(route);
    let traveled = 0;
    let elapsed = 0;
    let last = performance.now();
    let lastEta = duration;
    let raf = 0;
    let enteredVenue = false;

    const emit = (pose: PlayerPose, traveledMeters = 0) => {
      const y0 = route.originWorldY;
      const y1 = route.destWorldY;
      const drapedY = pose.worldY;
      const worldY = Number.isFinite(drapedY)
        ? Number(drapedY)
        : Number.isFinite(y0) && Number.isFinite(y1) && sampler.totalMeters > 0.05
          ? Number(y0) + (Number(y1) - Number(y0)) * Math.min(1, traveledMeters / sampler.totalMeters)
          : Number.isFinite(y1)
            ? Number(y1)
            : pose.worldY;
      onPoseRef.current({ ...pose, worldY });
      if (!indoor || enteredVenue) return;
      if (!poseIsAtScandinavium(pose, entrance)) return;
      enteredVenue = true;
      onEnterVenueRef.current();
    };

    if (prefersReducedMotion()) {
      const end = sampler.poseAt(sampler.totalMeters);
      emit(end, sampler.totalMeters);
      setRemainingSeconds(0);
      setRemainingMeters(0);
      onArriveRef.current();
      return undefined;
    }

    const start = sampler.poseAt(0);
    emit(start, 0);
    setRemainingSeconds(duration);
    setRemainingMeters(sampler.totalMeters);

    const frame = (now: number) => {
      const dt = Math.min(0.1, (now - last) / 1000);
      last = now;
      elapsed += dt;
      const remainingTime = Math.max(0, duration - elapsed);
      const remainingDist = Math.max(0, sampler.totalMeters - traveled);
      if (Math.abs(remainingTime - lastEta) >= 0.25) {
        lastEta = remainingTime;
        setRemainingSeconds(remainingTime);
        setRemainingMeters(remainingDist);
      }
      if (remainingTime <= 0.02 || remainingDist <= 0.05) {
        emit(sampler.poseAt(sampler.totalMeters), sampler.totalMeters);
        setRemainingSeconds(0);
        setRemainingMeters(0);
        onArriveRef.current();
        return;
      }
      traveled += (remainingDist / remainingTime) * dt;
      emit(sampler.poseAt(traveled), traveled);
      raf = window.requestAnimationFrame(frame);
    };
    raf = window.requestAnimationFrame(frame);
    return () => {
      window.cancelAnimationFrame(raf);
    };
  }, [running, route, entrance]);

  return { remainingSeconds, remainingMeters };
}
