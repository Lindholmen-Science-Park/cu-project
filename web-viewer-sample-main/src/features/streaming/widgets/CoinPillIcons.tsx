import React from 'react';
import {
    ElevatorIcon,
    EmergencyExitsIcon,
    KioskIcon,
    TicketIcon,
    type FigmaIconProps,
} from '@icons/FigmaIcons';

type CoinPillIconProps = FigmaIconProps;

const ICON_CONTAIN: Pick<FigmaIconProps, 'fit'> = { fit: 'contain' };

export type GeneralCoinPillType = 'kiosk' | 'elevator' | 'emergencyExit' | 'ticket_office';

const GENERAL_COIN_PILL_TYPE_SET = new Set<string>(['kiosk', 'elevator', 'emergencyExit', 'ticket_office']);

const CMS_GENERAL_COIN_TYPE_ALIASES: Record<string, GeneralCoinPillType> = {
    emergency_exit: 'emergencyExit',
};

const COIN_LABEL_ICON_TO_TYPE: Record<string, GeneralCoinPillType> = {
    'kiosk.svg': 'kiosk',
    'elevator.svg': 'elevator',
    'emergency_exits.svg': 'emergencyExit',
    'ticket.svg': 'ticket_office',
    /* Deprecated purple-disc basenames — kept for stale Kit payloads. */
    'icon_kiosk.svg': 'kiosk',
    'icon_elevator.svg': 'elevator',
    'icon_emergency_exit.svg': 'emergencyExit',
    'icon_ticket_office.svg': 'ticket_office',
};

export function resolveGeneralCoinPillType(coinType: string, labelIcon?: string): GeneralCoinPillType | null {
    const normalized = CMS_GENERAL_COIN_TYPE_ALIASES[coinType] ?? coinType;
    if (GENERAL_COIN_PILL_TYPE_SET.has(normalized)) return normalized as GeneralCoinPillType;
    const fromLabel = labelIcon ? COIN_LABEL_ICON_TO_TYPE[labelIcon] : undefined;
    return fromLabel ?? null;
}

const GENERAL_COIN_PILL_ICON: Record<GeneralCoinPillType, React.FC<FigmaIconProps>> = {
    kiosk: KioskIcon,
    elevator: ElevatorIcon,
    emergencyExit: EmergencyExitsIcon,
    ticket_office: TicketIcon,
};

/** Proximity pill — purple disc + white Figma glyph (IconBubbleOverlay). */
export function GeneralCoinPillIcon({
    coinType,
    labelIcon,
    ...props
}: CoinPillIconProps & { coinType: string; labelIcon?: string }) {
    const resolved = resolveGeneralCoinPillType(coinType, labelIcon);
    if (!resolved) return null;
    const Icon = GENERAL_COIN_PILL_ICON[resolved];
    return (
        <Icon
            className="icon-bubble-coin-glyph"
            width={20}
            height={20}
            {...ICON_CONTAIN}
            {...props}
        />
    );
}
