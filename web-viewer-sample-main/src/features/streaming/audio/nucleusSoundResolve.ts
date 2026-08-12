/**
 * Resolve Kit-relative paths under ``nucleus/sounds/`` to Vite asset URLs.
 *
 * Pulled from Nucleus ``/Projects/CU/Sounds/`` via ``pullnucleus.bat``.
 * Index keys: path relative to ``nucleus/sounds/`` (e.g.
 * ``environmental/no event/260430_006_arena.wav``) and basename fallback.
 */

const SOUNDS_ROOT_MARKER = '/nucleus/sounds/';

const nucleusSoundIndex: Record<string, string> = {};
const rawNucleusSounds = import.meta.glob(
    '@nucleus-sounds/**/*.{wav,mp3,ogg,flac}',
    { eager: true, import: 'default' },
);

for (const [path, url] of Object.entries(rawNucleusSounds)) {
    const normalized = path.replace(/\\/g, '/');
    const idx = normalized.indexOf(SOUNDS_ROOT_MARKER);
    if (idx >= 0) {
        const rel = normalized.slice(idx + SOUNDS_ROOT_MARKER.length);
        nucleusSoundIndex[rel] = url as string;
    }
    const filename = normalized.split('/').pop();
    if (filename) nucleusSoundIndex[filename] = url as string;
}

/** Basename of a Kit-relative sound path (for debug logs). */
export function basenameSoundFile(file: string): string {
    const parts = file.replace(/\\/g, '/').split('/');
    return parts[parts.length - 1] ?? file;
}

/**
 * Resolve a Kit ``environmental_sounds`` / emitter ``file`` field to a browser URL.
 * Accepts paths relative to ``nucleus/sounds/`` or bare filenames.
 */
export function resolveNucleusSoundUrl(file: string): string {
    if (!file) return '';
    if (file.startsWith('http://') || file.startsWith('https://')) return file;
    const normalized = file.replace(/\\/g, '/');
    return (
        nucleusSoundIndex[normalized]
        ?? nucleusSoundIndex[normalized.split('/').pop() ?? '']
        ?? file
    );
}
