/** Bottom-sheet roots that bookmark save/toast should anchor above. */
export const POI_SHEET_SELECTOR =
    '.cu-poi-info-card__sheet, .cu-restroom-widget__sheet, .cu-quiet-widget__sheet';

export function findActivePoiSheetElement(): HTMLElement | null {
    if (typeof document === 'undefined') return null;
    const sheets = document.querySelectorAll<HTMLElement>(POI_SHEET_SELECTOR);
    if (sheets.length === 0) return null;
    let best: HTMLElement | null = null;
    let bestBottom = -1;
    sheets.forEach((el) => {
        const rect = el.getBoundingClientRect();
        if (rect.height < 8) return;
        if (rect.bottom > bestBottom) {
            bestBottom = rect.bottom;
            best = el;
        }
    });
    return best;
}
