/** Move item at `fromIndex` to `toIndex` in a copy of `ids`. */
export function moveIdInOrder(ids: string[], fromIndex: number, toIndex: number): string[] {
    if (fromIndex === toIndex || fromIndex < 0 || toIndex < 0) return ids;
    if (fromIndex >= ids.length || toIndex >= ids.length) return ids;
    const next = [...ids];
    const [removed] = next.splice(fromIndex, 1);
    next.splice(toIndex, 0, removed);
    return next;
}

export function moveIdEarlier(ids: string[], id: string): string[] {
    const i = ids.indexOf(id);
    if (i <= 0) return ids;
    return moveIdInOrder(ids, i, i - 1);
}

export function moveIdLater(ids: string[], id: string): string[] {
    const i = ids.indexOf(id);
    if (i < 0 || i >= ids.length - 1) return ids;
    return moveIdInOrder(ids, i, i + 1);
}
