import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';

import en from './locales/en.json';
import sv from './locales/sv.json';
import fr from './locales/fr.json';
import es from './locales/es.json';

i18n.use(initReactI18next).init({
  resources: {
    en: { translation: en },
    sv: { translation: sv },
    fr: { translation: fr },
    es: { translation: es },
  },
  fallbackLng: 'en',
  supportedLngs: ['en', 'sv', 'fr', 'es'],
  interpolation: {
    escapeValue: false,
  },
});

export const SUPPORTED_LANGUAGES = ['en', 'sv', 'fr', 'es'] as const;
export type SupportedLanguage = (typeof SUPPORTED_LANGUAGES)[number];

export function isSupportedLanguage(value: string): value is SupportedLanguage {
  return (SUPPORTED_LANGUAGES as readonly string[]).includes(value);
}

function syncDocumentLanguage(lang: string): void {
  if (typeof document === 'undefined') return;
  const base = String(lang || 'en').split('-')[0].toLowerCase();
  if (document.documentElement.lang !== base) {
    document.documentElement.lang = base;
  }
  const title = i18n.t('app.documentTitle');
  if (title && document.title !== title) {
    document.title = title;
  }
  const skip = document.querySelector<HTMLAnchorElement>('.skip-to-content');
  const skipLabel = i18n.t('app.skipToContent');
  if (skip && skipLabel) {
    skip.textContent = skipLabel;
  }
}

if (typeof window !== 'undefined') {
  if (i18n.isInitialized) {
    syncDocumentLanguage(i18n.language);
  } else {
    i18n.on('initialized', () => syncDocumentLanguage(i18n.language));
  }
  i18n.on('languageChanged', (lng) => syncDocumentLanguage(lng));
}

export default i18n;
