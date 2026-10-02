const POLL_INTERVAL_MS = 5000;
const ESTIMATED_STARTUP_SECONDS = 900;
const CIRCULAR_CIRCUMFERENCE = 2 * Math.PI * 108;
/** Hold the logo animation before the first status view. Matches logo-animation.gif (~3.3s). */
const INTRO_MIN_MS = 3400;
const config = window.ACCESSCITY_PIXEL_STREAMING_CONFIG || {};

const landing = document.querySelector(".landing");
const panels = {
  logo: document.querySelector('[data-panel="logo"]'),
  warm: document.querySelector('[data-panel="warm"]'),
  cold: document.querySelector('[data-panel="cold"]'),
  circular: document.querySelector('[data-panel="circular"]'),
  starting: document.querySelector('[data-panel="starting"]'),
  error: document.querySelector('[data-panel="error"]'),
};
const stepInWarm = document.querySelector("#step-in-warm");
const stepInCold = document.querySelector("#step-in-cold");
const stepInError = document.querySelector("#step-in-error");
const errorTitle = document.querySelector("#error-title");
const errorCopy = document.querySelector("#error-copy");
const circularMinutes = document.querySelector("#circular-minutes");
const circularProgress = document.querySelector(".circular-progress");
const circularFill = document.querySelector(".circular-progress__fill");
const linearProgress = document.querySelector(".linear-progress");
const linearFill = document.querySelector("#linear-progress-fill");

let activeSessionId = "";
let activeLease = null;
let pollTimer = 0;
let availabilityTimer = 0;
/** @type {"warm" | "cold"} */
let lastOfferMode = "warm";
let sessionInProgress = false;
let errorRetryAllowed = false;
let introFinished = false;
const introReady = new Promise((resolve) => {
  window.setTimeout(() => {
    introFinished = true;
    resolve();
  }, INTRO_MIN_MS);
});

stepInWarm.addEventListener("click", () => {
  void startSession();
});
stepInCold.addEventListener("click", () => {
  void startSession();
});
stepInError.addEventListener("click", () => {
  void startSession();
});

void checkAvailability();

async function checkAvailability() {
  if (sessionInProgress) {
    return;
  }

  const brokerUrl = getBrokerUrl();

  if (!brokerUrl) {
    await revealAfterIntro(() => {
      showError(
        "Streaming is not available yet.",
        "The streaming service endpoint has not been configured.",
      );
      setStepInEnabled(false);
    });
    return;
  }

  try {
    const availability = await getAvailability();
    if (!availability.available) {
      await revealAfterIntro(() => {
        setUnavailableMessage(availability);
      });
      return;
    }

    await revealAfterIntro(() => {
      if (availability.readyWarmWorkers > 0) {
        lastOfferMode = "warm";
        errorRetryAllowed = false;
        setView("warm");
      } else {
        lastOfferMode = "cold";
        errorRetryAllowed = false;
        setView("cold");
      }
      setStepInEnabled(true);
      startAvailabilityPolling();
    });
  } catch (error) {
    activeSessionId = "";
    await revealAfterIntro(() => {
      showError("Streaming is not available right now.", error.message);
      setStepInEnabled(false);
    });
  }
}

async function revealAfterIntro(applyStatus) {
  if (!introFinished) {
    await introReady;
  }
  if (sessionInProgress) {
    return;
  }
  applyStatus();
}

async function startSession() {
  const brokerUrl = getBrokerUrl();

  if (!brokerUrl) {
    showError(
      "Streaming is not available yet.",
      "The streaming service endpoint has not been configured.",
    );
    setStepInEnabled(false);
    return;
  }

  stopAvailabilityPolling();
  setStepInEnabled(false);
  sessionInProgress = true;
  showStartingView(null);

  try {
    const availability = await getAvailability();
    if (!availability.available) {
      sessionInProgress = false;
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
      sessionInProgress = false;
      if (response.status === 503) {
        setUnavailableMessage(payload);
        return;
      }

      throw new Error(payload.message || `Session request failed with ${response.status}`);
    }

    activeSessionId = payload.sessionId;
    activeLease = payload;
    if (payload.status === "ready" || payload.workerStatus === "ready") {
      if (payload.publicIp && payload.signalingPort) {
        redirectToStream(payload);
        return;
      }
    }
    showStartingView(payload);
    startPolling();
  } catch (error) {
    activeSessionId = "";
    sessionInProgress = false;
    showError("Streaming is not available right now.", error.message, true);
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

    if (payload.status === "ready" || payload.workerStatus === "ready") {
      setProgress(100);
      redirectToStream({
        ...activeLease,
        ...payload,
        connectionToken: payload.connectionToken || activeLease?.connectionToken,
        sessionGeneration: payload.sessionGeneration || activeLease?.sessionGeneration,
      });
      stopPolling();
      return;
    }

    if (payload.status === "error" || payload.workerStatus === "error") {
      sessionInProgress = false;
      showError(
        "Streaming is not available right now.",
        "The streaming instance reported an error while starting.",
      );
      stopPolling();
      return;
    }

    showStartingView(payload);
  } catch (error) {
    sessionInProgress = false;
    showError("Streaming is not available right now.", error.message);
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

function setUnavailableMessage(_availability) {
  setStepInEnabled(false);
  showError(
    "Instance not available",
    "No instance is available right now. Please try again later.",
  );
}

function redirectToStream(session) {
  if (!session.publicIp || !session.signalingPort) {
    sessionInProgress = false;
    showError(
      "Streaming is not available right now.",
      "The streaming instance did not report a connection endpoint.",
    );
    return;
  }

  setView("starting");
  setProgress(100);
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
  const brokerUrl = getBrokerUrl();
  if (brokerUrl) {
    url.searchParams.set("broker", brokerUrl);
  }
  return url.toString();
}

function showStartingView(session) {
  const estimate = getSessionEstimate(session);

  if (lastOfferMode === "cold" && estimate.remainingSeconds >= 60) {
    setView("circular");
    circularMinutes.textContent = String(estimate.remainingMinutes);
    setProgress(estimate.percent, { circular: true });
    return;
  }

  setView("starting");
  setProgress(estimate.percent, { circular: false });
}

function getSessionEstimate(session) {
  if (!session) {
    return {
      percent: lastOfferMode === "warm" ? 12 : 4,
      remainingSeconds: ESTIMATED_STARTUP_SECONDS,
      remainingMinutes: Math.ceil(ESTIMATED_STARTUP_SECONDS / 60),
    };
  }

  const timestamp = Number(session.createdAt || session.updatedAt || 0);
  if (!timestamp) {
    return {
      percent: 8,
      remainingSeconds: ESTIMATED_STARTUP_SECONDS,
      remainingMinutes: Math.ceil(ESTIMATED_STARTUP_SECONDS / 60),
    };
  }

  const elapsedSeconds = Math.max(Math.floor(Date.now() / 1000) - timestamp, 0);
  const remainingSeconds = Math.max(ESTIMATED_STARTUP_SECONDS - elapsedSeconds, 0);
  const rawPercent = (elapsedSeconds / ESTIMATED_STARTUP_SECONDS) * 100;
  const percent = Math.min(Math.max(rawPercent, 4), 90);

  return {
    percent,
    remainingSeconds,
    remainingMinutes: Math.max(Math.ceil(remainingSeconds / 60), 1),
  };
}

function setProgress(percent, options = {}) {
  const clamped = Math.min(Math.max(Number(percent) || 0, 0), 100);
  const useCircular = options.circular === true || landing.dataset.view === "circular";

  if (useCircular && circularFill && circularProgress) {
    const offset = CIRCULAR_CIRCUMFERENCE * (1 - clamped / 100);
    circularFill.style.strokeDashoffset = String(offset);
    circularProgress.setAttribute("aria-valuenow", String(Math.round(clamped)));
  }

  if (linearFill && linearProgress) {
    linearFill.style.width = `${clamped}%`;
    linearProgress.setAttribute("aria-valuenow", String(Math.round(clamped)));
  }
}

function showError(title, copy, allowRetry = false) {
  errorTitle.textContent = title;
  errorCopy.textContent = copy;
  errorRetryAllowed = Boolean(allowRetry);
  setView("error");
  setStepInEnabled(allowRetry);
}

function setView(view) {
  landing.dataset.view = view;
  for (const [name, panel] of Object.entries(panels)) {
    if (!panel) {
      continue;
    }
    panel.hidden = name !== view;
  }
}

function setStepInEnabled(enabled) {
  stepInWarm.disabled = !enabled;
  stepInCold.disabled = !enabled;
  stepInError.hidden = !(enabled && errorRetryAllowed && landing.dataset.view === "error");
  stepInError.disabled = !enabled;
}

function getBrokerUrl() {
  return String(config.brokerApiEndpoint || "").trim().replace(/\/+$/, "");
}

async function parseJson(response) {
  const text = await response.text();
  return text ? JSON.parse(text) : {};
}
