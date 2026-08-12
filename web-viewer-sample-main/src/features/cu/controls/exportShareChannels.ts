export type ExportShareChannelId = 'sms' | 'whatsapp' | 'email' | 'messenger' | 'copy';

export interface ExportShareChannelDef {
    id: ExportShareChannelId;
    labelKey: string;
}

/** Figma order: Text message → WhatsApp → Email → Messenger → Copy link */
export const EXPORT_SHARE_CHANNELS: readonly ExportShareChannelDef[] = [
    {
        id: 'sms',
        labelKey: 'settings.export.shareSms',
    },
    {
        id: 'whatsapp',
        labelKey: 'settings.export.shareWhatsapp',
    },
    {
        id: 'email',
        labelKey: 'settings.export.shareEmail',
    },
    {
        id: 'messenger',
        labelKey: 'settings.export.shareMessenger',
    },
    {
        id: 'copy',
        labelKey: 'settings.export.copyLink',
    },
] as const;
