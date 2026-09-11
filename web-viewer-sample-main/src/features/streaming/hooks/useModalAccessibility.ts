import type { RefObject } from 'react';
import { useFocusRestore, type UseFocusRestoreOptions } from './useFocusRestore';
import { useFocusTrap, type UseFocusTrapOptions } from './useFocusTrap';

export type UseModalAccessibilityOptions = UseFocusTrapOptions & UseFocusRestoreOptions;

/**
 * WCAG modal pattern: restore opener focus on close + trap Tab inside the dialog.
 * Pass `initialFocusRef` when the dialog should receive focus on open (Settings, etc.).
 */
export function useModalAccessibility<T extends HTMLElement>(
    containerRef: RefObject<T | null>,
    options?: UseModalAccessibilityOptions,
): void {
    const enabled = options?.enabled ?? true;
    useFocusRestore(enabled, options);
    useFocusTrap(containerRef, { ...options, enabled });
}
