import { useCallback, useEffect, useRef } from 'react';
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

import type { CmsPin } from '../../../services/cmsRows';
import type { SeatWorldM } from './seatsLookup';
import { SEAT_CENTER, SEAT_RECORDS, SEAT_SPAN, getSeatRecord } from './seatsLookup';
import { PIN_KIND_COLORS, colorForSection } from './sectionColors';
import { attachFoyerSplat, foyerSplatUrl } from './foyerSplat';

const OVERVIEW_RADIUS = Math.max(SEAT_SPAN.x, SEAT_SPAN.z) * 0.72;
const MIN_RADIUS = 14;
const MAX_RADIUS = OVERVIEW_RADIUS * 1.8;
const FLY_MS = 900;
const CLICK_PX = 8;
const HIGHLIGHT_YELLOW = 0xdcff7d;

type FollowPose = SeatWorldM & { bearing: number };

type SeatBowlOptions = {
  selectedSeatId: string | null;
  flyNonce: number;
  pins: CmsPin[];
  routePinId?: string | null;
  routeWorld?: readonly SeatWorldM[];
  following?: boolean;
  followPose?: FollowPose | null;
  playerWorld: SeatWorldM | null;
  playerBearing?: number;
  onPickSeat: (id: string) => void;
  onPickPin: (pin: CmsPin) => void;
};

function prefersReducedMotion(): boolean {
  return typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

function circleTexture(): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 64;
  canvas.height = 64;
  const ctx = canvas.getContext('2d');
  if (!ctx) return new THREE.CanvasTexture(canvas);
  ctx.clearRect(0, 0, 64, 64);
  ctx.fillStyle = '#ffffff';
  ctx.beginPath();
  ctx.arc(32, 32, 28, 0, Math.PI * 2);
  ctx.fill();
  const texture = new THREE.CanvasTexture(canvas);
  texture.needsUpdate = true;
  return texture;
}

function hexToRgb(hex: string): [number, number, number] {
  const v = hex.replace('#', '');
  const n = Number.parseInt(v.length === 3 ? v.split('').map((c) => c + c).join('') : v, 16);
  return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
}

function overviewCameraPos(target: THREE.Vector3): THREE.Vector3 {
  return new THREE.Vector3(target.x, target.y + SEAT_SPAN.y * 1.35 + 18, target.z + OVERVIEW_RADIUS * 0.55);
}

function applyFollowCamera(
  camera: THREE.PerspectiveCamera,
  controls: OrbitControls,
  pose: FollowPose,
): void {
  const rad = (pose.bearing * Math.PI) / 180;
  const fx = Math.sin(rad);
  const fz = -Math.cos(rad);
  camera.position.set(pose.x - fx * 6.5, pose.y + 2.4, pose.z - fz * 6.5);
  controls.target.set(pose.x + fx * 4, pose.y + 1.2, pose.z + fz * 4);
  controls.update();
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
  const playerRef = useRef<THREE.Object3D | null>(null);
  const cameraRef = useRef<THREE.PerspectiveCamera | null>(null);
  const flyRef = useRef<number | null>(null);

  const zoomBy = useCallback((dir: 1 | -1) => {
    if (optionsRef.current.following) return;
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
    scene.background = new THREE.Color(0x120c24);

    const camera = new THREE.PerspectiveCamera(50, width / height, 0.5, 400);
    const target = new THREE.Vector3(SEAT_CENTER.x, SEAT_CENTER.y, SEAT_CENTER.z);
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
    controls.maxPolarAngle = Math.PI * 0.48;
    controls.minPolarAngle = 0.12;
    controls.update();
    controlsRef.current = controls;

    const splatHost = new THREE.Group();
    splatHost.renderOrder = 0;
    scene.add(splatHost);

    const positions = new Float32Array(SEAT_RECORDS.length * 3);
    const colors = new Float32Array(SEAT_RECORDS.length * 3);
    SEAT_RECORDS.forEach((seat, i) => {
      positions[i * 3] = seat.x;
      positions[i * 3 + 1] = seat.y;
      positions[i * 3 + 2] = seat.z;
      const [r, g, b] = hexToRgb(colorForSection(seat.section));
      colors[i * 3] = r;
      colors[i * 3 + 1] = g;
      colors[i * 3 + 2] = b;
    });
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    geometry.setAttribute('color', new THREE.BufferAttribute(colors, 3));
    const pointMap = circleTexture();
    const points = new THREE.Points(
      geometry,
      new THREE.PointsMaterial({
        size: 0.48,
        map: pointMap,
        transparent: true,
        alphaTest: 0.4,
        vertexColors: true,
        sizeAttenuation: true,
        depthWrite: false,
      }),
    );
    points.renderOrder = 1;
    scene.add(points);

    const highlight = new THREE.Mesh(
      new THREE.SphereGeometry(0.38, 20, 16),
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

    const player = new THREE.Mesh(
      new THREE.ConeGeometry(0.45, 1.4, 5),
      new THREE.MeshBasicMaterial({ color: 0xdcff7d }),
    );
    player.rotation.x = Math.PI;
    player.visible = false;
    scene.add(player);
    playerRef.current = player;

    const raycaster = new THREE.Raycaster();
    raycaster.params.Points = { threshold: 0.7 };
    const pointer = new THREE.Vector2();
    const down = { x: 0, y: 0, id: 0 };

    const placeHighlight = (id: string | null) => {
      const seat = getSeatRecord(id);
      if (!seat) {
        highlight.visible = false;
        return;
      }
      highlight.visible = true;
      highlight.position.set(seat.x, seat.y, seat.z);
    };
    placeHighlight(selectedRef.current);

    const pick = (clientX: number, clientY: number) => {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      const pinHits = raycaster.intersectObjects(pinGroup.children, false);
      const pinHit = pinHits[0];
      if (pinHit) {
        if (optionsRef.current.following) return;
        const pinId = pinHit.object.userData.pinId as string | undefined;
        const pin = optionsRef.current.pins.find((item) => item.id === pinId);
        if (pin) optionsRef.current.onPickPin(pin);
        return;
      }
      const hits = raycaster.intersectObject(points);
      const hit = hits[0];
      if (hit && hit.index !== undefined) {
        const seat = SEAT_RECORDS[hit.index];
        if (seat) optionsRef.current.onPickSeat(seat.id);
      }
    };

    const onPointerDown = (event: PointerEvent) => {
      down.x = event.clientX;
      down.y = event.clientY;
      down.id = event.pointerId;
    };
    const onPointerUp = (event: PointerEvent) => {
      if (event.pointerId !== down.id) return;
      const dx = event.clientX - down.x;
      const dy = event.clientY - down.y;
      if (dx * dx + dy * dy > CLICK_PX * CLICK_PX) return;
      pick(event.clientX, event.clientY);
    };
    renderer.domElement.addEventListener('pointerdown', onPointerDown);
    renderer.domElement.addEventListener('pointerup', onPointerUp);

    let splatDispose: (() => void) | undefined;
    let splatCancelled = false;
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
      const follow = optionsRef.current.followPose;
      if (optionsRef.current.following && follow) {
        applyFollowCamera(camera, controls, follow);
      } else {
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
      if (flyRef.current !== null) {
        window.cancelAnimationFrame(flyRef.current);
        flyRef.current = null;
      }
      window.cancelAnimationFrame(frame);
      ro.disconnect();
      renderer.domElement.removeEventListener('pointerdown', onPointerDown);
      renderer.domElement.removeEventListener('pointerup', onPointerUp);
      controls.dispose();
      geometry.dispose();
      (points.material as THREE.PointsMaterial).map?.dispose();
      (points.material as THREE.Material).dispose();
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
    highlight.position.set(seat.x, seat.y, seat.z);
  }, [options.selectedSeatId]);

  useEffect(() => {
    if (options.following) {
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
      : { position: overviewCameraPos(controls.target.clone()), target: new THREE.Vector3(SEAT_CENTER.x, SEAT_CENTER.y, SEAT_CENTER.z) };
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
  }, [options.flyNonce, options.selectedSeatId, options.following]);

  useEffect(() => {
    const controls = controlsRef.current;
    if (!controls) return;
    controls.enabled = !options.following;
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
    const geom = new THREE.TubeGeometry(curve, tubular, 0.11, 6, false);
    const mesh = new THREE.Mesh(geom, new THREE.MeshBasicMaterial({ color: HIGHLIGHT_YELLOW }));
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
    const player = playerRef.current;
    if (!(player instanceof THREE.Mesh)) return;
    if (!options.playerWorld) {
      player.visible = false;
      return;
    }
    player.visible = true;
    player.position.set(options.playerWorld.x, options.playerWorld.y + 0.7, options.playerWorld.z);
    player.rotation.y = ((options.playerBearing ?? 0) * Math.PI) / 180;
  }, [options.playerWorld, options.playerBearing]);

  return { zoomIn, zoomOut };
}
