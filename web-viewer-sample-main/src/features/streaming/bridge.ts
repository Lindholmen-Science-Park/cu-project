/*
 * Simple HTTP + SSE bridge client for local messaging to Kit backend.
 * - connectBridge(baseUrl): subscribes to SSE at `${baseUrl}/bridge/events` and dispatches window 'playerInteraction'
 * - emitEvent(eventType, payload, baseUrl): POST `${baseUrl}/bridge/emit`
 */

import { Http } from '../../services/http';

export type BridgeEvent = {
  event_type: string;
  payload: any;
};

let currentEventSource: EventSource | null = null;

export function connectBridge(baseUrl: string): void {
  try {
    if (currentEventSource) {
      try { currentEventSource.close(); } catch {}
      currentEventSource = null;
    }
    const url = `${baseUrl.replace(/\/+$/, '')}/bridge/events`;
    const es = new EventSource(url, { withCredentials: false });
    es.onmessage = (evt) => {
      try {
        const data: BridgeEvent = JSON.parse(evt.data);
        const customEvent = new CustomEvent('playerInteraction', { detail: data });
        window.dispatchEvent(customEvent);
      } catch (e) {
        console.warn('bridge.onmessage parse failed', e);
      }
    };
    es.onerror = () => {
      // Auto-reconnect by letting EventSource retry; do nothing here
    };
    currentEventSource = es;
  } catch (e) {
    console.error('Failed to connect bridge SSE', e);
  }
}

export async function emitEvent(eventType: string, payload: any, baseUrl: string): Promise<void> {
  const url = `${baseUrl.replace(/\/+$/, '')}/bridge/emit`;
  try {
    await Http.post(url, { event_type: eventType, payload });
  } catch (e) {
    console.warn('emitEvent failed', e);
  }
}



