/**
 * Frontend configuration. Everything the app reads from the environment is here;
 * nothing else should touch `import.meta.env` directly.
 *
 * Only variables prefixed with VITE_ reach the browser bundle, and they are
 * PUBLIC once built: never put secrets in them.
 */
const env = import.meta.env;

/** Base path (or URL) of the backend API. Defaults to the same-origin `/api`,
 *  which the Vite dev proxy and the nginx container both forward to the backend. */
export const API_BASE_URL = (env.VITE_API_BASE_URL || '/api').replace(/\/+$/, '');

/** Google sign-in client id (public by design). Removed in Phase 1. */
export const GOOGLE_CLIENT_ID = env.VITE_GOOGLE_CLIENT_ID || '';
