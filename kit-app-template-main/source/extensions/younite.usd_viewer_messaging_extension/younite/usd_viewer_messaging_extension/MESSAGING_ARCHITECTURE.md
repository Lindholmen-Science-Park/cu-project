# Messaging Architecture - Events 2.0 Native Implementation

## Overview

This extension uses **Events 2.0** natively for all internal communication. The only bridge/conversion layer is required due to how `omni.kit.livestream.messaging` wraps incoming web client messages.

## Message Flow

### Incoming Messages (Web Client → Kit)

```
Web Client
  ↓ AppStreamer.sendMessage({event_type: "ui.ready", payload: {...}})
omni.kit.livestream.messaging (transport layer)
  ↓ Emits Events 2.0: "omni.kit.livestream.receive_message" with payload {event_type, payload}
Extension._setup_incoming_message_handlers()
  ↓ Extracts event_type and dispatches natively
Events 2.0: "ui.ready" with clean payload
  ↓
MessagingRouter._on_ui_ready() (observes "ui.ready" directly)
```

**Why the bridge?** `omni.kit.livestream.messaging` wraps all incoming messages into a single event type (`omni.kit.livestream.receive_message`) for transport. We extract the semantic `event_type` and re-dispatch it as a native Events 2.0 event so handlers can observe by semantic name.

### Outgoing Messages (Kit → Web Client)

```
Service/Extension
  ↓ ed.dispatch_event("scene.loaded", payload)
Events 2.0: "scene.loaded"
  ↓ (registered with omni.kit.livestream.messaging)
omni.kit.livestream.messaging
  ↓ Forwards to web client via WebRTC
Web Client (onCustomEvent)
```

**This is fully native Events 2.0** - we just register which events to forward.

## What's Native vs Bridge

### ✅ Fully Native Events 2.0:
- **Internal event dispatching**: `ed.dispatch_event(event_type, payload)` - pure Events 2.0
- **Event observation**: `ed.observe_event(event_name, on_event=handler)` - pure Events 2.0
- **MessagingRouter**: Observes semantic event names directly ("ui.ready", "switchScene", etc.) - pure Events 2.0
- **Outbound forwarding**: Uses `LivestreamMessaging.instance.register_event_type_to_send()` - proper API usage
- **Event registration**: All events use `carb.events.type_from_string()` and `kit_app.register_event_alias()` - Events 2.0 standard

### ⚠️ Required Bridge (due to omni.kit.livestream.messaging design):
- **Incoming message unwrapping**: `omni.kit.livestream.messaging` wraps all incoming client messages into a single Events 2.0 event type (`omni.kit.livestream.receive_message`) with payload `{event_type, payload}`. We observe this wrapper event (Events 2.0) and extract the semantic `event_type` to re-dispatch as native Events 2.0 events. This is necessary because the extension doesn't emit events directly by their semantic names.

## The "Normal Way" (Ideal)

In an ideal world, `omni.kit.livestream.messaging` would:
1. Receive message from web client: `{event_type: "ui.ready", payload: {...}}`
2. Emit Events 2.0 event directly: `"ui.ready"` with payload
3. No bridge needed - MessagingRouter observes "ui.ready" directly

However, per the [official documentation](https://docs.omniverse.nvidia.com/kit/docs/omni.kit.livestream.messaging/latest/omni.kit.livestream.messaging/omni.kit.livestream.messaging.LivestreamMessaging.html), the extension wraps all incoming messages into `omni.kit.livestream.receive_message` Events 2.0 events for transport, so we need the extraction step. This is the intended design of the extension.

## Current Implementation

The implementation uses Events 2.0 throughout:
- **Outbound**: Uses `LivestreamMessaging.instance.register_event_type_to_send()` - proper singleton API
- **Inbound bridge**: Single extraction point in `_setup_incoming_message_handlers()` that observes the wrapper Events 2.0 event and re-dispatches semantic events
- **All internal routing**: Pure Events 2.0 via `ed.observe_event()` and `ed.dispatch_event()`
- **No fallback code**: Clean, single-path implementation using Events 2.0 APIs exclusively

## Future Migration

If `omni.kit.livestream.messaging` adds support for direct event emission (emitting the actual `event_type` instead of wrapping), we can:
1. Remove `_setup_incoming_message_handlers()`
2. Have MessagingRouter observe event types directly
3. Eliminate the bridge entirely

Until then, this is the cleanest approach that maintains native Events 2.0 semantics throughout the rest of the codebase.
