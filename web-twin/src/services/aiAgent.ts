import { aiLanguageFor } from './aiLanguage';

export const GUIDE_AVATAR_ID = 'saga';
export const MAX_PROMPT_CHARS = 2000;

const USER_ERRORS: Record<string, string> = {
  offline: "I'm currently offline. Please try again later.",
  http_error: 'Something went wrong on my end. Please try again later.',
  connection_error: "I'm having trouble connecting right now. Please try again in a moment.",
  timeout: 'The response is taking too long. Please try again.',
  parse_error: 'I received an unexpected response. Please try again.',
};

export type AiAgentReply = {
  text: string;
  sessionId: string;
  language: string;
  proposedAction?: string;
  actionPayload?: Record<string, unknown>;
  errorType?: string;
  isError: boolean;
};

export type PostAiChatArgs = {
  url: string;
  prompt: string;
  sessionId: string;
  appLanguage: string;
  latitude?: number;
  longitude?: number;
  signal?: AbortSignal;
};

function asRecord(value: unknown): Record<string, unknown> | null {
  return value && typeof value === 'object' && !Array.isArray(value) ? (value as Record<string, unknown>) : null;
}

function parseSseAgentPayload(raw: string): Record<string, unknown> | null {
  let finalPayload: Record<string, unknown> | null = null;
  const textParts: string[] = [];
  for (const line of raw.split(/\r?\n/)) {
    const trimmed = line.trim();
    if (!trimmed.startsWith('data:')) continue;
    const payloadStr = trimmed.slice(5).trim();
    if (!payloadStr || payloadStr === '[DONE]') continue;
    let event: unknown;
    try {
      event = JSON.parse(payloadStr);
    } catch {
      continue;
    }
    const record = asRecord(event);
    if (!record) continue;
    const eventType = record.type;
    if (eventType === 'data-meta') {
      const meta = asRecord(record.data);
      if (meta?.type === 'final_payload') {
        const payload = asRecord(meta.payload);
        if (payload) finalPayload = payload;
      }
    } else if (eventType === 'text-delta' && typeof record.delta === 'string') {
      textParts.push(record.delta);
    }
  }
  if (finalPayload) return finalPayload;
  if (textParts.length > 0) return { response_text: textParts.join('') };
  return null;
}

export function parseAgentPayload(raw: string): Record<string, unknown> {
  const stripped = String(raw || '').trim();
  if (!stripped) throw new Error('empty response body');
  if (stripped.startsWith('{')) {
    const data = JSON.parse(stripped) as unknown;
    const record = asRecord(data);
    if (!record) throw new Error('response JSON is not an object');
    return record;
  }
  const sse = parseSseAgentPayload(stripped);
  if (!sse) throw new Error('no parseable payload in SSE stream');
  return sse;
}

function roundCoord(value: number | undefined): number | undefined {
  if (value === undefined || !Number.isFinite(value)) return undefined;
  return Math.round(value * 1e6) / 1e6;
}

function replyFromPayload(
  data: Record<string, unknown>,
  fallbackSession: string,
  fallbackLang: string,
): AiAgentReply {
  const errorType = typeof data.errorType === 'string' && data.errorType ? data.errorType : undefined;
  const text = String(data.text ?? data.response_text ?? '').trim();
  const sessionId = String(data.sessionId ?? data.session_id ?? fallbackSession);
  const language = String(data.language ?? data.response_language ?? fallbackLang) || fallbackLang;
  const proposedRaw = data.proposedAction ?? data.proposed_action;
  const proposedTrimmed = typeof proposedRaw === 'string' ? proposedRaw.trim() : '';
  const proposedAction =
    proposedTrimmed && proposedTrimmed.toLowerCase() !== 'none' ? proposedTrimmed : undefined;
  const actionRaw = data.actionPayload ?? data.action_payload;
  const actionPayload = asRecord(actionRaw) ?? undefined;
  const isError = Boolean(errorType) || !text;
  return {
    text: text || USER_ERRORS[errorType ?? 'parse_error'] || USER_ERRORS.parse_error,
    sessionId,
    language,
    proposedAction,
    actionPayload,
    errorType: errorType ?? (isError ? 'parse_error' : undefined),
    isError,
  };
}

export async function postAiChat(args: PostAiChatArgs): Promise<AiAgentReply> {
  const language = aiLanguageFor(args.appLanguage);
  const prompt = args.prompt.trim();
  if (!args.url) {
    return {
      text: USER_ERRORS.offline,
      sessionId: args.sessionId,
      language,
      errorType: 'offline',
      isError: true,
    };
  }
  if (!prompt) {
    throw new Error('prompt is required');
  }
  const truncated = prompt.length > MAX_PROMPT_CHARS ? prompt.slice(0, MAX_PROMPT_CHARS) : prompt;
  const payload: Record<string, unknown> = {
    prompt: truncated,
    session_id: args.sessionId,
    app_language: language,
  };
  const latitude = roundCoord(args.latitude);
  const longitude = roundCoord(args.longitude);
  if (latitude !== undefined && longitude !== undefined) {
    payload.latitude = latitude;
    payload.longitude = longitude;
  }

  let response: Response;
  try {
    response = await fetch(args.url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
      signal: args.signal,
    });
  } catch (error) {
    if (args.signal?.aborted) throw error;
    return {
      text: USER_ERRORS.connection_error,
      sessionId: args.sessionId,
      language,
      errorType: 'connection_error',
      isError: true,
    };
  }

  const raw = await response.text();
  let data: Record<string, unknown>;
  try {
    data = parseAgentPayload(raw);
  } catch {
    return {
      text: response.ok ? USER_ERRORS.parse_error : USER_ERRORS.http_error,
      sessionId: args.sessionId,
      language,
      errorType: response.ok ? 'parse_error' : 'http_error',
      isError: true,
    };
  }
  const reply = replyFromPayload(data, args.sessionId, language);
  if (!response.ok && !reply.errorType) {
    return { ...reply, isError: true, errorType: 'http_error', text: reply.text || USER_ERRORS.http_error };
  }
  return reply;
}
