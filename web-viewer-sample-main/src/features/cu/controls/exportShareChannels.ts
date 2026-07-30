import iconCopyLink from '@icons/settings/icon_copy_link.svg';
import iconEmail from '@icons/settings/icon_email.svg';
import iconMessenger from '@icons/settings/icon_messenger.svg';
import iconTextMessage from '@icons/settings/icon_text_message.svg';
import iconWhatsapp from '@icons/settings/icon_whatsapp.svg';

export type ExportShareChannelId = 'sms' | 'whatsapp' | 'email' | 'messenger' | 'copy';

export interface ExportShareChannelDef {
    id: ExportShareChannelId;
    iconSrc: string;
    iconWidth: number;
    iconHeight: number;
    labelKey: string;
}

/** Figma order: Text message → WhatsApp → Email → Messenger → Copy link */
export const EXPORT_SHARE_CHANNELS: readonly ExportShareChannelDef[] = [
    {
        id: 'sms',
        iconSrc: iconTextMessage,
        iconWidth: 17,
        iconHeight: 16,
        labelKey: 'settings.export.shareSms',
    },
    {
        id: 'whatsapp',
        iconSrc: iconWhatsapp,
        iconWidth: 17,
        iconHeight: 17,
        labelKey: 'settings.export.shareWhatsapp',
    },
    {
        id: 'email',
        iconSrc: iconEmail,
        iconWidth: 16,
        iconHeight: 12,
        labelKey: 'settings.export.shareEmail',
    },
    {
        id: 'messenger',
        iconSrc: iconMessenger,
        iconWidth: 17,
        iconHeight: 17,
        labelKey: 'settings.export.shareMessenger',
    },
    {
        id: 'copy',
        iconSrc: iconCopyLink,
        iconWidth: 14,
        iconHeight: 16,
        labelKey: 'settings.export.copyLink',
    },
] as const;
