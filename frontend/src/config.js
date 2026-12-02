// All frontend settings; nothing else reads import.meta.env.
// VITE_* values are public once built: never put secrets in them.
const env = import.meta.env;

// Same-origin /api by default: the Vite dev proxy and nginx forward it to the backend.
export const API_BASE_URL = (env.VITE_API_BASE_URL || '/api').replace(/\/+$/, '');

export const GOOGLE_CLIENT_ID = env.VITE_GOOGLE_CLIENT_ID || '';
