import omni.ext

from .message_utils import register_outbound_events
from .services.kit_services.messaging_bridge_service import IncomingMessageBridge


class MessagingCoreExtension(omni.ext.IExt):
    """
    Starts the inbound wrapper-message bridge and registers outbound event types early,
    so other extensions can safely dispatch events before the stage opens.

    Diagnostics: use print() (carb logs not reliably visible).
    """

    def on_startup(self, ext_id: str):
        self._ext_id = ext_id

        # Register outbound event types before any other extension dispatches them
        outbound_events = [
            # Scene lifecycle
            "scene.loaded",
            "scene.loading",
            # Loading phase (step-by-step for client UI and debugging)
            "loading.phase",
            # Stage loading/progress
            "openedStageResult",
            "updateProgressAmount",
            "updateProgressActivity",
            "loadingStateResponse",
            # Misc responses used by legacy UI/features (safe to register even if unused)
            "resetStageResponse",
            "cameraViewSwitchResponse",
            "viewTransitionReady",
            "fixedCameraStatus",
            # Ack from CameraService.enter_xform_view; spatial-sound +
            # 360°-video overlays gate their mount on this so the
            # overlay never paints before the WebRTC frame at the new
            # pose lands.
            "xformViewCameraReady",
            "physicsControlResponse",
            "movementSpeedChangeResponse",
            "cameraHeightChangeResponse",
            "changeResolutionConfirmation",
            # AI agent (avatar chat -> external API)
            "ai.agent.response",
            "ai.agent.typing",
            "ai.agent.done",
            "ai.agent.error",
            # NavMesh route status
            "navmeshRouteStatus",
            # NavMesh route measure (distance / estimated time for web UI)
            "navmeshRouteMeasure",
            # Turn-by-turn navigation guide (derived from route polyline; seat/exit/POI routes)
            "navmeshRouteGuide",
            # NavMesh route arrival (player walked to destination without auto-move)
            "navmeshRouteArrival",
            # Routes from player to generic POIs (restrooms, etc.)
            "navmeshRoutesToPoisResult",
            # NavMesh mode change status (wheelchair / walking rebake progress)
            "navmeshModeStatus",
            # Auto-move status (arrival / cancellation notifications for web UI)
            "autoMoveStatus",
            # Camera data visualization
            "cameraDataVisualizationStatus",
            "cameraDataVisualizationStats",
            "cameraDataVisualizationHeatmapStatus",
            "cameraDataVisualizationHeatmapTimeline",
            "cameraDataVisualizationDensityCloudStatus",
            "cameraDataVisualizationTrackerStatus",
            "cameraDataVisualizationMapOverlay",
            "cameraDataVisualizationMapEstimate",
            # Camera data calc (navmesh integration)
            "cameraDataCalcStatus",
            # Crowd toggle status (drives traffic + seated crowd visibility)
            "peopleToggleStatus",
            # Seated crowd density variant (none / sparse / medium / dense / full)
            "seatedCrowdLayoutChanged",
            # Light culling toggle
            "lightCullingToggleStatus",
            # Cesium Ion satellite tiles (dev streaming)
            "cesiumIonToggleStatus",
            # Unified interaction points
            "interactionPointsSync",
            "interactionPointTriggered",
            # Incident creator (add incident -> rebake NavMesh)
            "incidentAdded",
            "incidentRemoved",
            # Maintenance bots
            "maintenanceBotStatus",
            "maintenanceBotIncidentUpdate",
            # People agents (dev spawn-near-player)
            "peopleAgentsStatus",
            "peopleAgentsChat",
            "peopleAgentsBubbles",
            # Sound areas
            "soundLocationsSync",
            "soundDataCalcStatus",
            # Camera depth capture
            "cameraDepthStatus",
            # Video playback
            "videoOpen",
            # Viewport capture
            "viewportCaptureResult",
            # Stadium LOD
            "stadiumLodResponse",
            # World state sync (full snapshot on connect + incremental on change)
            "worldStateSync",
            # CMS environmental LOS beds (catalog + audibility).
            "environmentalSoundsStatus",
            "environmentalSoundAudibility",
            # Player pose for CU bookmarks / venue map (position, basis, view angles, ~20 Hz).
            "playerPose",
            # Kit sim FPS HUD (dev overlay; ~1 Hz).
            "kitFpsSync",
            # Walking vs wheelchair NavMesh diff visibility ack (dev Scene menu)
            "accessibilityDiffStatus",
            # Full active NavMesh debug overlay ack (dev Scene menu)
            "navmeshDebugStatus",
            "navmeshEdgeGuardianStatus",
            # Dev Tools: PhysX collider overlay ack
            "colliderDebugStatus",
            # Dev Tools: arena ring spheres
            "arenaRingsOverlayStatus",
            # Dev Tools: free-fly / noclip
            "playerFlyModeStatus",
            # Seat directions (bird-eye seat navigation flow)
            "seatDirectionsResolved",
            # Seat teleport preflight from bird-eye (validate before fade)
            "seatTeleportFromBirdEyeCheckResult",
            # GeoCoordinateService RPC (WGS84 ↔ USD, prim spawn lookup, ground snap).
            # Not used by CU bookmarks — those store OV worldPos + view angles only.
            "usdToLatlonResult",
            "latlonToUsdResult",
            "primWorldPositionResult",
            "poiSpawnPositionResult",
            "sceneGroundSnapResult",
            "crsToUsdResult",
            # Live GTFS-RT transit overlay (dev kit)
            "transitLiveOverlayStatus",
            # Gate AI external wayfinding debug (dev kit)
            "externalWayfindResult",
            # CU static venue map (xform-resolved POI pins)
            "venueMapMarkersResult",
            # Pick probe responses (nav tour center raycast, dev tools)
            "younite.pick.response",
            # Nav tour look step — Kit detected Saga in center ray
            "navTourLookAdvance",
        ]
        try:
            register_outbound_events(outbound_events)
            print("[messaging_core] outbound events registered")
        except Exception as e:
            print(f"[messaging_core] outbound registration failed: {e}")

        # Start wrapper-event -> semantic event bridge
        try:
            self._incoming_bridge = IncomingMessageBridge()
            self._incoming_bridge.start()
            print("[messaging_core] incoming message bridge started")
        except Exception as e:
            self._incoming_bridge = None
            print(f"[messaging_core] incoming bridge start failed: {e}")

    def on_shutdown(self):
        try:
            if getattr(self, "_incoming_bridge", None):
                self._incoming_bridge.stop()
        except Exception:
            pass
        self._incoming_bridge = None

