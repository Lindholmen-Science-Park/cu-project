import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import * as THREE from 'three';

type Video360PlayerProps = {
  src: string;
};

type PlayerStatus = 'loading' | 'ready' | 'fallback' | 'error';

export function Video360Player({ src }: Video360PlayerProps) {
  const { t } = useTranslation();
  const hostRef = useRef<HTMLDivElement>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [status, setStatus] = useState<PlayerStatus>('loading');

  useEffect(() => {
    setStatus('loading');
    const video = document.createElement('video');
    video.crossOrigin = 'anonymous';
    video.playsInline = true;
    video.preload = 'auto';
    video.muted = true;
    video.loop = true;
    videoRef.current = video;

    const onMeta = () => {
      video.removeEventListener('loadedmetadata', onMeta);
      setStatus('ready');
    };
    const onError = () => {
      setStatus('fallback');
    };
    video.addEventListener('loadedmetadata', onMeta);
    video.addEventListener('error', onError);
    video.src = src;
    video.load();

    return () => {
      video.removeEventListener('loadedmetadata', onMeta);
      video.removeEventListener('error', onError);
      video.pause();
      video.removeAttribute('src');
      video.load();
      videoRef.current = null;
    };
  }, [src]);

  useEffect(() => {
    const host = hostRef.current;
    const video = videoRef.current;
    if (status !== 'ready' || !host || !video) return undefined;

    const width = Math.max(1, host.clientWidth);
    const height = Math.max(1, host.clientHeight);
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(75, width / height, 0.1, 1100);
    camera.position.set(0, 0, 0);

    const geometry = new THREE.SphereGeometry(500, 60, 40);
    geometry.scale(-1, 1, 1);
    const texture = new THREE.VideoTexture(video);
    texture.colorSpace = THREE.SRGBColorSpace;
    texture.minFilter = THREE.LinearFilter;
    texture.magFilter = THREE.LinearFilter;
    const material = new THREE.MeshBasicMaterial({ map: texture });
    scene.add(new THREE.Mesh(geometry, material));

    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
    renderer.setPixelRatio(window.devicePixelRatio || 1);
    renderer.setSize(width, height, false);
    renderer.domElement.style.width = '100%';
    renderer.domElement.style.height = '100%';
    renderer.domElement.style.display = 'block';
    renderer.domElement.style.touchAction = 'none';
    host.replaceChildren(renderer.domElement);

    let yaw = 0;
    let pitch = 0;
    let dragging = false;
    let lastX = 0;
    let lastY = 0;
    let raf = 0;

    const tick = () => {
      const phi = THREE.MathUtils.degToRad(90 - pitch);
      const theta = THREE.MathUtils.degToRad(yaw);
      camera.lookAt(Math.sin(phi) * Math.cos(theta), Math.cos(phi), Math.sin(phi) * Math.sin(theta));
      renderer.render(scene, camera);
      raf = requestAnimationFrame(tick);
    };
    const onPointerDown = (event: PointerEvent) => {
      dragging = true;
      lastX = event.clientX;
      lastY = event.clientY;
      host.setPointerCapture(event.pointerId);
    };
    const onPointerMove = (event: PointerEvent) => {
      if (!dragging) return;
      yaw -= (event.clientX - lastX) * 0.2;
      pitch = Math.max(-85, Math.min(85, pitch + (event.clientY - lastY) * 0.2));
      lastX = event.clientX;
      lastY = event.clientY;
    };
    const onPointerUp = () => {
      dragging = false;
    };
    const onResize = () => {
      const w = Math.max(1, host.clientWidth);
      const h = Math.max(1, host.clientHeight);
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
    };

    host.addEventListener('pointerdown', onPointerDown);
    host.addEventListener('pointermove', onPointerMove);
    host.addEventListener('pointerup', onPointerUp);
    const resizeObserver = new ResizeObserver(onResize);
    resizeObserver.observe(host);
    tick();
    void video.play().catch(() => undefined);

    return () => {
      cancelAnimationFrame(raf);
      resizeObserver.disconnect();
      host.removeEventListener('pointerdown', onPointerDown);
      host.removeEventListener('pointermove', onPointerMove);
      host.removeEventListener('pointerup', onPointerUp);
      texture.dispose();
      material.dispose();
      geometry.dispose();
      renderer.dispose();
      host.replaceChildren();
    };
  }, [status, src]);

  if (status === 'fallback') {
    return <video className="media-video" src={src} controls playsInline autoPlay />;
  }

  return (
    <div className="media-360-wrap">
      {status === 'loading' ? (
        <p className="media-status" role="status">
          {t('media.loading')}
        </p>
      ) : null}
      {status === 'error' ? (
        <p className="media-status" role="alert">
          {t('media.failed')}
        </p>
      ) : null}
      {status === 'ready' ? <div ref={hostRef} className="media-360" /> : null}
    </div>
  );
}
