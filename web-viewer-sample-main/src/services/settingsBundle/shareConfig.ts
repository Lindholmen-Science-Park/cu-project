function trimTrailingSlash(url: string): string {
    return url.replace(/\/+$/, '');
}

function readRequiredShareEnv(name: 'VITE_SHARE_API_ENDPOINT' | 'VITE_SHARE_PUBLIC_BASE_URL'): string {
    const value = trimTrailingSlash(String(import.meta.env[name] || '').trim());
    if (!value) {
        throw new Error(
            `${name} is not set. Add it to the repo-root .env (see .env.example).`,
        );
    }
    return value;
}

/** API base for `POST /shares` and `GET /shares/{shareId}`. */
export function getShareApiEndpoint(): string {
    return readRequiredShareEnv('VITE_SHARE_API_ENDPOINT');
}

/** Public URL root used when building share links shown to users. */
export function getSharePublicBaseUrl(): string {
    return readRequiredShareEnv('VITE_SHARE_PUBLIC_BASE_URL');
}
