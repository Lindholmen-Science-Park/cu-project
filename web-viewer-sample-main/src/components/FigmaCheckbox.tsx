import React from 'react';
import { BoxUncheckedIcon, CheckedBoxIcon } from '@icons/FigmaIcons';
import './FigmaCheckbox.css';

export type FigmaCheckboxProps = Omit<React.InputHTMLAttributes<HTMLInputElement>, 'type'> & {
    /** `compact` = 24×24 (filter rows); `default` = 32×32 (export share). */
    size?: 'compact' | 'default';
};

const BOX_PX = { compact: 24, default: 32 } as const;

/**
 * Standard Figma checkbox — `box_unchecked` / `checked_box` with purple fill when checked.
 * Same glyph pair as export share and settings.
 */
export function FigmaCheckbox({
    size = 'default',
    className,
    checked,
    ...inputProps
}: FigmaCheckboxProps) {
    const px = BOX_PX[size];
    const rootClass = [
        'figma-checkbox',
        size === 'compact' ? 'figma-checkbox--compact' : 'figma-checkbox--default',
        className,
    ]
        .filter(Boolean)
        .join(' ');

    return (
        <span className={rootClass}>
            <input
                type="checkbox"
                className="figma-checkbox__input"
                checked={checked}
                {...inputProps}
            />
            {checked ? (
                <CheckedBoxIcon className="figma-checkbox__box" width={px} height={px} aria-hidden />
            ) : (
                <BoxUncheckedIcon className="figma-checkbox__box" width={px} height={px} aria-hidden />
            )}
        </span>
    );
}
