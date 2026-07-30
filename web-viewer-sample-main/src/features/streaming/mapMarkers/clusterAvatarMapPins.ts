/** Screen-space distance (px) below which avatar pins merge into one cluster badge. */
export const AVATAR_PIN_CLUSTER_THRESHOLD_PX = 52;

/** Bird-eye zoom level applied when the user activates a cluster (uncluster / focus). */
export const AVATAR_PIN_CLUSTER_FOCUS_ZOOM_LEVEL = 2.5;

export type ClusterableMapPin = {
  key: string;
  x: number;
  y: number;
};

export type AvatarMapPinCluster<T extends ClusterableMapPin> = {
  key: string;
  x: number;
  y: number;
  members: T[];
};

function clusterRoot(parent: number[], i: number): number {
  if (parent[i] !== i) parent[i] = clusterRoot(parent, parent[i]);
  return parent[i];
}

function clusterUnion(parent: number[], a: number, b: number): void {
  const ra = clusterRoot(parent, a);
  const rb = clusterRoot(parent, b);
  if (ra !== rb) parent[rb] = ra;
}

/**
 * Groups bird's-eye avatar pins whose projected screen positions are within
 * {@link AVATAR_PIN_CLUSTER_THRESHOLD_PX}. Singletons are returned as clusters of one.
 */
export function clusterAvatarMapPins<T extends ClusterableMapPin>(
  pins: T[],
  thresholdPx: number = AVATAR_PIN_CLUSTER_THRESHOLD_PX,
): AvatarMapPinCluster<T>[] {
  const n = pins.length;
  if (n === 0) return [];

  const parent = pins.map((_, i) => i);
  const thresholdSq = thresholdPx * thresholdPx;

  for (let i = 0; i < n; i++) {
    for (let j = i + 1; j < n; j++) {
      const dx = pins[i].x - pins[j].x;
      const dy = pins[i].y - pins[j].y;
      if (dx * dx + dy * dy <= thresholdSq) {
        clusterUnion(parent, i, j);
      }
    }
  }

  const groups = new Map<number, number[]>();
  for (let i = 0; i < n; i++) {
    const root = clusterRoot(parent, i);
    const list = groups.get(root);
    if (list) list.push(i);
    else groups.set(root, [i]);
  }

  return Array.from(groups.values()).map((indices) => {
    const members = indices.map((i) => pins[i]);
    const count = members.length;
    const x = members.reduce((sum, m) => sum + m.x, 0) / count;
    const y = members.reduce((sum, m) => sum + m.y, 0) / count;
    const key =
      count === 1
        ? members[0].key
        : `avatar-cluster:${members
            .map((m) => m.key)
            .sort()
            .join('|')}`;
    return { key, x, y, members };
  });
}
