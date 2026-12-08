import { API_BASE_URL } from './config';

// fetch for backend calls: sends the login token; a missing or expired token returns the user to the login page.
export async function apiFetch(path, options = {}) {
  const token = localStorage.getItem('token');
  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers: { ...options.headers, ...(token && { Authorization: `Bearer ${token}` }) },
  });
  if (res.status === 401) {
    localStorage.removeItem('token');
    window.location.href = '/login';
    return new Promise(() => {}); // stop the caller while the page redirects
  }
  return res;
}
