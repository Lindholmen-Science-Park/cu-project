/**
 * Environmental sound engine — non-spatial loop beds; v3 Kit LOS audibility drives per-zone gain.
 * Loop files are signed CMS https URLs from the selected event (not Nucleus bundle paths).
 */

import { getSharedAudioContext, onSharedAudioUnlocked } from './sharedAudioContext';
import {
    type EnvironmentalSoundDef,
    type EnvironmentalSoundsConfig,
    DEFAULT_LISTENER_HEIGHT_CM,
    isLosZonesConfig,
    zoneVoiceDefs,
} from './environmentalSoundGain';

/** CMS signed URLs only — environmental beds do not use Nucleus bundle paths. */
function resolveEnvironmentalSoundUrl(file: string): string {
    const trimmed = file.trim();
    if (!trimmed) return '';
    if (/^https?:\/\//i.test(trimmed)) return trimmed;
    console.warn(
        `[environmentalSoundEngine] expected CMS signed URL for zone file, got: ${trimmed}`,
    );
    return '';
}

/** Fast rise when entering / Kit gain increases. */
const GAIN_ATTACK_S = 0.15;
/** Linear slide when Kit gain decreases (distance falloff between updates). */
const GAIN_FOLLOW_S = 0.4;
/** Linear fade to silence when leaving a zone (target → 0). */
const GAIN_RELEASE_S = 2.5;
const GAIN_SILENCE_EPS = 0.001;
const GAIN_CHANGE_EPS = 0.0005;
const GAIN_RAMP_S = GAIN_ATTACK_S;

type ZoneVoice = {
    id: string;
    zone: { id: string; file: string; volume?: number };
    source: AudioBufferSourceNode | null;
    gain: GainNode;
    loading: boolean;
    failed: boolean;
};

class EnvironmentalSoundEngine {
    private _config: EnvironmentalSoundsConfig | null = null;
    private _voices = new Map<string, ZoneVoice>();
    private _masterGain: GainNode | null = null;
    private _started = false;
    private _unlocked = false;
    private _bufferCache = new Map<string, Promise<AudioBuffer>>();
    private _unlockSubscribed = false;
    private _masterLevel = 1;
    private _kitGains = new Map<string, number>();

    constructor() {
        this._ensureUnlockSubscription();
    }

    private _ensureUnlockSubscription(): void {
        if (this._unlockSubscribed) return;
        this._unlockSubscribed = true;
        onSharedAudioUnlocked(() => this.markUnlocked());
    }

    private _syncUnlockFromContext(): void {
        if (this._unlocked) return;
        if (getSharedAudioContext().state === 'running') this.markUnlocked();
    }

    start(): void {
        if (this._started) return;
        const ctx = getSharedAudioContext();
        this._masterGain = ctx.createGain();
        this._masterGain.gain.value = this._masterLevel;
        this._masterGain.connect(ctx.destination);
        this._started = true;
        this._syncUnlockFromContext();
        if (this._config) this._rebuildVoices();
    }

    markUnlocked(): void {
        this._unlocked = true;
        for (const voice of this._voices.values()) {
            if (!voice.source && !voice.loading && !voice.failed) {
                void this._startVoice(voice);
            }
        }
    }

    setMasterGain(level: number): void {
        const clamped = Math.max(0, level);
        this._masterLevel = clamped;
        if (!this._masterGain) return;
        const ctx = getSharedAudioContext();
        this._masterGain.gain.setTargetAtTime(clamped, ctx.currentTime, GAIN_RAMP_S);
    }

    setConfig(config: EnvironmentalSoundsConfig | null): void {
        const enabled = Boolean(config?.enabled && config.zones?.length);
        const next = enabled ? config : null;
        const same = JSON.stringify(this._config) === JSON.stringify(next);
        if (same) return;
        this._disposeAllVoices();
        this._kitGains.clear();
        this._config = next;
        this._syncUnlockFromContext();
        if (next) this._prefetchZoneBuffers(next);
        if (this._started && next) {
            this._rebuildVoices();
            if (this._kitGains.size > 0) this._applyKitGainsToVoices();
        }
    }

    /** Ramp from whatever is audibly playing now (including mid-fade), not a stale target. */
    private _scheduleZoneGain(
        gainNode: GainNode,
        target: number,
        now: number,
        instantCutoff = false,
    ): void {
        const targetClamped = Math.max(0, target);
        if (instantCutoff && targetClamped <= GAIN_SILENCE_EPS) {
            gainNode.gain.cancelScheduledValues(now);
            gainNode.gain.setValueAtTime(0, now);
            return;
        }

        gainNode.gain.cancelScheduledValues(now);
        const current = gainNode.gain.value;
        gainNode.gain.setValueAtTime(current, now);

        const delta = targetClamped - current;
        if (Math.abs(delta) <= GAIN_CHANGE_EPS) return;

        if (delta < 0) {
            const duration =
                targetClamped <= GAIN_SILENCE_EPS ? GAIN_RELEASE_S : GAIN_FOLLOW_S;
            gainNode.gain.linearRampToValueAtTime(targetClamped, now + duration);
            return;
        }

        gainNode.gain.setTargetAtTime(targetClamped, now, GAIN_ATTACK_S);
    }

    private _applyKitGainsToVoices(instantCutoff = false): void {
        if (!this._config || !isLosZonesConfig(this._config) || !this._masterGain) return;
        const ctx = getSharedAudioContext();
        const now = ctx.currentTime;
        for (const [id, voice] of this._voices) {
            const zone = this._config.zones.find((z) => z.id === id);
            const base = zone?.volume ?? 1;
            const g = (this._kitGains.get(id) ?? 0) * base;
            this._scheduleZoneGain(voice.gain, g, now, instantCutoff);
        }
    }

    /** Cut any zone already at Kit gain 0 (e.g. mid-release fade after relocation). */
    snapSilentZoneGains(): void {
        if (!this._config || !isLosZonesConfig(this._config) || !this._masterGain) return;
        const ctx = getSharedAudioContext();
        const now = ctx.currentTime;
        for (const [id, voice] of this._voices) {
            const zone = this._config.zones.find((z) => z.id === id);
            const base = zone?.volume ?? 1;
            const g = (this._kitGains.get(id) ?? 0) * base;
            if (g <= GAIN_SILENCE_EPS) {
                this._scheduleZoneGain(voice.gain, 0, now, true);
            }
        }
    }

    setAudibility(
        payload: { groups?: Record<string, { gain?: number }>; instantCutoff?: boolean } | null,
    ): void {
        const groups = payload?.groups;
        if (!groups || typeof groups !== 'object') return;
        const instantCutoff = Boolean(payload?.instantCutoff);

        const next = new Map<string, number>();
        for (const [groupId, entry] of Object.entries(groups)) {
            const gain = entry && typeof entry === 'object' ? Number(entry.gain ?? 0) : 0;
            next.set(groupId, Number.isFinite(gain) ? Math.max(0, gain) : 0);
        }

        let changed = this._kitGains.size !== next.size;
        if (!changed) {
            for (const [id, gain] of next) {
                if ((this._kitGains.get(id) ?? 0) !== gain) {
                    changed = true;
                    break;
                }
            }
        }
        if (!changed && !instantCutoff) return;

        this._kitGains = next;
        this._applyKitGainsToVoices(instantCutoff);
    }

    private _prefetchZoneBuffers(config: EnvironmentalSoundsConfig): void {
        for (const zone of zoneVoiceDefs(config)) {
            const url = resolveEnvironmentalSoundUrl(zone.file);
            if (url) void this._decode(url);
        }
    }

    private _rebuildVoices(): void {
        if (!this._config || !this._masterGain) return;
        for (const zone of zoneVoiceDefs(this._config)) {
            const ctx = getSharedAudioContext();
            const gain = ctx.createGain();
            gain.gain.value = 0;
            gain.connect(this._masterGain);
            const voice: ZoneVoice = {
                id: zone.id,
                zone,
                source: null,
                gain,
                loading: false,
                failed: false,
            };
            this._voices.set(zone.id, voice);
            if (this._unlocked) void this._startVoice(voice);
        }
    }

    private async _startVoice(voice: ZoneVoice): Promise<void> {
        if (voice.source || voice.loading || voice.failed) return;
        voice.loading = true;
        const url = resolveEnvironmentalSoundUrl(voice.zone.file);
        if (!url) {
            console.warn(`[environmentalSoundEngine] zone ${voice.id} has empty file; skipping`);
            voice.failed = true;
            voice.loading = false;
            return;
        }
        let buffer: AudioBuffer;
        try {
            buffer = await this._decode(url);
        } catch (err) {
            console.warn(
                `[environmentalSoundEngine] failed to decode ${url} for zone ${voice.id}:`,
                err,
            );
            voice.failed = true;
            voice.loading = false;
            return;
        }
        voice.loading = false;

        const ctx = getSharedAudioContext();
        const source = ctx.createBufferSource();
        source.buffer = buffer;
        source.loop = true;
        source.connect(voice.gain);
        source.start();
        voice.source = source;

        const zone = this._config?.zones.find((z) => z.id === voice.id);
        const base = zone?.volume ?? 1;
        voice.gain.gain.value = (this._kitGains.get(voice.id) ?? 0) * base;
    }

    private _decode(url: string): Promise<AudioBuffer> {
        const cached = this._bufferCache.get(url);
        if (cached) return cached;
        const ctx = getSharedAudioContext();
        const promise = fetch(url)
            .then((r) => {
                if (!r.ok) throw new Error(`HTTP ${r.status} for ${url}`);
                return r.arrayBuffer();
            })
            .then((buf) => ctx.decodeAudioData(buf));
        this._bufferCache.set(url, promise);
        promise.catch(() => {
            this._bufferCache.delete(url);
        });
        return promise;
    }

    private _disposeVoice(voice: ZoneVoice): void {
        try {
            voice.source?.stop();
        } catch {
            /* already stopped */
        }
        try {
            voice.source?.disconnect();
        } catch {
            /* noop */
        }
        try {
            voice.gain.disconnect();
        } catch {
            /* noop */
        }
        voice.source = null;
    }

    private _disposeAllVoices(): void {
        for (const voice of this._voices.values()) {
            this._disposeVoice(voice);
        }
        this._voices.clear();
    }
}

let singleton: EnvironmentalSoundEngine | null = null;

export function getEnvironmentalSoundEngine(): EnvironmentalSoundEngine {
    if (!singleton) singleton = new EnvironmentalSoundEngine();
    return singleton;
}

function parseLosZone(raw: unknown): EnvironmentalSoundDef | null {
    if (!raw || typeof raw !== 'object') return null;
    const entry = raw as Record<string, unknown>;
    const id = entry.id;
    const file = entry.file;
    if (typeof id !== 'string' || typeof file !== 'string') return null;
    const anchorsRaw = entry.anchors;
    const anchors: EnvironmentalSoundDef['anchors'] = [];
    if (Array.isArray(anchorsRaw)) {
        for (const a of anchorsRaw) {
            if (!a || typeof a !== 'object') continue;
            const anchor = a as Record<string, unknown>;
            const aid = anchor.id;
            const pos = anchor.position;
            if (typeof aid !== 'string' || !Array.isArray(pos) || pos.length < 3) continue;
            anchors.push({
                id: aid,
                primPath: typeof anchor.primPath === 'string' ? anchor.primPath : undefined,
                position: [Number(pos[0]), Number(pos[1]), Number(pos[2])],
            });
        }
    }
    return {
        id,
        file,
        volume: entry.volume != null ? Number(entry.volume) : undefined,
        anchors,
    };
}

/** Parse Kit ``environmentalSoundsStatus`` catalog (schema v3 only). */
export function parseEnvironmentalSoundsConfig(raw: unknown): EnvironmentalSoundsConfig | null {
    if (!raw || typeof raw !== 'object') return null;
    const p = raw as Record<string, unknown>;
    if (!p.enabled) return null;
    if (Number(p.schemaVersion ?? 0) !== 3) return null;
    const zonesRaw = p.zones;
    if (!Array.isArray(zonesRaw) || zonesRaw.length === 0) return null;

    const zones: EnvironmentalSoundDef[] = [];
    for (const z of zonesRaw) {
        const parsed = parseLosZone(z);
        if (parsed) zones.push(parsed);
    }
    if (!zones.length) return null;

    return {
        enabled: true,
        schemaVersion: 3,
        listenerHeightCm:
            p.listenerHeightCm != null ? Number(p.listenerHeightCm) : DEFAULT_LISTENER_HEIGHT_CM,
        checkIntervalSec: p.checkIntervalSec != null ? Number(p.checkIntervalSec) : undefined,
        losMaxRadiusCm: p.losMaxRadiusCm != null ? Number(p.losMaxRadiusCm) : undefined,
        falloffStartCm: p.falloffStartCm != null ? Number(p.falloffStartCm) : undefined,
        falloffEndCm: p.falloffEndCm != null ? Number(p.falloffEndCm) : undefined,
        zones,
    };
}
