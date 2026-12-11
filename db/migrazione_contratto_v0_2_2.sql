-- =====================================================================
-- Contratto API v0.2.2 – parametri del team dati
-- Da lanciare una volta sul database esistente (idempotente).
-- Non tocca le tabelle: aggiorna solo la tabella parametro.
-- =====================================================================
BEGIN;

-- Soglie del rischio, usate per:
--   * termometro del punto (/api/turni): probabilità MEDIA dei turni della settimana
--   * da_rinforzare (rischio_turno): probabilità del singolo turno >= soglia_rischio_alto
-- Scelte sul backtest nov 2024 – ott 2026 (723 settimane-punto, 2.205 turni):
--   alto 14% delle settimane-punto (50% dei turni con un'assenza), basso 51% (20%);
--   da_rinforzare segnala il 23% dei turni, con un'assenza nel 45% dei casi (media 29%).
INSERT INTO solidale.parametro (chiave, valore, unita, fonte, valido_dal) VALUES
  ('soglia_rischio_medio', 0.25, 'probabilita',
   'Contratto API v0.2.2: termometro sulla probabilità media dei turni del punto (backtest W4)', DATE '2026-12-11'),
  ('soglia_rischio_alto',  0.35, 'probabilita',
   'Contratto API v0.2.2: termometro alto e da_rinforzare (backtest W4)', DATE '2026-12-11'),
  ('riduzione_spreco_stimata', 0.199, 'quota',
   'Simulazione Salva-scadenze lug–ott 2026, ipotesi ottimistica, soglia 10 kg (W3_trasferimenti_rivisto)', DATE '2026-12-11')
ON CONFLICT (chiave) DO UPDATE
  SET valore = EXCLUDED.valore, unita = EXCLUDED.unita, fonte = EXCLUDED.fonte, valido_dal = EXCLUDED.valido_dal;

COMMIT;

-- Controllo
SELECT chiave, valore, fonte FROM solidale.parametro
 WHERE chiave IN ('soglia_rischio_medio', 'soglia_rischio_alto', 'riduzione_spreco_stimata');
