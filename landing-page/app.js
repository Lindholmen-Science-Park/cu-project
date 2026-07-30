const POLL_INTERVAL_MS = 5000;
const ESTIMATED_STARTUP_SECONDS = 900;
const config = window.ACCESSCITY_PIXEL_STREAMING_CONFIG || {};

const message = document.querySelector("#message");
const statusPill = document.querySelector("#status-pill");
const statusCopy = document.querySelector("#status-copy");
const stepInButton = document.querySelector("#step-in-button");

let activeSessionId = "";
let pollTimer = 0;
let availabilityTimer = 0;

stepInButton.addEventListener("click", () => {
  void startSession();
});

void checkAvailability();

async function checkAvailability() {
  const brokerUrl = getBrokerUrl();

  if (!brokerUrl) {
    setStatus("error", "Unavailable");
    setMessage("Streaming is not available yet.");
    setStatusCopy("The streaming service endpoint has not been configured.");
    setStepInEnabled(false);
    return;
  }

  try {
    const availability = await getAvailability();
    if (!availability.available) {
      setUnavailableMessage(availability);
      return;
    }

    if (availability.readyWarmWorkers > 0) {
      setStatus("ready", "Instance available");
      setMessage("Ready to step in.");
      setStatusCopy("A streaming instance is ready. Press Step in to start your session.");
    } else {
      setStatus("starting", "Instance starting");
      setMessage("Cloud stream is warming up.");
      setStatusCopy("No ready instance is available yet. Press Step in to reserve the next one; startup can take about 10-15 minutes.");
    }
    setStepInEnabled(true);
    startAvailabilityPolling();
  } catch (error) {
    activeSessionId = "";
    setStatus("error", "Unavailable");
    setMessage("Streaming is not available right now.");
    setStatusCopy(error.message);
    setStepInEnabled(false);
  }
}

async function startSession() {
  const brokerUrl = getBrokerUrl();

  if (!brokerUrl) {
    setStatus("error", "Unavailable");
    setMessage("Streaming is not available yet.");
    setStatusCopy("The streaming service endpoint has not been configured.");
    setStepInEnabled(false);
    return;
  }

  stopAvailabilityPolling();
  setStepInEnabled(false);
  setStatus("starting", "Starting");
  setMessage("Connecting to cloud stream...");
  setStatusCopy("We are assigning a streaming instance to you now.");

  try {
    const availability = await getAvailability();
    if (!availability.available) {
      setUnavailableMessage(availability);
      return;
    }

    const response = await fetch(`${brokerUrl}/sessions`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ label: "landing-page" }),
    });

    const payload = await parseJson(response);
    if (!response.ok) {
      if (response.status === 503) {
        setUnavailableMessage(payload);
        return;
      }

      throw new Error(payload.message || `Session request failed with ${response.status}`);
    }

    activeSessionId = payload.sessionId;
    setMessage("Cloud stream is starting...");
    setStatusCopy("You will be redirected automatically when the stream is ready.");
    startPolling();
  } catch (error) {
    activeSessionId = "";
    setStatus("error", "Unavailable");
    setMessage("Streaming is not available right now.");
    setStatusCopy(error.message);
    setStepInEnabled(true);
  }
}

function startPolling() {
  stopPolling();
  pollTimer = window.setInterval(() => {
    void pollSession();
  }, POLL_INTERVAL_MS);
  void pollSession();
}

function stopPolling() {
  if (pollTimer) {
    window.clearInterval(pollTimer);
    pollTimer = 0;
  }
}

function startAvailabilityPolling() {
  if (availabilityTimer) {
    return;
  }

  availabilityTimer = window.setInterval(() => {
    void checkAvailability();
  }, 30000);
}

function stopAvailabilityPolling() {
  if (availabilityTimer) {
    window.clearInterval(availabilityTimer);
    availabilityTimer = 0;
  }
}

async function pollSession() {
  if (!activeSessionId) {
    stopPolling();
    return;
  }

  try {
    const response = await fetch(`${getBrokerUrl()}/sessions/${activeSessionId}`);
    const payload = await parseJson(response);
    if (!response.ok) {
      throw new Error(payload.message || `Status request failed with ${response.status}`);
    }

    setStatus("starting", "Preparing stream");

    if (payload.status === "ready" || payload.workerStatus === "ready") {
      redirectToStream(payload);
      stopPolling();
      return;
    }

    if (payload.status === "error" || payload.workerStatus === "error") {
      setStatus("error", "Unavailable");
      setMessage("Streaming is not available right now.");
      setStatusCopy("The streaming instance reported an error while starting.");
      stopPolling();
      return;
    }

    setMessage("Cloud stream is starting...");
    setStatusCopy(getSessionWaitCopy(payload));
  } catch (error) {
    setStatus("error", "Unavailable");
    setMessage("Streaming is not available right now.");
    setStatusCopy(error.message);
    stopPolling();
  }
}

async function getAvailability() {
  const response = await fetch(`${getBrokerUrl()}/availability`);
  const payload = await parseJson(response);
  if (!response.ok) {
    throw new Error(payload.message || `Availability request failed with ${response.status}`);
  }
  return payload;
}

function setUnavailableMessage(availability) {
  setStatus("error", "Unavailable");
  setStepInEnabled(false);

  if (availability.errorType === "capacity_unavailable") {
    setMessage("Cloud streaming capacity is temporarily unavailable.");
    setStatusCopy("AWS does not currently have enough GPU capacity in the configured availability zones. Please try again later.");
    return;
  }

  if (!availability.workerConfigured) {
    setMessage("Streaming is not available yet.");
    setStatusCopy("There are currently no streaming instances configured.");
    return;
  }

  setMessage("All streaming instances are currently in use.");
  setStatusCopy("Please try again later.");
}

function redirectToStream(session) {
  if (!session.publicIp || !session.signalingPort) {
    setStatus("error", "Unavailable");
    setMessage("Streaming is not available right now.");
    setStatusCopy("The streaming instance did not report a connection endpoint.");
    return;
  }

  setStatus("ready", "Redirecting");
  setMessage("Opening cloud stream...");
  setStatusCopy("Your browser is being redirected to the streaming session.");
  window.location.replace(buildViewerUrl(session));
}

function buildViewerUrl(session) {
  const viewerUrl = String(config.viewerUrl || "").trim();
  if (!viewerUrl) {
    throw new Error("The stream viewer URL has not been configured.");
  }

  const url = new URL(viewerUrl);
  url.searchParams.set("server", session.publicIp);
  url.searchParams.set("signalingPort", session.signalingPort);
  if (session.mediaPort) {
    url.searchParams.set("mediaPort", session.mediaPort);
  }
  if (session.sessionId) {
    url.searchParams.set("sessionId", session.sessionId);
  }
  if (session.connectionToken) {
    url.searchParams.set("connectionToken", session.connectionToken);
  }
  if (session.sessionGeneration) {
    url.searchParams.set("generation", session.sessionGeneration);
  }
  return url.toString();
}

function setStatus(status, label = status) {
  const normalizedStatus = String(status || "idle").toLowerCase();
  const className =
    normalizedStatus === "ready"
      ? "status-ready"
      : normalizedStatus === "error"
        ? "status-error"
        : normalizedStatus === "idle"
          ? "status-idle"
          : "status-starting";

  statusPill.className = `status-pill ${className}`;
  statusPill.textContent = label;
}

function setMessage(value) {
  message.textContent = value;
}

function setStatusCopy(value) {
  statusCopy.textContent = value;
}

function getSessionWaitCopy(session) {
  const timestamp = Number(session.createdAt || session.updatedAt || 0);
  if (!timestamp) {
    return "You will be redirected automatically when the stream is ready. This can take about 10-15 minutes.";
  }

  const elapsedSeconds = Math.max(Math.floor(Date.now() / 1000) - timestamp, 0);
  const remainingSeconds = ESTIMATED_STARTUP_SECONDS - elapsedSeconds;
  if (remainingSeconds <= 0) {
    return "The stream is taking longer than usual, but we are still waiting for it to become ready.";
  }

  return `Session available in approximately ${formatDuration(remainingSeconds)}. You will be redirected automatically.`;
}

function formatDuration(seconds) {
  const minutes = Math.ceil(seconds / 60);
  if (minutes <= 1) {
    return "1 minute";
  }
  return `${minutes} minutes`;
}

function setStepInEnabled(enabled) {
  stepInButton.hidden = false;
  stepInButton.disabled = !enabled;
}

function getBrokerUrl() {
  return String(config.brokerApiEndpoint || "").trim().replace(/\/+$/, "");
}

async function parseJson(response) {
  const text = await response.text();
  return text ? JSON.parse(text) : {};
}
