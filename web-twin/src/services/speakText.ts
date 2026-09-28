export type SpeechController = {
  cancel: (opts?: { notify?: boolean }) => void;
};

function ttsLanguageFor(uiLang: string): string {
  const base = String(uiLang || 'en')
    .split('-')[0]
    .toLowerCase();
  if (base === 'sv') return 'sv-SE';
  if (base === 'fr') return 'fr-FR';
  if (base === 'es') return 'es-ES';
  return 'en-US';
}

/** Browser Speech Synthesis — Web Twin substitute for the CU speech-services gateway. */
export function speakText(
  text: string,
  options: {
    uiLang: string;
    onEnd?: () => void;
    onError?: () => void;
  },
): SpeechController {
  const synth = typeof window !== 'undefined' ? window.speechSynthesis : null;
  const plain = text.replace(/\s*\n+\s*/g, ' ').trim();
  if (!synth || !plain) {
    options.onError?.();
    return { cancel: () => undefined };
  }
  synth.cancel();
  const utterance = new SpeechSynthesisUtterance(plain);
  utterance.lang = ttsLanguageFor(options.uiLang);
  let finished = false;
  const finish = (ok: boolean) => {
    if (finished) return;
    finished = true;
    if (ok) options.onEnd?.();
    else options.onError?.();
  };
  utterance.onend = () => finish(true);
  utterance.onerror = () => finish(false);
  synth.speak(utterance);
  return {
    cancel: (opts) => {
      synth.cancel();
      if (opts?.notify === false) {
        finished = true;
        return;
      }
      finish(true);
    },
  };
}
