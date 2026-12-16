import { apiFetch } from './apiClient.js';

/** Le donazioni del donatore loggato (il backend filtra dal token). */
export function getMieDonazioni(stato) {
  const q = stato ? `?stato=${encodeURIComponent(stato)}` : '';
  return apiFetch(`/api/donazioni${q}`);
}

/** Nuova donazione offerta: { punto_id, data, righe: [{categoria_id, prodotto, quantita, unita}], nota }. */
export function inviaDonazione(donazione) {
  return apiFetch('/api/donazioni', {
    method: 'POST',
    body: JSON.stringify(donazione),
  });
}
