import { apiFetch } from './apiClient.js';

const TOKEN_KEY = "buby_token";
const USER_KEY = "buby_user";

/**
 * Effettua il login chiamando POST /api/auth/login del backend.
 *
 * @param {string} email - Email dell'utente
 * @param {string} password - Password in chiaro
 * @returns {Promise<{ token: string, user: object }>}
 */
export async function login(email, password) {
  const data = await apiFetch("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });

  const token = data.access_token || data.token;
  const user = data.utente || data;

  if (!token) {
    throw new Error("Il backend non ha restituito un token di accesso.");
  }

  return { token, user };
}

/**
 * Recupera i dati dell'utente autenticato chiamando GET /api/auth/me.
 *
 * @returns {Promise<object>} Dati utente restituiti dal backend
 */
export async function getMe() {
  return await apiFetch("/api/auth/me");
}

/**
 * Salva token e dati utente in localStorage.
 */
export function saveSession(token, user) {
  try {
    localStorage.setItem(TOKEN_KEY, token);
    localStorage.setItem(USER_KEY, JSON.stringify(user));
  } catch {
    // localStorage non disponibile
  }
}

/**
 * Legge il token JWT da localStorage.
 * @returns {string|null}
 */
export function getToken() {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

/**
 * Legge i dati utente da localStorage.
 * @returns {object|null}
 */
export function getUser() {
  try {
    const raw = localStorage.getItem(USER_KEY);
    if (!raw) return null;
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

/**
 * Rimuove token e dati utente da localStorage (logout).
 */
export function clearSession() {
  try {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
  } catch {
    // localStorage non disponibile
  }
}