"""
TimelineManager

Encapsulates timeline configuration, PhysX step subscriptions, and per-frame update
loop for streaming/headless environments. Preserves the controller's existing behavior
and logs while moving timeline-related responsibilities out of the controller.
"""

import omni.timeline
import omni.kit.app
import omni.physx


class TimelineManager:
    def __init__(self, controller):
        self._controller = controller
        self.timeline = None
        self._timeline_events = None
        self.physx_interface = None
        self._sub_timeline = None
        self._sub_physx = None
        self._sub_update = None
        self._physx_step_count = 0
        self._update_count = 0

    # --- binding ---
    def bind_interfaces(self, timeline, timeline_events, physx_interface):
        self.timeline = timeline
        self._timeline_events = timeline_events
        self.physx_interface = physx_interface

    # --- setup & control ---
    def setup_bridge(self):
        try:
            print("🔧 Setting up timeline-PhysX bridge...")

            if self._timeline_events and self.timeline:
                try:
                    self._sub_timeline = self._timeline_events.create_subscription_to_pop(
                        self._on_timeline_event, 0, "physics_controller_timeline"
                    )
                    print("✅ Timeline events subscribed (with order/name)")
                except TypeError:
                    self._sub_timeline = self._timeline_events.create_subscription_to_pop(
                        self._on_timeline_event
                    )
                    print("✅ Timeline events subscribed (fn only)")

            if self.physx_interface and hasattr(self.physx_interface, "subscribe_physics_step_events"):
                self._sub_physx = self.physx_interface.subscribe_physics_step_events(self._on_physx_step)
                print("✅ PhysX step events subscribed")

            try:
                app = omni.kit.app.get_app()
                self._sub_update = app.get_update_event_stream().create_subscription_to_pop(
                    self._on_update, name="physics_timeline_driver", order=0
                )
                print("✅ App update events subscribed for timeline driving")
            except Exception as e:
                print(f"⚠️ Could not subscribe to app update events: {e}")
                self._sub_update = None

            print("✅ Timeline-PhysX bridge setup complete")
            return True
        except Exception as e:
            print(f"❌ Error setting up timeline-PhysX bridge: {e}")
            return False

    def configure_and_play(self, stage):
        try:
            print("🔧 Starting timeline...")
            print(
                f"🔧 Timeline before play: is_playing={self.timeline.is_playing()}, current_time={self.timeline.get_current_time()}"
            )

            try:
                if stage:
                    stage.SetTimeCodesPerSecond(60.0)
                    stage.SetStartTimeCode(0.0)
                    stage.SetEndTimeCode(600.0)
                    print("🔧 USD stage time range set to 0-600 at 60fps")

                if hasattr(self.timeline, "set_auto_update"):
                    self.timeline.set_auto_update(True)
                    print("🔧 Set auto update to True")
                if hasattr(self.timeline, "set_play_every_frame"):
                    self.timeline.set_play_every_frame(False)
                    print("🔧 Set play every frame to False")
                if hasattr(self.timeline, "set_target_framerate"):
                    self.timeline.set_target_framerate(60.0)
                    print("🔧 Set target framerate to 60")

                if hasattr(self.timeline, "set_start_time"):
                    self.timeline.set_start_time(0.0)
                    print("🔧 Set start time to 0")
                if hasattr(self.timeline, "set_end_time"):
                    self.timeline.set_end_time(600.0)
                    print("🔧 Set end time to 600")
                if hasattr(self.timeline, "set_current_time"):
                    self.timeline.set_current_time(0.0)
                    print("🔧 Set current time to 0")
                if hasattr(self.timeline, "set_time_codes_per_second"):
                    self.timeline.set_time_codes_per_second(60.0)
                    print("🔧 Set time codes per second to 60")
                if hasattr(self.timeline, "set_ticks_per_second"):
                    self.timeline.set_ticks_per_second(60.0)
                    print("🔧 Set ticks per second to 60")
            except Exception as e:
                print(f"⚠️ Could not configure timeline: {e}")

            print("🔧 Starting timeline...")
            self.timeline.play()
            print(f"🔧 Timeline started: is_playing={self.timeline.is_playing()}")
            print(f"🔧 Timeline current time: {self.timeline.get_current_time()}")
            print(f"🔧 Timeline start time: {self.timeline.get_start_time()}")
            print(f"🔧 Timeline end time: {self.timeline.get_end_time()}")

            if stage:
                stage.SetTimeCodesPerSecond(60.0)
                stage.SetStartTimeCode(0.0)
                stage.SetEndTimeCode(600.0)
                print("🔧 USD stage time range forced again to 0-600 at 60fps")

                self.timeline.set_time_codes_per_second(60.0)
                self.timeline.set_start_time(0.0)
                self.timeline.set_end_time(600.0)
                print("🔧 Timeline range forced to match USD stage")

                print(f"🔧 Timeline end time after fix: {self.timeline.get_end_time()}")
                print(f"🔧 USD stage end time: {stage.GetEndTimeCode()}")

            print("✅ Physics simulation setup complete - timeline events will start PhysX")
            return True
        except Exception as e:
            print(f"❌ Error starting physics simulation: {e}")
            import traceback
            traceback.print_exc()
            return False

    def stop_all(self):
        try:
            if self.timeline:
                self.timeline.stop()
                print("🔧 Timeline stopped")

            if self._sub_timeline:
                self._sub_timeline = None
                print("🔧 Unsubscribed from timeline events")

            if self._sub_physx:
                self._sub_physx = None
                print("🔧 Unsubscribed from PhysX events")

            if self._sub_update:
                self._sub_update = None
                print("🔧 Unsubscribed from app update events")
        except Exception as e:
            print(f"⚠️ Error while stopping timeline manager: {e}")

    # --- event helpers ---
    def _is(self, event, name: str) -> bool:
        import omni.timeline as tl
        et = getattr(tl.TimelineEventType, name, None)
        if et is None:
            return False
        val = getattr(et, "value", et)
        return event.type == val

    def _dt_from(self, event) -> float:
        try:
            payload = getattr(event, "payload", None) or {}
            return float(payload.get("dt", 0.0))
        except Exception:
            try:
                return float(getattr(event, "data", 0.0))
            except Exception:
                return 0.0

    # --- handlers ---
    def _on_timeline_event(self, event):
        try:
            if event.type in [8, 5, 4]:
                if self.physx_interface and not self.physx_interface.is_running():
                    self.timeline.set_play_every_frame(True)
                    self.physx_interface.start_simulation()
                    self._controller.physics_enabled = True
                    print(f"✅ PhysX started via timeline event {event.type}")
                    self._controller._collision_manager.verify_physics_scene()

            elif self._is(event, "PLAY"):
                if self.physx_interface and not self.physx_interface.is_running():
                    self.timeline.set_play_every_frame(True)
                    self.physx_interface.start_simulation()
                    self._controller.physics_enabled = True
                    print("✅ PhysX started via timeline PLAY event")

            elif self._is(event, "STOP"):
                if self.physx_interface and self.physx_interface.is_running():
                    self.physx_interface.stop_simulation()
                    self._controller.physics_enabled = False
                    print("✅ PhysX stopped via timeline STOP event")

            elif self._is(event, "CURRENT_TIME_TICKED"):
                _ = self._dt_from(event)
                pass
        except Exception as e:
            print(f"❌ Error in timeline event handler: {e}")
            import traceback
            traceback.print_exc()

    def _on_physx_step(self, dt):
        try:
            if self._physx_step_count == 0:
                print("🔧 PhysX step events started - simulation is running!")
            self._physx_step_count += 1
            if self._physx_step_count % 300 == 0:
                print(
                    f"🔧 PhysX step {self._physx_step_count}: dt={dt:.4f}, physics_enabled={self._controller.physics_enabled}"
                )
            if self._controller.physics_enabled and self.physx_interface and self.physx_interface.is_running():
                pass
        except Exception as e:
            print(f"❌ Error in PhysX step handler: {e}")

    def _on_update(self, event):
        try:
            if self.timeline and self.physx_interface and self.physx_interface.is_running():
                if self._update_count == 0:
                    print("🔧 App update loop started - driving timeline progression")
                self._update_count += 1
                if self._update_count % 60 == 0:
                    current_time = self.timeline.get_current_time()
                    print(
                        f"🔧 Timeline progression: update {self._update_count}, current_time={current_time:.3f}"
                    )
                self.timeline.forward_one_frame()
                if not self.timeline.is_playing():
                    self.timeline.play()
                if self._update_count > 60:
                    current_time = self.timeline.get_current_time()
                    if current_time < 0.1:
                        print("🔧 Timeline stuck - trying direct PhysX stepping")
                        try:
                            if hasattr(self.physx_interface, "step"):
                                self.physx_interface.step(0.016)
                            elif hasattr(self.physx_interface, "simulate"):
                                self.physx_interface.simulate(0.016)
                            elif hasattr(self.physx_interface, "update_simulation_scene"):
                                self.physx_interface.update_simulation_scene()
                        except Exception as e:
                            print(f"⚠️ Direct PhysX stepping failed: {e}")
                if self._update_count > 0:
                    try:
                        if hasattr(self.physx_interface, "update_simulation_scene"):
                            scene_path = 0
                            try:
                                if hasattr(self.physx_interface, "get_physics_scene_path"):
                                    scene_path = self.physx_interface.get_physics_scene_path()
                                elif hasattr(self.physx_interface, "get_scene_path"):
                                    scene_path = self.physx_interface.get_scene_path()
                            except Exception:
                                scene_path = 0
                            elapsed_step = 0.016
                            current_time = self.timeline.get_current_time()
                            self.physx_interface.update_simulation_scene(
                                scene_path, elapsed_step, current_time
                            )
                        if hasattr(self.physx_interface, "fetch_results"):
                            self.physx_interface.fetch_results()
                        if hasattr(self.physx_interface, "update_transformations"):
                            self.physx_interface.update_transformations(True, True, False, False)
                        if self._update_count % 60 == 0:
                            print(f"🔧 Forcing PhysX simulation step {self._update_count}")
                    except Exception as e:
                        if self._update_count % 60 == 0:
                            print(f"⚠️ PhysX force stepping failed: {e}")
        except Exception as e:
            print(f"❌ Error in app update handler: {e}")


