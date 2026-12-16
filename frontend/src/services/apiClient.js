/**
 * Client HTTP base per le chiamate alle API del backend Buby Solidale.
 *
 * Risolve l'URL base da import.meta.env.VITE_API_URL con fallback su http://localhost:8000,
 * aggiunge automaticamente l'header Content-Type: application/json e, se presente,
 * allega Authorization: Bearer <token> prelevato da localStorage.
 */

const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

const TOKEN_KEY = "buby_token";

function getToken() {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

/**
 * Effettua una fetch verso l'API backend gestendo automaticamente:
 * - base URL
 * - header Content-Type: application/json
 * - header Authorization: Bearer <token> (se token presente in localStorage)
 * - parsing della risposta JSON
 * - lancio di errore con status e message in caso di risposta non OK
 *
 * @param {string} path - Path dell'endpoint (es. "/api/auth/login")
 * @param {object} options - Opzioni fetch (method, body, headers, ...)
 * @returns {Promise<any>} Corpo JSON della risposta
 * @throws {object} Errore con proprietà `status` e `message`
 */
export async function apiFetch(path, options = {}) {
  const token = getToken();

  const headers = {
    "Content-Type": "application/json",
    ...options.headers,
  };

  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    let message = "Errore nella chiamata API";
    try {
      const errBody = await response.json();
      message = errBody.errore?.messaggio || errBody.detail || errBody.messaggio || message;
    } catch {
      // Il backend non ha restituito JSON valido
    }
    const err = new Error(message);
    err.status = response.status;
    err.message = message;
    throw err;
  }

  // Risposte 204 No Content non hanno body JSON
  if (response.status === 204) {
    return null;
  }

  return await response.json();
}