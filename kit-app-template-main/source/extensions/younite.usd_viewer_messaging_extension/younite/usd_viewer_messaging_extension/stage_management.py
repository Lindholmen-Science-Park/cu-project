# SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: LicenseRef-NvidiaProprietary
#
# NVIDIA CORPORATION, its affiliates and licensors retain all intellectual
# property and proprietary rights in and to this material, related
# documentation and any modifications thereto. Any use, reproduction,
# disclosure or distribution of this material and related documentation
# without an express license agreement from NVIDIA CORPORATION or
# its affiliates is strictly prohibited.

from pxr import UsdGeom, Usd

import carb
import carb.dictionary
import carb.events
import carb.eventdispatcher
import carb.settings
import carb.tokens
import omni.client.utils
import omni.ext
import omni.usd
import omni.kit.app
# Modern WebRTC messaging - no longer using deprecated messaging extension
from omni.kit.viewport.utility import get_active_viewport_camera_string, get_active_viewport

class StageManager:
    """This class manages the stage and its related events using Events 2.0 and PhysX character controller."""
    def __init__(self):
        # Internal messaging state
        self._is_external_update: bool = False
        self._camera_attrs = {}
        self._subscriptions = []
        self._webrtc_connected: bool = False  # Track WebRTC connection state
        
        # Movement is now handled by the modern movement controller in extension.py
        # No need for old movement handler initialization
        
        # Physics controller extension removed; keep placeholders
        self._physics_api = None
        self._physics_controller = None
        
        # Camera mode state
        self._current_camera_mode = "firstPerson"  # "firstPerson" or "birdEye"
        self._character_controller_enabled = True  # Character controller is enabled by default

        # -- register outgoing events/messages
        outgoing = [
            # notify when user selects something in the viewport.
            "stageSelectionChanged",
            # response to request for children of a prim
            "getChildrenResponse",
            # response to request for primitive being pickable.
            "makePrimsPickableResponse",
            # response to the request to reset camera attributes
            "resetStageResponse",
            # response to camera view switch request
            "cameraViewSwitchResponse",
            # player interaction events
            "playerInteractionEvent",
            # physics control response
            "physicsControlResponse",
        ]

        # Modern WebRTC messaging - no need to register with deprecated messaging extension
        carb.log_info("Using modern WebRTC messaging - events will be sent via data channel")
            

        # Incoming app-level message subscriptions moved to MessagingRouter

        # -- subscribe to stage events using Events 2.0
        ed = carb.eventdispatcher.get_eventdispatcher()
        stage_observer = ed.observe_event(
            observer_name="younite.usd_viewer_messaging_extension/stage_management/stage_events",
            event_name="omni.usd@stage_event",
            on_event=self._on_stage_event,
            order=0,
        )
        self._subscriptions.append(stage_observer)
        
        # -- subscribe to WebRTC connection events
        self._setup_webrtc_connection_tracking()
        
        # Physics extension decoupled; no connection
    
    def _setup_webrtc_connection_tracking(self):
        """Setup WebRTC connection state tracking for safe messaging"""
        # Listen for WebRTC connection events
        ed = carb.eventdispatcher.get_eventdispatcher()
        
        # Subscribe to multiple possible WebRTC connection event names
        connection_events = [
            "omni.kit.livestream@connected",
            "omni.kit.livestream@disconnected",
            "omni.services.streamclient.webrtc@connected",
            "omni.services.streamclient.webrtc@disconnected",
            "webrtc_stream_client@connected",
            "webrtc_stream_client@disconnected",
        ]
        
        for name in connection_events:
            try:
                observer = ed.observe_event(
                    observer_name=f"younite.usd_viewer_messaging_extension/webrtc_state/{name}",
                    event_name=name,
                    on_event=lambda e, n=name: print(f"🔌 {n} :: {e}"),
                    order=0,
                )
                self._subscriptions.append(observer)
                # print(f"✅ Subscribed to connection event: {name}")
            except Exception as e:
                print(f"❌ Failed to subscribe to {name}: {e}")
        
        # Keep the original handlers for backward compatibility
        try:
            observer_connected = ed.observe_event(
                observer_name="younite.usd_viewer_messaging_extension/stage_management/webrtc_connected",
                event_name="omni.kit.livestream@connected",
                on_event=self._on_webrtc_connected,
                order=0,
            )
            self._subscriptions.append(observer_connected)
        except Exception as e:
            print(f"❌ Failed to subscribe to original connected event: {e}")
        
        try:
            observer_disconnected = ed.observe_event(
                observer_name="younite.usd_viewer_messaging_extension/stage_management/webrtc_disconnected",
                event_name="omni.kit.livestream@disconnected",
                on_event=self._on_webrtc_disconnected,
                order=0,
            )
            self._subscriptions.append(observer_disconnected)
        except Exception as e:
            print(f"❌ Failed to subscribe to original disconnected event: {e}")
    
    def _setup_webrtc_message_handling(self):
        # Moved to MessagingRouter
        pass
    
    def _connect_to_physics_api(self):
        # No-op: physics extension decoupled; CCT and movement handled elsewhere
        self._physics_api = None
        self._physics_controller = None
    
    def _on_webrtc_connected(self, event):
        """Handle WebRTC connection established"""
        self._webrtc_connected = True
        carb.log_info("WebRTC connection established - messaging enabled")
    
    def _on_webrtc_disconnected(self, event):
        """Handle WebRTC connection lost"""
        self._webrtc_connected = False
        carb.log_info("WebRTC connection lost - messaging disabled")
    
    def _safe_dispatch_event(self, event_name, payload):
        """Safely dispatch events using Events 2.0 implementation"""
        try:
            # Use Events 2.0 dispatcher for local events
            ed = carb.eventdispatcher.get_eventdispatcher()
            ed.dispatch_event(event_name, payload)
            carb.log_info(f"Sent local event: {event_name}")
        except Exception as e:
            carb.log_error(f"Error dispatching event {event_name}: {e}")

    def get_children(self, prim_path, filters=None):
        """
        Collect any children of the given `prim_path`, potentially filtered by `filters`
        """
        stage = omni.usd.get_context().get_stage()
        if not stage:
            return []
        prim = stage.GetPrimAtPath(prim_path)
        if not prim:
            return []

        filter_types = {
            "USDGeom": UsdGeom.Mesh,
            "mesh": UsdGeom.Mesh,
            "xform": UsdGeom.Xform,
            "scope": UsdGeom.Scope,
        }

        children = []
        for child in prim.GetChildren():
            # If a child doesn't pass any filter, we skip it.
            if filters is not None:
                if not any(child.IsA(filter_types[filt]) for filt in filters if filt in filter_types):
                    continue

            child_name = child.GetName()
            child_path = str(prim.GetPath())
            # Skipping over cameras
            if child_name.startswith('OmniverseKit_'):
                continue
            # Also skipping rendering primitives.
            if prim_path == '/' and child_name == 'Render':
                continue
            child_path = child_path if child_path != '/' else ''
            carb.log_info(f'child_path: {child_path}')
            info = {"name": child_name, "path": f'{child_path}/{child_name}'}

            # We return an empty list here to indicate that children are
            # available, but the current app does not support pagination,
            # so we use this to lazy load the stage tree.
            if child.GetChildren():
                info["children"] = []

            children.append(info)

        return children

    # getChildrenRequest is handled by MessagingRouter

    def _on_select_prims(self, event: carb.events.IEvent) -> None:
        """
        Handler for `selectPrimsRequest` event.
        Disabled to prevent object highlighting.
        """
        pass

    def _on_stage_event(self, event):
        """
        Handles all stage related events.

        `omni.usd.StageEventType.SELECTION_CHANGED`:
            Informs the StreamerApp that the selection has changed.
        `omni.usd.StageEventType.ASSETS_LOADED`:
            Informs the StreamerApp that a stage has finished loading
            its assets.
        `omni.usd.StageEventType.OPENED`:
            On stage opened, we collect some of the camera properties
            to allow for them to be reset.
        """
        # Selection changed events disabled to prevent highlighting
        if event.type == int(omni.usd.StageEventType.OPENED):
            stage = omni.usd.get_context().get_stage()
            if not stage:
                return
            stage_url = stage.GetRootLayer().identifier

            if stage_url:
                # Set the entire stage to not be pickable.
                ctx = omni.usd.get_context()
                ctx.set_pickable("/", False)
                # Clear before using, so that we're sure the data is only
                # from the new stage.
                self._camera_attrs.clear()
                # Capture the active camera's camera data, used to reset
                # the scene to a known good state.
                camera_prim = stage.GetPrimAtPath(get_active_viewport_camera_string())
                if camera_prim:
                    for attr in camera_prim.GetAttributes():
                        self._camera_attrs[attr.GetName()] = attr.Get()
                
                # Camera selection handled by messaging extension's CCT setup; no changes here
                
                # Movement is now handled by modern movement controller
                print("Movement handler initialization skipped - using modern controller")
                
                # Physics controller init removed

    # resetStage is handled by CameraService via MessagingRouter

    # makePrimsPickable is intentionally disabled; no handler here

    # cameraViewSwitchRequest is handled by CameraService via MessagingRouter

    # _switch_camera_view moved to CameraService

    # Response sending handled by CameraService

    # physicsControlRequest handled by MessagingRouter

    # Physics response handled by MessagingRouter

    # movement handled by MessagingRouter (log-only)

    # mouseLook handled by MessagingRouter (log-only)

    # teleportConfirmation handled by MessagingRouter (log-only)

    # test_button_clicked not used

    # ui_interaction handled by MessagingRouter (log-only)

    # movementSpeedChange handled by MessagingRouter (log-only)

    # fogControlRequest handled by FogService via MessagingRouter

    def on_shutdown(self):
        """This is called every time the extension is deactivated. It is used
        to clean up the extension state."""
        # Reseting the state.
        self._subscriptions.clear()
        self._is_external_update = False
        self._camera_attrs.clear()
