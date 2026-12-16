import { apiFetch } from './apiClient.js';

/** Turni della settimana (lunedì AAAA-MM-GG) con termometro per punto e rischio per turno. */
export function getTurni(settimana) {
  const q = settimana ? `?settimana=${encodeURIComponent(settimana)}` : '';
  return apiFetch(`/api/turni${q}`);
}

/** Chi attivare per un turno da rinforzare. */
export function getRinforzi(turnoId) {
  return apiFetch(`/api/turni/${turnoId}/rinforzi`);
}

/** Classifica dei sostituti per un'assegnazione. */
export function getSostituti(assegnazioneId) {
  return apiFetch(`/api/assegnazioni/${encodeURIComponent(assegnazioneId)}/sostituti`);
}

/** Registra chi sostituisce il volontario assegnato. */
export function registraSostituzione(assegnazioneId, sostitutoId) {
  return apiFetch(`/api/assegnazioni/${encodeURIComponent(assegnazioneId)}/sostituzione`, {
    method: 'POST',
    body: JSON.stringify({ sostituto_id: sostitutoId }),
  });
}

/** Donazioni arrivate dall'app; filtri facoltativi per stato e punto. */
export function getDonazioni({ stato, punto } = {}) {
  const q = new URLSearchParams();
  if (stato) q.set('stato', stato);
  if (punto) q.set('punto', punto);
  const s = q.toString();
  return apiFetch(`/api/donazioni${s ? `?${s}` : ''}`);
}

/** Accetta, rifiuta o fa avanzare una donazione (offerta → accettata → ricevuta…). */
export function aggiornaStatoDonazione(donazioneId, stato, nota) {
  return apiFetch(`/api/donazioni/${encodeURIComponent(donazioneId)}`, {
    method: 'PATCH',
    body: JSON.stringify({ stato, nota: nota || null }),
  });
}
