import imageAvatarSagaSvg from '@icons/interaction/image_avatar_saga.svg';
import imageAvatarOlivPlaceholderSvg from '@icons/interaction/image_avatar_oliv_placeholder.svg';

/** Small circular NPC portrait (32×32) by `avatarId`. */
const PORTRAIT_BY_AVATAR_ID: Record<string, string> = {
    saga: imageAvatarSagaSvg,
    oliv: imageAvatarOlivPlaceholderSvg,
};

export function npcPortraitIconUrl(avatarId: string | undefined): string {
    const id = String(avatarId || '').trim().toLowerCase();
    return PORTRAIT_BY_AVATAR_ID[id] ?? imageAvatarOlivPlaceholderSvg;
}

export { imageAvatarSagaSvg, imageAvatarOlivPlaceholderSvg };
