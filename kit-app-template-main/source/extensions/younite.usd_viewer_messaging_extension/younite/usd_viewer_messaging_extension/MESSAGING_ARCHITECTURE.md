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
- **Internal event dispatching**: `ed.dispatch_event(event_type, payload)`
- **Event observation**: `ed.observe_event(event_name, on_event=handler)`
- **MessagingRouter**: Observes semantic event names directly ("ui.ready", "switchScene", etc.)
- **Outbound forwarding**: Events 2.0 events are forwarded to web client after registration

### ⚠️ Required Bridge (due to omni.kit.livestream.messaging design):
- **Incoming message unwrapping**: `omni.kit.livestream.messaging` wraps all messages into `omni.kit.livestream.receive_message` events. We extract `event_type` and re-dispatch as native Events 2.0.

## The "Normal Way" (Ideal)

In an ideal world, `omni.kit.livestream.messaging` would:
1. Receive message from web client: `{event_type: "ui.ready", payload: {...}}`
2. Emit Events 2.0 event directly: `"ui.ready"` with payload
3. No bridge needed - MessagingRouter observes "ui.ready" directly

However, the extension wraps messages for transport, so we need the extraction step.

## Current Implementation

The bridge is minimal and clean:
- **Single extraction point**: `_setup_incoming_message_handlers()` 
- **No payload manipulation**: Just extract and re-dispatch
- **Native downstream**: All handlers observe Events 2.0 events by semantic name
- **No fallback code**: Clean, single-path implementation

## Future Migration

If `omni.kit.livestream.messaging` adds support for direct event emission (emitting the actual `event_type` instead of wrapping), we can:
1. Remove `_setup_incoming_message_handlers()`
2. Have MessagingRouter observe event types directly
3. Eliminate the bridge entirely

Until then, this is the cleanest approach that maintains native Events 2.0 semantics throughout the rest of the codebase.
