import {
  AppStreamer,
  DirectConfig,
  StreamEvent,
  StreamProps,
  StreamType,
} from "@nvidia/omniverse-webrtc-streaming-library";
import "./styles.css";

const statusEl = document.querySelector("#status") as HTMLElement;

const redirectedToHttp = redirectToHttp();
const params = new URLSearchParams(window.location.search);
const server = params.get("server") || "";
const signalingPort = Number(params.get("signalingPort") || "49100");
const mediaPortParam = params.get("mediaPort");
const mediaPort = mediaPortParam ? Number(mediaPortParam) : undefined;

if (!redirectedToHttp && !server) {
  setStatus("Missing stream server. Return to the landing page and start a session.");
} else if (!redirectedToHttp) {
  void connect();
}

async function connect() {
  setStatus("Connecting to cloud stream...");

  const streamConfig: DirectConfig = {
    videoElementId: "remote-video",
    audioElementId: "remote-audio",
    authenticate: false,
    maxReconnects: 0,
    signalingServer: server,
    signalingPort,
    mediaServer: server,
    ...(mediaPort !== undefined && { mediaPort }),
    nativeTouchEvents: true,
    width: 1920,
    height: 1080,
    fps: 60,
    onUpdate: handleUpdate,
    onStart: handleStart,
    onCustomEvent: () => undefined,
    onStop: () => setStatus("Stream stopped."),
    onTerminate: () => setStatus("Stream terminated."),
  };

  const streamProps: StreamProps = {
    streamSource: StreamType.DIRECT,
    streamConfig,
  };

  try {
    await AppStreamer.connect(streamProps);
  } catch (error) {
    console.error(error);
    setStatus("Could not connect to the cloud stream.");
  }
}

function handleStart(_event: StreamEvent) {
  setStatus("Connected.");
  const video = document.querySelector("#remote-video") as HTMLVideoElement | null;
  video?.focus();
}

function handleUpdate(event: StreamEvent) {
  if (event?.message) {
    setStatus(String(event.message));
  }
}

function setStatus(value: string) {
  statusEl.textContent = value;
}

function redirectToHttp() {
  const shouldRedirect =
    window.location.protocol === "https:" &&
    window.location.hostname !== "localhost" &&
    window.location.hostname !== "127.0.0.1";

  if (shouldRedirect) {
    const httpUrl = new URL(window.location.href);
    httpUrl.protocol = "http:";
    window.location.replace(httpUrl.toString());
  }

  return shouldRedirect;
}
