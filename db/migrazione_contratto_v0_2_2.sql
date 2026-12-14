BEGIN;

INSERT INTO solidale.parametro (chiave, valore, unita, fonte, valido_dal) VALUES
  ('riduzione_spreco_stimata', 0.199, 'quota',
   'Simulazione Salva-scadenze lug-ott 2026, ipotesi ottimistica, soglia 10 kg (W3_trasferimenti_rivisto)', DATE '2026-12-11')
ON CONFLICT (chiave) DO UPDATE
  SET valore = EXCLUDED.valore,
      unita = EXCLUDED.unita,
      fonte = EXCLUDED.fonte,
      valido_dal = EXCLUDED.valido_dal;

COMMIT;

SELECT chiave, valore, fonte
FROM solidale.parametro
WHERE chiave = 'riduzione_spreco_stimata';
