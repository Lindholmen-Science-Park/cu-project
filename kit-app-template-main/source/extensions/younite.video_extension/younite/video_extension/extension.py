"""
Video playback extension — Kit-side lifecycle for the CU video overlay.

Videos play client-side (`VideoPlayerOverlay`); the stream stays running.
Videobook / 360° / spatial media go through interactions iconConfig + CMS, not this catalog.
"""

import omni.ext


class VideoExtension(omni.ext.IExt):
    """
    Observes playback lifecycle from the web overlay.

    Inbound events (web -> Kit):
      - videoPlaybackEvent — frontend notifies Kit about playback state
                             (opened, ended, closed) for analytics / future actions

    Outbound events (Kit -> web):
      - videoOpen — tells the frontend to open a specific video
                    (trigger boxes / interactions)
    """

    OUTBOUND_EVENTS = [
        "videoOpen",
    ]

    def on_startup(self, ext_id: str):
        self._ext_id = ext_id
        self._subs = []

        try:
            import carb
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            from younite.messaging_core_extension.message_utils import (
                normalize_event_payload,
                register_outbound_events,
            )

            register_outbound_events(self.OUTBOUND_EVENTS)

            ed = carb.eventdispatcher.get_eventdispatcher()

            try:
                kit_app.register_event_alias(
                    carb.events.type_from_string("videoPlaybackEvent"), "videoPlaybackEvent",
                )
            except Exception:
                pass

            def _on_playback_event(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                video_id = payload.get("videoId", "")
                action = payload.get("action", "")
                print(f"[video] playback event: id={video_id} action={action}")

            self._subs.append(
                ed.observe_event(
                    observer_name="younite.video_extension/videoPlaybackEvent",
                    event_name="videoPlaybackEvent",
                    on_event=_on_playback_event,
                    order=0,
                )
            )

            print("[video] extension started")
        except Exception as e:
            print(f"[video] startup failed: {e}")

    def on_shutdown(self):
        if getattr(self, "_subs", None) is not None:
            self._subs.clear()
