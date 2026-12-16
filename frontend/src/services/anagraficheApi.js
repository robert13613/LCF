import { apiFetch } from './apiClient.js';

// Punti, categorie e settimane cambiano di rado: una sola chiamata per sessione.
let inCorso = null;

export function getAnagrafiche() {
  if (!inCorso) {
    inCorso = apiFetch('/api/anagrafiche').catch((err) => {
      inCorso = null;
      throw err;
    });
  }
  return inCorso;
}

export function nomePunto(punti, id) {
  const p = (punti || []).find((x) => x.id === id);
  return p ? `${p.nome} (${id})` : id || 'Punto non indicato';
}
