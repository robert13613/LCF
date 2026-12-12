-- =====================================================================
-- Contratto API v0.2.3 – le tre richieste del committente
-- Da lanciare una volta sul database esistente, DOPO migrazione_contratto_v0_2_2.sql (idempotente).
--   1. codici delle assegnazioni create dall'app (adesione del volontario a un turno)
--   2. tabella rinforzo_suggerito (Chi attivare per un turno da rinforzare)
--   3. indici per l'area volontario
-- Non cancella e non modifica dati esistenti.
-- =====================================================================
BEGIN;

-- 1. Assegnazioni create dall'app: T50001, T50002, ... (le storiche arrivano a T15305)
CREATE SEQUENCE IF NOT EXISTS solidale.assegnazione_app_seq START WITH 50001;
ALTER TABLE solidale.assegnazione
  ALTER COLUMN id SET DEFAULT 'T' || lpad(nextval('solidale.assegnazione_app_seq')::text, 5, '0');

-- 2. Chi attivare per un turno da rinforzare (GET /api/turni/{turno_id}/rinforzi, GET /api/miei-turni)
--    Scritta dal team dati con sostituti.rinforzi_per_turno(); il rischio è per turno, non per assegnazione.
CREATE TABLE IF NOT EXISTS solidale.rinforzo_suggerito (
    turno_id       bigint   NOT NULL REFERENCES solidale.turno(id) ON DELETE CASCADE,
    volontario_id  text     NOT NULL REFERENCES solidale.volontario(id),
    posizione      smallint NOT NULL CHECK (posizione BETWEEN 1 AND 5),
    punteggio      numeric(4,3) NOT NULL CHECK (punteggio BETWEEN 0 AND 1),
    motivi         text[]   NOT NULL DEFAULT '{}',
    modello        text     NOT NULL,
    versione       text     NOT NULL,
    generata_il    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (turno_id, volontario_id),
    UNIQUE (turno_id, posizione)
);
COMMENT ON TABLE  solidale.rinforzo_suggerito IS
    'Volontari da attivare per un turno da rinforzare (sostituti.py, rinforzi_per_turno). Contratto v0.2.3.';
COMMENT ON COLUMN solidale.rinforzo_suggerito.motivi IS
    'Frasi brevi mostrate così come sono, senza percentuali di presenza.';

-- 3. Indici per /api/miei-turni e per i controlli di adesione (stessa data e fascia)
CREATE INDEX IF NOT EXISTS idx_assegnazione_volontario ON solidale.assegnazione (volontario_id);
CREATE INDEX IF NOT EXISTS idx_turno_data ON solidale.turno (data, fascia);

COMMIT;

-- Controllo
SELECT column_default FROM information_schema.columns
 WHERE table_schema = 'solidale' AND table_name = 'assegnazione' AND column_name = 'id';
SELECT count(*) AS righe_rinforzo_suggerito FROM solidale.rinforzo_suggerito;
