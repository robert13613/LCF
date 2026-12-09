BEGIN;

CREATE TABLE IF NOT EXISTS solidale.rischio_turno (
    turno_id       bigint PRIMARY KEY
                   REFERENCES solidale.turno(id) ON DELETE CASCADE,
    probabilita    numeric(4,3) NOT NULL
                   CHECK (probabilita BETWEEN 0 AND 1),
    da_rinforzare  boolean NOT NULL,
    aggiornato_il  timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE solidale.rischio_turno IS
    'Stima del rischio di scopertura a livello di turno; aggiornata dal modello.';
COMMENT ON COLUMN solidale.rischio_turno.aggiornato_il IS
    'Timestamp dell''ultima scrittura del risultato del modello.';

CREATE OR REPLACE FUNCTION solidale.aggiorna_timestamp_rischio_turno()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.aggiornato_il := now();
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_aggiorna_timestamp_rischio_turno
    ON solidale.rischio_turno;
CREATE TRIGGER trg_aggiorna_timestamp_rischio_turno
    BEFORE UPDATE ON solidale.rischio_turno
    FOR EACH ROW
    EXECUTE FUNCTION solidale.aggiorna_timestamp_rischio_turno();

COMMENT ON TABLE solidale.rischio_assegnazione IS
    'DEPRECATA: non usata dal backend dopo la migrazione al rischio per turno. Conservata temporaneamente per non perdere le stime storiche.';

COMMIT;
