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

export type ReorderInsertSide = 'before' | 'after';

/** Insert `sourceId` immediately before or after `targetId` in list order. */
export function moveIdRelativeTo(
    ids: string[],
    sourceId: string,
    targetId: string,
    side: ReorderInsertSide,
): string[] {
    const from = ids.indexOf(sourceId);
    const targetIndex = ids.indexOf(targetId);
    if (from < 0 || targetIndex < 0 || sourceId === targetId) return ids;

    let insertAt = side === 'before' ? targetIndex : targetIndex + 1;
    if (from < insertAt) insertAt -= 1;

    return moveIdInOrder(ids, from, insertAt);
}
