import { useCallback, useEffect, useRef } from 'react';
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

import type { CmsPin } from '../../../services/cmsRows';
import type { SeatWorldM } from './seatsLookup';
import { createChairGeometries, createChairMaterial } from './chairGeometry';
import {
  disposeArenaShellMeshes,
  loadArenaShellMeshes,
  VENUE_BOUNDS,
  VENUE_CENTER,
  VENUE_SPAN,
} from './arenaShell';
import { PIN_KIND_COLORS } from './sectionColors';
import { attachFoyerSplat, foyerSplatUrl } from './foyerSplat';
import {
  createGateGraphGroup,
  disposeGateGraphGroup,
  syncGateGraph,
  type GateGraphView,
} from '../../../services/gateGraph';
import {
  SEAT_CENTER,
  SEAT_RECORDS,
  chairWorldYawRad,
  getSeatRecord,
} from './seatsLookup';

const OVERVIEW_RADIUS = Math.max(VENUE_SPAN.x, VENUE_SPAN.z) * 0.62;
const MIN_RADIUS = 8;
const MAX_RADIUS = OVERVIEW_RADIUS * 2.1;
const OVERVIEW_FOV = 50;
const FOLLOW_FOV = 68;
const OVERVIEW_NEAR = 0.45;
const FOLLOW_NEAR = 0.12;
/** CU default eye height (1m70 → 125 cm). */
const DEFAULT_EYE_M = 1.25;
const LOOK_AHEAD_M = 9;
const FLY_MS = 900;
const CLICK_PX = 8;
const HIGHLIGHT_YELLOW = 0xa0ffcd;
/** First-person look: yaw in Mapbox degrees, pitch in radians. Finger-up looks up. */
const LOOK_YAW_DEG_PER_PX = 0.12;
const LOOK_PITCH_RAD_PER_PX = 0.0016;
const OVERVIEW_ROTATE_SPEED = -0.42;
const LOOK_PITCH_MIN = -0.72;
const LOOK_PITCH_MAX = 0.55;
const WALK_NORMAL_Y = 0.38;
/** Click-to-walk stays on the current deck; looking at a balcony must not teleport. */
const SAME_FLOOR_M = 3.2;

export type VenueCameraMode = 'overview' | 'firstPerson';

type FollowPose = SeatWorldM & { bearing: number };

type SeatBowlOptions = {
  selectedSeatId: string | null;
  flyNonce: number;
  pins: CmsPin[];
  routePinId?: string | null;
  /** Stable plan id — calib yaw/offset must not change this, or orbit refits every slider tick. */
  routeFitKey?: string;
  routeWorld?: readonly SeatWorldM[];
  following?: boolean;
  cameraMode?: VenueCameraMode;
  followPose?: FollowPose | null;
  playerWorld: SeatWorldM | null;
  playerBearing?: number;
  eyeHeightM?: number;
  onPickSeat: (id: string) => void;
  onPickPin: (pin: CmsPin) => void;
  onPickGround?: (hit: SeatWorldM) => void;
  onLook?: (bearing: number) => void;
  gateGraph?: GateGraphView | null;
};

function prefersReducedMotion(): boolean {
  return typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

function overviewCameraPos(target: THREE.Vector3): THREE.Vector3 {
  return new THREE.Vector3(target.x, target.y + VENUE_SPAN.y * 1.15 + 22, target.z + OVERVIEW_RADIUS * 0.62);
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

function applyFirstPersonCamera(
  camera: THREE.PerspectiveCamera,
  pose: FollowPose,
  eyeHeightM: number,
  pitchRad: number,
): void {
  const rad = (pose.bearing * Math.PI) / 180;
  const fx = Math.sin(rad);
  const fz = -Math.cos(rad);
  const cp = Math.cos(pitchRad);
  const sp = Math.sin(pitchRad);
  const eyeY = pose.y + eyeHeightM;
  camera.position.set(pose.x, eyeY, pose.z);
  camera.up.set(0, 1, 0);
  camera.lookAt(
    pose.x + fx * LOOK_AHEAD_M * cp,
    eyeY + LOOK_AHEAD_M * sp,
    pose.z + fz * LOOK_AHEAD_M * cp,
  );
}

function arenaOverviewCam(): { position: THREE.Vector3; target: THREE.Vector3 } {
  const target = new THREE.Vector3(VENUE_CENTER.x, SEAT_CENTER.y, VENUE_CENTER.z);
  return { position: overviewCameraPos(target), target };
}

function animateOrbit(
  camera: THREE.PerspectiveCamera,
  controls: OrbitControls,
  dest: { position: THREE.Vector3; target: THREE.Vector3 },
  flyRef: { current: number | null },
): void {
  if (flyRef.current !== null) {
    window.cancelAnimationFrame(flyRef.current);
    flyRef.current = null;
  }
  if (prefersReducedMotion()) {
    camera.position.copy(dest.position);
    controls.target.copy(dest.target);
    controls.update();
    return;
  }
  const fromPos = camera.position.clone();
  const fromTarget = controls.target.clone();
  const started = performance.now();
  const step = (now: number) => {
    const t = Math.min(1, (now - started) / FLY_MS);
    const e = 1 - (1 - t) ** 3;
    camera.position.lerpVectors(fromPos, dest.position, e);
    controls.target.lerpVectors(fromTarget, dest.target, e);
    controls.update();
    if (t < 1) flyRef.current = window.requestAnimationFrame(step);
    else flyRef.current = null;
  };
  flyRef.current = window.requestAnimationFrame(step);
}

function seatCameraPos(seat: SeatWorldM): { position: THREE.Vector3; target: THREE.Vector3 } {
  const target = new THREE.Vector3(seat.x, seat.y + 1.2, seat.z);
  const away = new THREE.Vector3(seat.x - SEAT_CENTER.x, 0, seat.z - SEAT_CENTER.z);
  if (away.lengthSq() < 0.01) away.set(0, 0, 1);
  else away.normalize();
  const towardCenter = new THREE.Vector3(SEAT_CENTER.x - seat.x, 0, SEAT_CENTER.z - seat.z).normalize();
  const look = target.clone().add(towardCenter.multiplyScalar(8));
  const position = target.clone().add(away.multiplyScalar(22)).add(new THREE.Vector3(0, 16, 0));
  return { position, target: look };
}

export function useSeatBowl(
  hostRef: React.RefObject<HTMLDivElement | null>,
  options: SeatBowlOptions,
) {
  const optionsRef = useRef(options);
  optionsRef.current = options;
  const flyNonceRef = useRef(-1);
  const selectedRef = useRef(options.selectedSeatId);
  selectedRef.current = options.selectedSeatId;
  const controlsRef = useRef<OrbitControls | null>(null);
  const highlightRef = useRef<THREE.Mesh | null>(null);
  const pinGroupRef = useRef<THREE.Group | null>(null);
  const pinGeomRef = useRef<THREE.SphereGeometry | null>(null);
  const routeGroupRef = useRef<THREE.Group | null>(null);
  const graphGroupRef = useRef<THREE.Group | null>(null);
  const playerRef = useRef<THREE.Object3D | null>(null);
  const cameraRef = useRef<THREE.PerspectiveCamera | null>(null);
  const flyRef = useRef<number | null>(null);
  const wasFollowingRef = useRef(false);
  const lookYawRef = useRef(options.playerBearing ?? 0);
  const lookPitchRef = useRef(-0.12);
  const lookingRef = useRef(false);
  const cameraModeInitRef = useRef(true);

  const zoomBy = useCallback((dir: 1 | -1) => {
    if (optionsRef.current.following || optionsRef.current.cameraMode === 'firstPerson') return;
    const controls = controlsRef.current;
    const camera = cameraRef.current;
    if (!controls || !camera) return;
    const offset = camera.position.clone().sub(controls.target);
    offset.multiplyScalar(dir < 0 ? 0.85 : 1.18);
    const len = offset.length();
    if (len < MIN_RADIUS) offset.setLength(MIN_RADIUS);
    if (len > MAX_RADIUS) offset.setLength(MAX_RADIUS);
    camera.position.copy(controls.target).add(offset);
    controls.update();
  }, []);

  const zoomIn = useCallback(() => zoomBy(-1), [zoomBy]);
  const zoomOut = useCallback(() => zoomBy(1), [zoomBy]);

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return undefined;

    const width = Math.max(1, host.clientWidth);
    const height = Math.max(1, host.clientHeight);
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x1e1e1e);

    const camera = new THREE.PerspectiveCamera(OVERVIEW_FOV, width / height, OVERVIEW_NEAR, 1100);
    const target = new THREE.Vector3(VENUE_CENTER.x, SEAT_CENTER.y, VENUE_CENTER.z);
    camera.position.copy(overviewCameraPos(target));
    camera.lookAt(target);
    cameraRef.current = camera;

    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(width, height, false);
    renderer.domElement.style.width = '100%';
    renderer.domElement.style.height = '100%';
    renderer.domElement.style.display = 'block';
    renderer.domElement.style.touchAction = 'none';
    host.replaceChildren(renderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = !prefersReducedMotion();
    controls.dampingFactor = 0.08;
    controls.target.copy(target);
    controls.minDistance = MIN_RADIUS;
    controls.maxDistance = MAX_RADIUS;
    controls.maxPolarAngle = Math.PI * 0.49;
    controls.minPolarAngle = 0.08;
    controls.enablePan = false;
    controls.screenSpacePanning = false;
    controls.rotateSpeed = OVERVIEW_ROTATE_SPEED;
    controls.update();
    controlsRef.current = controls;

    const splatHost = new THREE.Group();
    splatHost.renderOrder = 0;
    scene.add(splatHost);

    scene.add(new THREE.HemisphereLight(0xc8d4ee, 0x1a1428, 0.72));
    const keyLight = new THREE.DirectionalLight(0xfff4e5, 1.2);
    keyLight.position.set(SEAT_CENTER.x + 40, SEAT_CENTER.y + 90, SEAT_CENTER.z + 18);
    scene.add(keyLight);
    const fillLight = new THREE.DirectionalLight(0x8aa0c8, 0.45);
    fillLight.position.set(SEAT_CENTER.x - 30, SEAT_CENTER.y + 40, SEAT_CENTER.z - 50);
    scene.add(fillLight);

    const floor = new THREE.Mesh(
      new THREE.CircleGeometry(Math.max(VENUE_SPAN.x, VENUE_SPAN.z) * 0.72, 64),
      new THREE.MeshStandardMaterial({ color: 0x0c0818, roughness: 0.92, metalness: 0 }),
    );
    floor.rotation.x = -Math.PI / 2;
    floor.position.set(VENUE_CENTER.x, VENUE_BOUNDS.minY - 1.4, VENUE_CENTER.z);
    scene.add(floor);

    const shellGroup = new THREE.Group();
    shellGroup.name = 'arena-shell';
    scene.add(shellGroup);

    const chairGeoms = createChairGeometries();
    const chairMat = createChairMaterial();
    const orangeSeats = SEAT_RECORDS.filter((seat) => seat.family === 'orange');
    const whiteSeats = SEAT_RECORDS.filter((seat) => seat.family === 'white');
    const dummy = new THREE.Object3D();
    const placeInstance = (mesh: THREE.InstancedMesh, seats: typeof orangeSeats) => {
      mesh.frustumCulled = false;
      mesh.userData.seatIds = seats.map((seat) => seat.id);
      seats.forEach((seat, index) => {
        dummy.position.set(seat.x, seat.y, seat.z);
        dummy.rotation.set(0, chairWorldYawRad(seat.yawDeg), 0);
        dummy.updateMatrix();
        mesh.setMatrixAt(index, dummy.matrix);
      });
      mesh.instanceMatrix.needsUpdate = true;
      scene.add(mesh);
    };
    const orangeMesh = new THREE.InstancedMesh(chairGeoms.orange, chairMat, Math.max(1, orangeSeats.length));
    const whiteMesh = new THREE.InstancedMesh(chairGeoms.white, chairMat, Math.max(1, whiteSeats.length));
    placeInstance(orangeMesh, orangeSeats);
    placeInstance(whiteMesh, whiteSeats);
    const chairMeshes = [orangeMesh, whiteMesh];

    const highlight = new THREE.Mesh(
      new THREE.SphereGeometry(0.28, 20, 16),
      new THREE.MeshBasicMaterial({ color: HIGHLIGHT_YELLOW }),
    );
    highlight.visible = false;
    scene.add(highlight);
    highlightRef.current = highlight;

    const pinGroup = new THREE.Group();
    scene.add(pinGroup);
    pinGroupRef.current = pinGroup;
    const pinGeom = new THREE.SphereGeometry(0.32, 12, 10);
    pinGeomRef.current = pinGeom;

    const routeGroup = new THREE.Group();
    scene.add(routeGroup);
    routeGroupRef.current = routeGroup;

    const graphGroup = createGateGraphGroup();
    scene.add(graphGroup);
    graphGroupRef.current = graphGroup;

    const player = new THREE.Mesh(
      new THREE.ConeGeometry(0.45, 1.4, 5),
      new THREE.MeshBasicMaterial({ color: HIGHLIGHT_YELLOW }),
    );
    player.rotation.x = Math.PI;
    player.visible = false;
    scene.add(player);
    playerRef.current = player;

    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2();
    const down = { x: 0, y: 0, id: 0 };
    const lookStart = { yaw: 0, pitch: 0 };
    const worldNormal = new THREE.Vector3();

    const placeHighlight = (id: string | null) => {
      const seat = getSeatRecord(id);
      if (!seat) {
        highlight.visible = false;
        return;
      }
      highlight.visible = true;
      highlight.position.set(seat.x, seat.y + 0.42, seat.z);
    };
    placeHighlight(selectedRef.current);

    const pickGround = () => {
      if (optionsRef.current.cameraMode !== 'firstPerson' || optionsRef.current.following) return;
      if (!shellMeshes.length) return;
      const hits = raycaster.intersectObjects(shellMeshes, false);
      const floors = hits.filter((item) => {
        if (!item.face) return false;
        if (item.object.name.includes('ceiling') || item.object.name.includes('railing')) return false;
        worldNormal.copy(item.face.normal).transformDirection(item.object.matrixWorld);
        return worldNormal.y >= WALK_NORMAL_Y;
      });
      const playerY = optionsRef.current.playerWorld?.y;
      const sameDeck = Number.isFinite(playerY)
        ? floors.filter((item) => Math.abs(item.point.y - Number(playerY)) <= SAME_FLOOR_M)
        : floors;
      const hit = sameDeck[0] ?? floors[0];
      if (!hit) return;
      optionsRef.current.onPickGround?.({ x: hit.point.x, y: hit.point.y, z: hit.point.z });
    };

    const pick = (clientX: number, clientY: number) => {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      const pinHits = raycaster.intersectObjects(pinGroup.children, false);
      const pinHit = pinHits[0];
      if (pinHit && !(optionsRef.current.cameraMode === 'firstPerson' && pinHit.distance < 2)) {
        if (optionsRef.current.following) return;
        const pinId = pinHit.object.userData.pinId as string | undefined;
        const pin = optionsRef.current.pins.find((item) => item.id === pinId);
        if (pin) optionsRef.current.onPickPin(pin);
        return;
      }
      const hits = raycaster.intersectObjects(chairMeshes, false);
      const hit = hits[0];
      if (hit && hit.instanceId !== undefined) {
        const ids = hit.object.userData.seatIds as string[] | undefined;
        const seatId = ids?.[hit.instanceId];
        if (seatId) {
          optionsRef.current.onPickSeat(seatId);
          return;
        }
      }
      pickGround();
    };

    let pointerDragged = false;
    const onPointerDown = (event: PointerEvent) => {
      if (event.button !== 0) return;
      down.x = event.clientX;
      down.y = event.clientY;
      down.id = event.pointerId;
      pointerDragged = false;
      lookingRef.current = false;
      if (optionsRef.current.cameraMode !== 'firstPerson') return;
      lookStart.yaw = lookYawRef.current;
      lookStart.pitch = lookPitchRef.current;
      try {
        renderer.domElement.setPointerCapture(event.pointerId);
      } catch {
        /* capture is optional; click-to-walk still works */
      }
    };
    const onPointerMove = (event: PointerEvent) => {
      if (event.pointerId !== down.id) return;
      const dx = event.clientX - down.x;
      const dy = event.clientY - down.y;
      if (dx * dx + dy * dy > CLICK_PX * CLICK_PX) pointerDragged = true;
      if (optionsRef.current.cameraMode !== 'firstPerson') return;
      if (!pointerDragged) return;
      lookingRef.current = true;
      renderer.domElement.classList.add('is-looking');
      lookYawRef.current = lookStart.yaw - dx * LOOK_YAW_DEG_PER_PX;
      lookPitchRef.current = clamp(lookStart.pitch - dy * LOOK_PITCH_RAD_PER_PX, LOOK_PITCH_MIN, LOOK_PITCH_MAX);
    };
    const endLook = (event: PointerEvent) => {
      if (event.pointerId !== down.id) return;
      const wasLooking = lookingRef.current;
      const suppressPick = pointerDragged || wasLooking;
      lookingRef.current = false;
      pointerDragged = false;
      renderer.domElement.classList.remove('is-looking');
      down.id = 0;
      if (wasLooking) optionsRef.current.onLook?.(lookYawRef.current);
      if (suppressPick) return;
      pick(event.clientX, event.clientY);
    };
    const onPointerUp = (event: PointerEvent) => {
      endLook(event);
    };
    const onPointerCancel = (event: PointerEvent) => {
      if (event.pointerId !== down.id) return;
      lookingRef.current = false;
      pointerDragged = false;
      renderer.domElement.classList.remove('is-looking');
      down.id = 0;
    };
    renderer.domElement.addEventListener('pointerdown', onPointerDown);
    renderer.domElement.addEventListener('pointermove', onPointerMove);
    renderer.domElement.addEventListener('pointerup', onPointerUp);
    renderer.domElement.addEventListener('pointercancel', onPointerCancel);

    let splatDispose: (() => void) | undefined;
    let splatCancelled = false;
    let shellMeshes: THREE.Mesh[] = [];
    void loadArenaShellMeshes()
      .then((meshes) => {
        if (splatCancelled) {
          disposeArenaShellMeshes(meshes);
          return;
        }
        shellMeshes = meshes;
        for (const mesh of meshes) shellGroup.add(mesh);
      })
      .catch(() => undefined);
    const splatUrl = foyerSplatUrl();
    if (splatUrl) {
      void attachFoyerSplat(splatHost, splatUrl)
        .then((dispose) => {
          if (splatCancelled) {
            dispose();
            return;
          }
          splatDispose = dispose;
        })
        .catch(() => undefined);
    }

    let frame = 0;
    const render = () => {
      frame = window.requestAnimationFrame(render);
      const firstPerson = optionsRef.current.cameraMode === 'firstPerson';
      const follow = optionsRef.current.followPose;
      const idlePose = optionsRef.current.playerWorld;
      const pose = firstPerson
        ? follow ??
          (idlePose
            ? { ...idlePose, bearing: optionsRef.current.playerBearing ?? 0 }
            : null)
        : null;
      if (firstPerson && pose) {
        if (!lookingRef.current) lookYawRef.current = pose.bearing;
        applyFirstPersonCamera(
          camera,
          { ...pose, bearing: lookYawRef.current },
          optionsRef.current.eyeHeightM ?? DEFAULT_EYE_M,
          lookPitchRef.current,
        );
      } else if (flyRef.current === null) {
        controls.update();
      }
      renderer.render(scene, camera);
    };
    render();

    const resize = () => {
      const nextW = Math.max(1, host.clientWidth);
      const nextH = Math.max(1, host.clientHeight);
      camera.aspect = nextW / nextH;
      camera.updateProjectionMatrix();
      renderer.setSize(nextW, nextH, false);
    };
    const ro = new ResizeObserver(resize);
    ro.observe(host);

    return () => {
      splatCancelled = true;
      splatDispose?.();
      disposeArenaShellMeshes(shellMeshes);
      shellMeshes = [];
      if (flyRef.current !== null) {
        window.cancelAnimationFrame(flyRef.current);
        flyRef.current = null;
      }
      window.cancelAnimationFrame(frame);
      ro.disconnect();
      renderer.domElement.removeEventListener('pointerdown', onPointerDown);
      renderer.domElement.removeEventListener('pointermove', onPointerMove);
      renderer.domElement.removeEventListener('pointerup', onPointerUp);
      renderer.domElement.removeEventListener('pointercancel', onPointerCancel);
      controls.dispose();
      floor.geometry.dispose();
      (floor.material as THREE.Material).dispose();
      chairMat.dispose();
      chairGeoms.orange.dispose();
      chairGeoms.white.dispose();
      orangeMesh.dispose();
      whiteMesh.dispose();
      highlight.geometry.dispose();
      (highlight.material as THREE.Material).dispose();
      player.geometry.dispose();
      (player.material as THREE.Material).dispose();
      for (const child of [...pinGroup.children]) {
        pinGroup.remove(child);
        if (child instanceof THREE.Mesh) (child.material as THREE.Material).dispose();
      }
      for (const child of [...routeGroup.children]) {
        routeGroup.remove(child);
        if (child instanceof THREE.Mesh) {
          child.geometry.dispose();
          (child.material as THREE.Material).dispose();
        }
      }
      pinGeom.dispose();
      if (graphGroupRef.current) {
        disposeGateGraphGroup(graphGroupRef.current);
        graphGroupRef.current = null;
      }
      renderer.dispose();
      host.replaceChildren();
      controlsRef.current = null;
      highlightRef.current = null;
      pinGroupRef.current = null;
      pinGeomRef.current = null;
      routeGroupRef.current = null;
      playerRef.current = null;
      cameraRef.current = null;
    };
  }, [hostRef]);

  useEffect(() => {
    const highlight = highlightRef.current;
    if (!highlight) return;
    const seat = getSeatRecord(options.selectedSeatId);
    if (!seat) {
      highlight.visible = false;
      return;
    }
    highlight.visible = true;
    highlight.position.set(seat.x, seat.y + 0.42, seat.z);
  }, [options.selectedSeatId]);

  useEffect(() => {
    if (options.following || options.cameraMode === 'firstPerson') {
      if (flyRef.current !== null) {
        window.cancelAnimationFrame(flyRef.current);
        flyRef.current = null;
      }
      return;
    }
    if (options.flyNonce === flyNonceRef.current) return;
    flyNonceRef.current = options.flyNonce;
    if (options.flyNonce <= 0) return;
    const controls = controlsRef.current;
    const camera = cameraRef.current;
    if (!controls || !camera) return;
    const seat = getSeatRecord(options.selectedSeatId);
    const dest = seat
      ? seatCameraPos(seat)
      : arenaOverviewCam();
    animateOrbit(camera, controls, dest, flyRef);
  }, [options.flyNonce, options.selectedSeatId, options.following, options.cameraMode]);

  useEffect(() => {
    const controls = controlsRef.current;
    const camera = cameraRef.current;
    if (!controls || !camera) return;
    const firstPerson = options.cameraMode === 'firstPerson';
    controls.enabled = !firstPerson;
    controls.enablePan = false;
    controls.enableDamping = !firstPerson && !prefersReducedMotion();
    camera.fov = firstPerson ? FOLLOW_FOV : OVERVIEW_FOV;
    camera.near = firstPerson ? FOLLOW_NEAR : OVERVIEW_NEAR;
    camera.updateProjectionMatrix();
    if (firstPerson) {
      cameraModeInitRef.current = false;
      if (flyRef.current !== null) {
        window.cancelAnimationFrame(flyRef.current);
        flyRef.current = null;
      }
      lookPitchRef.current = -0.12;
      lookYawRef.current = optionsRef.current.playerBearing ?? 0;
      return;
    }
    if (cameraModeInitRef.current) {
      cameraModeInitRef.current = false;
      return;
    }
    animateOrbit(camera, controls, arenaOverviewCam(), flyRef);
  }, [options.cameraMode]);

  useEffect(() => {
    const wasFollowing = wasFollowingRef.current;
    wasFollowingRef.current = Boolean(options.following);
    if (options.following || !wasFollowing) return;
    if (optionsRef.current.cameraMode === 'firstPerson') return;
    const camera = cameraRef.current;
    const controls = controlsRef.current;
    if (!camera || !controls) return;
    animateOrbit(camera, controls, arenaOverviewCam(), flyRef);
  }, [options.following]);

  useEffect(() => {
    const group = routeGroupRef.current;
    if (!group) return;
    while (group.children.length) {
      const child = group.children[0];
      group.remove(child);
      if (child instanceof THREE.Mesh) {
        child.geometry.dispose();
        (child.material as THREE.Material).dispose();
      }
    }
    const pts = options.routeWorld;
    if (!pts || pts.length < 2) return;
    const vectors = pts.map((p) => new THREE.Vector3(p.x, p.y + 0.12, p.z));
    let length = 0;
    for (let i = 1; i < vectors.length; i++) length += vectors[i].distanceTo(vectors[i - 1]);
    if (length < 0.2) return;
    const curve = new THREE.CatmullRomCurve3(vectors, false, 'catmullrom', 0.15);
    const tubular = Math.min(240, Math.max(16, Math.round(length * 2)));
    const geom = new THREE.TubeGeometry(curve, tubular, 0.16, 6, false);
    const mesh = new THREE.Mesh(geom, new THREE.MeshBasicMaterial({ color: HIGHLIGHT_YELLOW }));
    mesh.renderOrder = 5;
    group.add(mesh);
  }, [options.routeWorld]);

  useEffect(() => {
    const group = pinGroupRef.current;
    if (!group) return;
    while (group.children.length) {
      const child = group.children[0];
      group.remove(child);
      if (child instanceof THREE.Mesh) {
        (child.material as THREE.Material).dispose();
      }
    }
    const geom = pinGeomRef.current;
    if (!geom) return;
    for (const pin of options.pins) {
      const color = PIN_KIND_COLORS[pin.kind] ?? '#ffffff';
      const mesh = new THREE.Mesh(
        geom,
        new THREE.MeshBasicMaterial({ color, wireframe: pin.id === options.routePinId }),
      );
      mesh.position.set(pin.worldX * 0.01, pin.worldY * 0.01, pin.worldZ * 0.01);
      mesh.userData.pinId = pin.id;
      if (pin.id === options.routePinId) mesh.scale.setScalar(1.35);
      group.add(mesh);
    }
  }, [options.pins, options.routePinId]);

  useEffect(() => {
    const playerMesh = playerRef.current;
    if (!(playerMesh instanceof THREE.Mesh)) return;
    if (!options.playerWorld || options.cameraMode === 'firstPerson') {
      playerMesh.visible = false;
      return;
    }
    playerMesh.visible = true;
    playerMesh.position.set(options.playerWorld.x, options.playerWorld.y + 0.7, options.playerWorld.z);
    playerMesh.rotation.y = ((options.playerBearing ?? 0) * Math.PI) / 180;
  }, [options.playerWorld, options.playerBearing, options.cameraMode]);

  useEffect(() => {
    const group = graphGroupRef.current;
    const view = options.gateGraph;
    if (!group) return undefined;
    if (!view || !view.visible) {
      group.visible = false;
      return undefined;
    }
    const overlay: typeof view = {
      ...view,
      playerWorld: options.playerWorld,
      firstPerson: options.cameraMode === 'firstPerson',
    };
    let cancelled = false;
    const run = () => {
      if (cancelled) return;
      void syncGateGraph(group, overlay);
    };
    const delay = overlay.firstPerson || options.following ? 50 : 0;
    const timer = window.setTimeout(run, delay);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [options.cameraMode, options.following, options.gateGraph, options.playerWorld]);

  return { zoomIn, zoomOut };
}
