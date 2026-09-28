export type QuickAction = {
  id: string;
  label: string;
};

export type GuideChatMessage = {
  role: 'user' | 'assistant';
  text: string;
  quickActions?: QuickAction[];
  isError?: boolean;
  lang?: string;
  showLanguagePicker?: boolean;
  languageSwitchMode?: 'picker' | 'confirm';
  languageSwitchConfirmLang?: string;
  languageSwitchPendingId?: 'en' | 'sv';
  languageSwitchConfirmed?: 'yes';
};
