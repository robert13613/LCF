-- =====================================================================
-- Buby Solidale – una query per ogni richiesta del contratto API v0.2.3 (schema v1.0 + v1.1 + migrazioni)
-- Ogni query restituisce UNA riga con il JSON già nella forma del contratto:
-- il backend può eseguirla e restituire il risultato così com'è.
--
-- Qui i parametri sono variabili di psql (:'punto', :'settimana', ...). Nel backend
-- diventano parametri della query (es. %(punto)s con psycopg); stringa vuota = parametro assente.
-- Prova in locale:  psql -d <db> -v punto=PR03 -v settimana= -v ruolo=operatore ... -f query_contratto.sql
-- =====================================================================

-- Gli orari dei messaggi escono con il fuso italiano (impostarlo anche nella connessione del backend)
SET TIME ZONE 'Europe/Rome';

-- ---------------------------------------------------------------------
-- 1. GET /api/anagrafiche
-- ---------------------------------------------------------------------
SELECT json_build_object(
  'punti', (SELECT json_agg(json_build_object(
              'id', id, 'nome', nome, 'comune', comune,
              'frigorifero', frigorifero, 'capienza_kg', capienza_kg) ORDER BY id)
            FROM solidale.punto_ritiro),
  'categorie', (SELECT json_agg(json_build_object(
              'id', id, 'nome', nome, 'macro', macro, 'unita_standard', unita_standard,
              'deperibile', deperibile, 'richiede_frigo', richiede_frigo) ORDER BY id)
            FROM solidale.categoria_prodotto),
  'settimane', (SELECT json_build_object('prima', min(data_rilevazione), 'ultima', max(data_rilevazione))
            FROM solidale.giacenza)
) AS risposta;

-- ---------------------------------------------------------------------
-- 2. GET /api/scadenze?punto=&settimana=
-- ---------------------------------------------------------------------
WITH par AS (
  SELECT :'punto'::text AS punto,
         coalesce(nullif(:'settimana', '')::date,
                  (SELECT max(data_rilevazione) FROM solidale.giacenza)) AS sett,
         (SELECT valore FROM solidale.parametro WHERE chiave = 'giorni_urgenza_alta')  AS g_alta,
         (SELECT valore FROM solidale.parametro WHERE chiave = 'giorni_urgenza_media') AS g_media
), righe AS (
  SELECT g.categoria_id, c.nome AS categoria, g.kg, (g.unita = 'pz') AS kg_stimato,
         g.scadenza_piu_vicina, g.scadenza_piu_vicina - p.sett AS giorni, c.richiede_frigo,
         CASE WHEN g.scadenza_piu_vicina IS NULL          THEN 'nessuna'
              WHEN g.scadenza_piu_vicina - p.sett < 0       THEN 'scaduta'
              WHEN g.scadenza_piu_vicina - p.sett <= p.g_alta  THEN 'alta'
              WHEN g.scadenza_piu_vicina - p.sett <= p.g_media THEN 'media'
              ELSE 'bassa' END AS urgenza
  FROM solidale.giacenza g
  JOIN solidale.categoria_prodotto c ON c.id = g.categoria_id
  JOIN par p ON g.punto_id = p.punto AND g.data_rilevazione = p.sett
  WHERE g.kg > 0
), prev AS (
  -- previsione degli arrivi (Ridge S) per la settimana che inizia il lunedì richiesto; la più recente
  SELECT pr.valore_previsto, pr.intervallo_basso, pr.intervallo_alto, pr.modello, pr.versione
  FROM solidale.previsione pr JOIN par p
    ON pr.punto_id = p.punto AND pr.periodo_inizio = p.sett
   AND pr.target = 'donato_kg' AND pr.categoria_id IS NULL
  ORDER BY pr.generata_il DESC
  LIMIT 1
), eq AS (
  -- quota equa: i kg previsti nella rete divisi in proporzione alle persone servite (schede attive)
  SELECT pt.id AS punto_id, pr.valore_previsto AS kg_previsti, coalesce(b.persone, 0) AS persone
  FROM solidale.punto_ritiro pt
  CROSS JOIN par p
  LEFT JOIN LATERAL (
    SELECT x.valore_previsto FROM solidale.previsione x
    WHERE x.punto_id = pt.id AND x.periodo_inizio = p.sett
      AND x.target = 'donato_kg' AND x.categoria_id IS NULL
    ORDER BY x.generata_il DESC LIMIT 1) pr ON true
  LEFT JOIN (
    SELECT punto_riferimento_id, sum(n_componenti) AS persone
    FROM solidale.beneficiario WHERE stato_scheda = 'attiva'
    GROUP BY punto_riferimento_id) b ON b.punto_riferimento_id = pt.id
), equilibrio AS (
  SELECT punto_id, kg_previsti, persone,
         CASE WHEN kg_previsti IS NOT NULL THEN
           sum(kg_previsti) OVER () * persone
             / nullif(sum(persone) FILTER (WHERE kg_previsti IS NOT NULL) OVER (), 0) END AS quota
  FROM eq
)
SELECT json_build_object(
  'punto_id', (SELECT punto FROM par),
  'settimana', (SELECT sett FROM par),
  'righe', coalesce((SELECT json_agg(json_build_object(
              'categoria_id', categoria_id, 'categoria', categoria, 'kg', round(kg, 1),
              'kg_stimato', kg_stimato, 'scadenza_piu_vicina', scadenza_piu_vicina,
              'giorni_alla_scadenza', giorni, 'urgenza', urgenza, 'richiede_frigo', richiede_frigo)
            ORDER BY giorni NULLS LAST, categoria) FROM righe), '[]'::json),
  'totali', (SELECT json_build_object(
              'kg_in_giacenza',  round(coalesce(sum(kg), 0), 1),
              'kg_urgenza_alta', round(coalesce(sum(kg) FILTER (WHERE urgenza = 'alta'), 0), 1),
              'kg_scaduti',      round(coalesce(sum(kg) FILTER (WHERE urgenza = 'scaduta'), 0), 1))
            FROM righe),
  'previsione_arrivi', (SELECT json_build_object(
              'kg_previsti', round(valore_previsto, 1),
              'intervallo_basso', round(intervallo_basso, 1), 'intervallo_alto', round(intervallo_alto, 1),
              'modello', modello, 'versione', versione,
              'persone_servite', e.persone,
              'quota_equa_kg', round(e.quota, 1),
              'copertura', round(e.kg_previsti / nullif(e.quota, 0), 2))
            FROM prev LEFT JOIN equilibrio e ON e.punto_id = (SELECT punto FROM par))
) AS risposta;
-- Il backend restituisce 404 se il punto non esiste, 400 se settimana non è un lunedì.

-- ---------------------------------------------------------------------
-- 3. GET /api/trasferimenti?punto=&settimana=
-- ---------------------------------------------------------------------
WITH par AS (
  SELECT nullif(:'punto', '') AS punto,
         coalesce(nullif(:'settimana', '')::date,
                  (SELECT max(data_rilevazione) FROM solidale.giacenza)) AS sett,
         :'ruolo'::text AS ruolo
), eq AS (
  -- quota equa: i kg previsti nella rete divisi in proporzione alle persone servite (schede attive)
  SELECT pt.id AS punto_id, pr.valore_previsto AS kg_previsti, coalesce(b.persone, 0) AS persone
  FROM solidale.punto_ritiro pt
  CROSS JOIN par p
  LEFT JOIN LATERAL (
    SELECT x.valore_previsto FROM solidale.previsione x
    WHERE x.punto_id = pt.id AND x.periodo_inizio = p.sett
      AND x.target = 'donato_kg' AND x.categoria_id IS NULL
    ORDER BY x.generata_il DESC LIMIT 1) pr ON true
  LEFT JOIN (
    SELECT punto_riferimento_id, sum(n_componenti) AS persone
    FROM solidale.beneficiario WHERE stato_scheda = 'attiva'
    GROUP BY punto_riferimento_id) b ON b.punto_riferimento_id = pt.id
), equilibrio AS (
  SELECT punto_id, kg_previsti, persone,
         CASE WHEN kg_previsti IS NOT NULL THEN
           sum(kg_previsti) OVER () * persone
             / nullif(sum(persone) FILTER (WHERE kg_previsti IS NOT NULL) OVER (), 0) END AS quota
  FROM eq
)
SELECT json_build_object(
  'settimana', (SELECT sett FROM par),
  'equilibrio_punti', coalesce((
    SELECT json_agg(json_build_object(
      'punto_id', punto_id, 'kg_previsti', round(kg_previsti, 1), 'persone_servite', persone,
      'quota_equa_kg', round(quota, 1), 'copertura', round(kg_previsti / nullif(quota, 0), 2))
      ORDER BY kg_previsti / nullif(quota, 0) NULLS LAST, punto_id)
    FROM equilibrio), '[]'::json),
  'trasferimenti', coalesce((
    SELECT json_agg(json_build_object(
      'id', t.id, 'da_punto_id', t.da_punto_id, 'a_punto_id', t.a_punto_id,
      'categoria_id', t.categoria_id, 'categoria', c.nome, 'kg', round(t.kg, 1),
      'scadenza_piu_vicina', t.scadenza_piu_vicina, 'motivo', t.motivo,
      'messaggio_volontari', t.messaggio_volontari,
      'volontari_suggeriti', coalesce((
          SELECT json_agg(json_build_object(
                   'volontario_id', v.vid,
                   'nome', CASE WHEN p.ruolo IN ('operatore','admin') THEN ar.nome_o_ragione_sociale END)
                 ORDER BY v.ord)
          FROM unnest(t.volontari_suggeriti) WITH ORDINALITY AS v(vid, ord)
          LEFT JOIN riservato.anagrafica_riservata ar ON ar.soggetto_id = v.vid), '[]'::json),
      'stato', t.stato) ORDER BY t.scadenza_piu_vicina NULLS LAST, t.kg DESC)
    FROM solidale.trasferimento_suggerito t
    JOIN solidale.categoria_prodotto c ON c.id = t.categoria_id
    JOIN par p ON t.settimana = p.sett
    WHERE p.punto IS NULL OR p.punto IN (t.da_punto_id, t.a_punto_id)), '[]'::json)
) AS risposta;

-- ---------------------------------------------------------------------
-- 4. GET /api/turni?punto=&settimana=
-- ---------------------------------------------------------------------
WITH par AS (
  SELECT nullif(:'punto', '') AS punto,
         coalesce(nullif(:'settimana', '')::date,
                  (SELECT max(data_rilevazione) FROM solidale.giacenza)) AS sett,
         :'ruolo'::text AS ruolo,
         (SELECT valore FROM solidale.parametro WHERE chiave = 'soglia_rischio_medio') AS soglia_medio,
         (SELECT valore FROM solidale.parametro WHERE chiave = 'soglia_rischio_alto')  AS soglia_alto
), turni_base AS (
  SELECT t.id, t.punto_id, t.data, t.fascia,
         to_char(t.ora_inizio, 'HH24:MI') AS ora_inizio,
         to_char(t.ora_fine, 'HH24:MI') AS ora_fine
  FROM solidale.turno t
  CROSS JOIN par p
  WHERE t.data BETWEEN p.sett AND p.sett + 6
    AND (p.punto IS NULL OR t.punto_id = p.punto)
), ass AS (
  SELECT t.id AS turno_id, a.id, a.volontario_id, a.stato, a.sostituto_id, a.ore_pianificate,
         CASE WHEN p.ruolo IN ('operatore','admin') THEN ar.nome_o_ragione_sociale END AS nome
  FROM turni_base t
  CROSS JOIN par p
  LEFT JOIN solidale.assegnazione a ON a.turno_id = t.id
  LEFT JOIN riservato.anagrafica_riservata ar ON ar.soggetto_id = a.volontario_id
), per_turno AS (
  SELECT t.id AS turno_id, t.punto_id, t.data, t.fascia, t.ora_inizio, t.ora_fine,
         rt.da_rinforzare, rt.probabilita,
         coalesce(json_agg(json_build_object(
           'assegnazione_id', a.id, 'volontario_id', a.volontario_id, 'nome', a.nome,
           'stato', a.stato, 'sostituto_id', a.sostituto_id,
           'ore_pianificate', a.ore_pianificate) ORDER BY a.id)
           FILTER (WHERE a.id IS NOT NULL), '[]'::json) AS assegnazioni
  FROM turni_base t
  LEFT JOIN solidale.rischio_turno rt ON rt.turno_id = t.id
  LEFT JOIN ass a ON a.turno_id = t.id
  GROUP BY t.id, t.punto_id, t.data, t.fascia, t.ora_inizio, t.ora_fine,
           rt.da_rinforzare, rt.probabilita
), per_punto AS (
  -- termometro sulla probabilità MEDIA dei turni del punto (v0.2.2)
  SELECT punto_id, avg(probabilita) AS probabilita_media
  FROM per_turno
  GROUP BY punto_id
)
SELECT json_build_object(
  'settimana', (SELECT sett FROM par),
  'riepilogo', json_build_object(
      'turni',         (SELECT count(*) FROM per_turno),
      'assegnazioni',  (SELECT count(*) FROM ass WHERE id IS NOT NULL),
      'punti', coalesce((SELECT json_agg(json_build_object(
        'punto_id', punto_id,
        'termometro', CASE
          WHEN probabilita_media IS NULL THEN NULL
          WHEN probabilita_media >= (SELECT soglia_alto FROM par)  THEN 'alto'
          WHEN probabilita_media >= (SELECT soglia_medio FROM par) THEN 'medio'
          ELSE 'basso'
        END,
        'probabilita_media', round(probabilita_media, 3)) ORDER BY punto_id) FROM per_punto), '[]'::json)),
  'turni', coalesce((SELECT json_agg(json_build_object(
      'turno_id', turno_id, 'punto_id', punto_id, 'data', data, 'fascia', fascia,
      'ora_inizio', ora_inizio, 'ora_fine', ora_fine,
      'da_rinforzare', da_rinforzare, 'probabilita_scoperto', probabilita,
      'assegnazioni', assegnazioni)
      ORDER BY data, fascia, punto_id)
    FROM per_turno), '[]'::json)
) AS risposta;

-- ---------------------------------------------------------------------
-- 5. GET /api/assegnazioni/{assegnazione_id}/sostituti
-- ---------------------------------------------------------------------
SELECT json_build_object(
  'assegnazione_id', a.id,
  'volontario_id', a.volontario_id,
  'turno', json_build_object('turno_id', t.id, 'punto_id', t.punto_id, 'data', t.data, 'fascia', t.fascia,
                             'ora_inizio', to_char(t.ora_inizio, 'HH24:MI'), 'ora_fine', to_char(t.ora_fine, 'HH24:MI')),
  'sostituti', coalesce((
      SELECT json_agg(json_build_object(
               'posizione', s.posizione, 'volontario_id', s.volontario_id,
               'nome', CASE WHEN :'ruolo' IN ('operatore','admin') THEN ar.nome_o_ragione_sociale END,
               'punteggio', s.punteggio, 'motivi', to_json(s.motivi)) ORDER BY s.posizione)
      FROM solidale.sostituto_suggerito s
      LEFT JOIN riservato.anagrafica_riservata ar ON ar.soggetto_id = s.volontario_id
      WHERE s.assegnazione_id = a.id), '[]'::json)
) AS risposta
FROM solidale.assegnazione a
JOIN solidale.turno t ON t.id = a.turno_id
WHERE a.id = :'assegnazione_id';
-- Nessuna riga → il backend restituisce 404.

-- ---------------------------------------------------------------------
-- 6. POST /api/assegnazioni/{assegnazione_id}/sostituzione   body: {"sostituto_id": "V024"}
--    Prima il backend controlla: assegnazione esistente (404), non già sostituita (409),
--    sostituto attivo, diverso dal titolare e non già nel turno (422).
-- ---------------------------------------------------------------------
UPDATE solidale.assegnazione
   SET stato = 'sostituito', sostituto_id = :'sostituto_id'
 WHERE id = :'assegnazione_id' AND stato <> 'sostituito'
RETURNING json_build_object('assegnazione_id', id, 'volontario_id', volontario_id, 'stato', stato,
                            'sostituto_id', sostituto_id, 'ore_pianificate', ore_pianificate) AS risposta;
-- La risposta della sostituzione contiene solo i dati dell'assegnazione, senza rischio individuale.

-- ---------------------------------------------------------------------
-- 7. GET /api/impatto?da=AAAA-MM&a=AAAA-MM&punto=
-- ---------------------------------------------------------------------
WITH par AS (
  SELECT to_date(coalesce(nullif(:'da', ''), '2025-09'), 'YYYY-MM') AS da,
         coalesce(to_date(nullif(:'a', ''), 'YYYY-MM'),
                  (SELECT max(mese) FROM solidale.v_impatto_mensile)) AS a,
         nullif(:'punto', '') AS punto,
         (SELECT valore FROM solidale.parametro WHERE chiave = 'kg_per_pasto') AS kg_per_pasto
), mesi AS (
  SELECT generate_series(da, a, interval '1 month')::date AS mese FROM par
), imp AS (
  SELECT v.mese, sum(v.kg_recuperati) AS kg_recuperati, sum(v.kg_distribuiti) AS kg_distribuiti,
         sum(v.kg_scartati) AS kg_scartati, sum(v.pasti_equivalenti) AS pasti
  FROM solidale.v_impatto_mensile v, par p
  WHERE p.punto IS NULL OR v.punto_id = p.punto
  GROUP BY v.mese
), tur AS (
  SELECT date_trunc('month', t.data)::date AS mese,
         count(*) AS assegnazioni,
         count(*) FILTER (WHERE a.stato = 'scoperto') AS scoperte,
         coalesce(sum(a.ore_effettive), 0) AS ore
  FROM solidale.assegnazione a JOIN solidale.turno t ON t.id = a.turno_id, par p
  WHERE p.punto IS NULL OR t.punto_id = p.punto
  GROUP BY 1
), serie AS (
  SELECT m.mese,
         coalesce(i.kg_recuperati, 0) AS kg_recuperati, coalesce(i.kg_distribuiti, 0) AS kg_distribuiti,
         coalesce(i.kg_scartati, 0) AS kg_scartati, coalesce(i.pasti, 0) AS pasti,
         coalesce(tu.ore, 0) AS ore, coalesce(tu.assegnazioni, 0) AS assegnazioni, coalesce(tu.scoperte, 0) AS scoperte
  FROM mesi m LEFT JOIN imp i USING (mese) LEFT JOIN tur tu USING (mese)
), ben AS (
  SELECT count(*) AS nuclei, coalesce(sum(n_componenti), 0) AS persone, coalesce(sum(n_minori), 0) AS minori
  FROM solidale.beneficiario b, par p
  WHERE b.stato_scheda = 'attiva' AND (p.punto IS NULL OR b.punto_riferimento_id = p.punto)
), vol AS (
  -- il lavoro dei volontari nel periodo
  SELECT count(DISTINCT CASE WHEN a.stato = 'sostituito' THEN a.sostituto_id ELSE a.volontario_id END)
           FILTER (WHERE a.stato IN ('coperto', 'sostituito')) AS volontari_attivi,
         count(*) FILTER (WHERE a.stato IN ('coperto', 'sostituito')) AS turni_coperti,
         coalesce(sum(a.ore_effettive), 0) AS ore,
         count(*) FILTER (WHERE a.stato = 'sostituito') AS sostituzioni
  FROM solidale.assegnazione a JOIN solidale.turno t ON t.id = a.turno_id, par p
  WHERE t.data >= p.da AND t.data < (p.a + interval '1 month')
    AND (p.punto IS NULL OR t.punto_id = p.punto)
), salva AS (
  -- effetto del Salva-scadenze: il punto filtra il punto di partenza
  SELECT count(*) AS suggeriti,
         count(*) FILTER (WHERE ts.stato = 'fatto') AS fatti,
         coalesce(sum(ts.kg) FILTER (WHERE ts.stato = 'fatto'), 0) AS kg_fatti
  FROM solidale.trasferimento_suggerito ts, par p
  WHERE ts.settimana >= p.da AND ts.settimana < (p.a + interval '1 month')
    AND (p.punto IS NULL OR ts.da_punto_id = p.punto)
), voce AS (
  SELECT m.*, to_char(m.ricevuto_il, 'YYYY-MM') AS mese
  FROM solidale.messaggio m, par p
  WHERE m.fonte IN ('recensione', 'feedback_app') AND m.autore_ruolo = 'beneficiario'
    AND m.ricevuto_il >= p.da AND m.ricevuto_il < (p.a + interval '1 month')
    AND (p.punto IS NULL OR m.punto_id = p.punto)
)
SELECT json_build_object(
  'periodo', (SELECT json_build_object('da', to_char(da, 'YYYY-MM'), 'a', to_char(a, 'YYYY-MM')) FROM par),
  'punto_id', (SELECT punto FROM par),
  'totali', (SELECT json_build_object(
      'kg_recuperati', round(sum(kg_recuperati), 1),
      'kg_distribuiti_stimati', round(sum(kg_distribuiti), 1),
      'kg_scartati', round(sum(kg_scartati), 1),
      'tasso_spreco', round(sum(kg_scartati) / nullif(sum(kg_recuperati), 0), 3),
      'pasti_equivalenti', sum(pasti)::int,
      'ore_volontariato', round(sum(ore), 1),
      'tasso_scopertura_turni', round(sum(scoperte)::numeric / nullif(sum(assegnazioni), 0), 3),
      'nuclei_attivi', (SELECT nuclei FROM ben),
      'persone_raggiunte', (SELECT persone FROM ben),
      'minori_raggiunti', (SELECT minori FROM ben)) FROM serie),
  'mensile', (SELECT json_agg(json_build_object(
      'mese', to_char(mese, 'YYYY-MM'),
      'kg_recuperati', round(kg_recuperati, 1), 'kg_distribuiti_stimati', round(kg_distribuiti, 1),
      'kg_scartati', round(kg_scartati, 1), 'pasti_equivalenti', pasti::int,
      'ore_volontariato', round(ore, 1),
      'tasso_scopertura_turni', round(scoperte::numeric / nullif(assegnazioni, 0), 3)) ORDER BY mese) FROM serie),
  'volontari', (SELECT json_build_object(
      'volontari_attivi', volontari_attivi, 'turni_coperti', turni_coperti,
      'ore_volontariato', round(ore, 1), 'sostituzioni', sostituzioni) FROM vol),
  'salva_scadenze', (SELECT json_build_object(
      'trasferimenti_suggeriti', suggeriti, 'trasferimenti_fatti', fatti, 'kg_trasferiti', round(kg_fatti, 1),
      'riduzione_spreco_stimata', (SELECT valore FROM solidale.parametro WHERE chiave = 'riduzione_spreco_stimata'))
    FROM salva),
  'voce_beneficiari', json_build_object(
      'n_messaggi', (SELECT count(*) FROM voce),
      'voto_medio', (SELECT round(avg(voto), 1) FROM voce),
      'sentiment', (SELECT json_build_object(
          'negativo', count(*) FILTER (WHERE sentiment = 'negativo'),
          'neutro',   count(*) FILTER (WHERE sentiment = 'neutro'),
          'positivo', count(*) FILTER (WHERE sentiment = 'positivo')) FROM voce),
      'citazioni', coalesce((SELECT json_agg(json_build_object(
          'mese', mese, 'punto_id', punto_id, 'voto', voto, 'testo_anonimizzato', testo_anonimizzato))
        FROM (SELECT * FROM voce WHERE sentiment = 'positivo'
              ORDER BY sentiment_punteggio DESC NULLS LAST, ricevuto_il DESC LIMIT 3) c), '[]'::json)),
  'ipotesi', json_build_object(
      'kg_per_pasto', (SELECT kg_per_pasto FROM par),
      'note', json_build_array(
        'Le distribuzioni sono stimate con il bilancio di magazzino (giacenza iniziale + donato − scartato − giacenza finale).',
        'Gli scarti sono una stima minima: alcuni punti li registrano meno degli altri.',
        'I pezzi sono convertiti in kg con un peso medio per categoria.',
        'riduzione_spreco_stimata viene dalla simulazione lug–ott 2026 del Salva-scadenze (ipotesi ottimistica), non da una misura.'))
) AS risposta;

-- ---------------------------------------------------------------------
-- 8. GET /api/messaggi?categoria=&fonte=&punto=&da=&a=&pagina=&per_pagina=
-- ---------------------------------------------------------------------
WITH par AS (
  SELECT nullif(:'categoria', '') AS categoria, nullif(:'fonte', '') AS fonte, nullif(:'punto', '') AS punto,
         nullif(:'da', '')::date AS da, nullif(:'a', '')::date AS a,
         coalesce(nullif(:'pagina', '')::int, 1) AS pagina,
         coalesce(nullif(:'per_pagina', '')::int, 20) AS per_pagina,
         :'ruolo'::text AS ruolo
), filtro AS (
  SELECT m.* FROM solidale.messaggio m, par p
  WHERE (p.fonte IS NULL OR m.fonte::text = p.fonte)
    AND (p.punto IS NULL OR m.punto_id = p.punto)
    AND (p.da IS NULL OR m.ricevuto_il >= p.da)
    AND (p.a  IS NULL OR m.ricevuto_il <  p.a + 1)
    AND (p.ruolo IN ('operatore','admin') OR m.fonte <> 'nota_operatore')
), voti AS (
  -- recensioni e feedback nel periodo e nel punto scelti (ignora categoria, fonte e pagina)
  SELECT m.* FROM solidale.messaggio m, par p
  WHERE m.fonte::text IN ('recensione', 'feedback_app')
    AND (p.da IS NULL OR m.ricevuto_il >= p.da)
    AND (p.a  IS NULL OR m.ricevuto_il <  p.a + 1)
    AND (p.punto IS NULL OR m.punto_id = p.punto)
), con_categoria AS (
  SELECT f.* FROM filtro f, par p WHERE p.categoria IS NULL OR f.categoria_predetta = p.categoria
)
SELECT json_build_object(
  'totale', (SELECT count(*) FROM con_categoria),
  'pagina', (SELECT pagina FROM par),
  'per_pagina', (SELECT per_pagina FROM par),
  'conteggi_per_categoria', coalesce((SELECT json_agg(json_build_object('categoria', categoria, 'n', n) ORDER BY n DESC)
      FROM (SELECT categoria_predetta AS categoria, count(*) AS n FROM filtro
            WHERE categoria_predetta IS NOT NULL GROUP BY 1) x), '[]'::json),   -- i non ancora classificati (es. feedback appena arrivati) non entrano nel grafico
  'soddisfazione', json_build_object(
      'voto_medio', (SELECT round(avg(voto), 1) FROM voti),
      'n_voti', (SELECT count(voto) FROM voti),
      'sentiment', (SELECT json_build_object(
          'negativo', count(*) FILTER (WHERE sentiment = 'negativo'),
          'neutro',   count(*) FILTER (WHERE sentiment = 'neutro'),
          'positivo', count(*) FILTER (WHERE sentiment = 'positivo')) FROM voti),
      'mensile', coalesce((SELECT json_agg(json_build_object('mese', mese, 'voto_medio', voto_medio, 'n_voti', n_voti) ORDER BY mese)
          FROM (SELECT to_char(ricevuto_il, 'YYYY-MM') AS mese, round(avg(voto), 1) AS voto_medio, count(voto) AS n_voti
                FROM voti GROUP BY 1) x), '[]'::json)),
  'messaggi', coalesce((SELECT json_agg(json_build_object(
      'id', id, 'fonte', fonte, 'ricevuto_il', ricevuto_il, 'autore_ruolo', autore_ruolo, 'oggetto', oggetto,
      'punto_id', punto_id, 'voto', voto,
      'testo_anonimizzato', testo_anonimizzato, 'categoria_predetta', categoria_predetta,
      'confidenza', confidenza, 'sentiment', sentiment, 'sentiment_punteggio', sentiment_punteggio,
      'entita_estratte', entita_estratte) ORDER BY ricevuto_il DESC)
    FROM (SELECT c.* FROM con_categoria c, par p
          ORDER BY c.ricevuto_il DESC LIMIT (SELECT per_pagina FROM par)
          OFFSET ((SELECT pagina FROM par) - 1) * (SELECT per_pagina FROM par)) pag), '[]'::json)
) AS risposta;
-- conteggi_per_categoria ignora il filtro categoria, così il grafico mostra sempre tutte le categorie.

-- ---------------------------------------------------------------------
-- 9. POST /api/donazioni   (in una transazione; esempio con due righe)
-- ---------------------------------------------------------------------
BEGIN;
WITH nuova AS (
  INSERT INTO solidale.donazione (data, donatore_id, punto_id, canale, stato_corrente)
  VALUES ('2026-11-19', 'D012', 'PR03', 'app', 'offerta')
  RETURNING id
), righe_in (categoria_id, prodotto, quantita, unita) AS (
  VALUES (11, 'Yogurt bianco', 40.0, 'pz'), (9, 'Insalata', 6.5, 'kg')
), righe AS (
  INSERT INTO solidale.donazione_riga (donazione_id, categoria_id, prodotto_originale, quantita, unita, kg, kg_stimato)
  SELECT n.id, r.categoria_id, r.prodotto, r.quantita, r.unita::solidale.unita_misura,
         CASE WHEN r.unita = 'kg' THEN r.quantita ELSE round(r.quantita * c.peso_medio_pz_kg, 2) END,
         r.unita = 'pz'
  FROM righe_in r CROSS JOIN nuova n JOIN solidale.categoria_prodotto c ON c.id = r.categoria_id
  RETURNING *
), storico AS (
  INSERT INTO solidale.stato_donazione (donazione_id, stato, nota)
  SELECT id, 'offerta', 'Ritiro giovedì pomeriggio' FROM nuova
)
SELECT json_build_object(
  'id', n.id, 'data', DATE '2026-11-19', 'donatore_id', 'D012', 'punto_id', 'PR03',
  'canale', 'app', 'stato_corrente', 'offerta',
  'kg_totali', (SELECT sum(kg) FROM righe),
  'righe', (SELECT json_agg(json_build_object(
      'categoria_id', r.categoria_id, 'categoria', c.nome, 'prodotto', r.prodotto_originale,
      'quantita', r.quantita, 'unita', r.unita, 'kg', r.kg, 'kg_stimato', r.kg_stimato) ORDER BY r.id)
    FROM righe r JOIN solidale.categoria_prodotto c ON c.id = r.categoria_id)
) AS risposta
FROM nuova n;
COMMIT;
-- Se una categoria ha unità pz ma peso_medio_pz_kg nullo, il backend risponde 422.

-- ---------------------------------------------------------------------
-- 10. POST /api/feedback   body: {"ruolo_autore":"beneficiario","punto_id":"PR03","voto":4,"commento":"..."}
--     Prima di salvare, il backend toglie dal commento telefoni, email e codici fiscali
--     (stesse regex dell'anonimizzazione). Il lunedì la pipeline toglie i nomi e calcola categoria e sentiment.
-- ---------------------------------------------------------------------
INSERT INTO solidale.messaggio (fonte, ricevuto_il, autore_ruolo, punto_id, voto, testo_anonimizzato)
VALUES ('feedback_app', now(), :'ruolo_autore', nullif(:'punto_feedback', ''), :'voto'::smallint, coalesce(:'commento_anonimizzato', ''))
RETURNING json_build_object('id', id, 'ricevuto_il', ricevuto_il) AS risposta;

-- ---------------------------------------------------------------------
-- 11. POST /api/giacenze
--     La chiave primaria (data_rilevazione, punto_id, categoria_id) abilita l'upsert.
--     kg_stimato è derivato dalla unità e non è una colonna della tabella.
--     Il backend verifica prima che punto e categoria esistano.
-- ---------------------------------------------------------------------
BEGIN;
INSERT INTO solidale.giacenza (
    data_rilevazione, punto_id, categoria_id, quantita, unita, kg, scadenza_piu_vicina
)
SELECT
    :'data_rilevazione'::date,
    p.id,
    c.id,
    ROUND(:'quantita'::numeric, 2),
    :'unita'::solidale.unita_misura,
    ROUND(CASE
        WHEN :'unita' = 'kg' THEN ROUND(:'quantita'::numeric, 2)
        ELSE ROUND(:'quantita'::numeric, 2) * c.peso_medio_pz_kg
    END, 2),
    nullif(:'scadenza_piu_vicina', '')::date
FROM solidale.punto_ritiro p
JOIN solidale.categoria_prodotto c ON c.id = :'categoria_id'::smallint
WHERE p.id = :'punto'
  AND :'quantita'::numeric > 0
  AND extract(isodow FROM :'data_rilevazione'::date) = 1
  AND (:'unita' = 'kg' OR c.peso_medio_pz_kg IS NOT NULL)
ON CONFLICT (data_rilevazione, punto_id, categoria_id) DO UPDATE SET
    quantita = EXCLUDED.quantita,
    unita = EXCLUDED.unita,
    kg = EXCLUDED.kg,
    scadenza_piu_vicina = EXCLUDED.scadenza_piu_vicina
RETURNING json_build_object(
    'data_rilevazione', data_rilevazione,
    'punto', punto_id,
    'categoria_id', categoria_id,
    'quantita', quantita,
    'unita', unita,
    'kg', kg,
    'kg_stimato', unita = 'pz',
    'scadenza_piu_vicina', scadenza_piu_vicina
) AS risposta;
COMMIT;

-- ---------------------------------------------------------------------
-- 12. POST /api/scarti
--     Il backend verifica prima il punto, la categoria e un operatore attivo
--     con ruolo applicativo operatore/admin; la causale è vincolata dall'ENUM.
--     La tabella usa prodotto_originale e causale_originale; non ha kg_stimato.
-- ---------------------------------------------------------------------
BEGIN;
INSERT INTO solidale.scarto (
    data, punto_id, categoria_id, prodotto_originale, quantita, unita,
    kg, causale, causale_originale, operatore_id
)
SELECT
    :'data'::date,
    p.id,
    c.id,
    trim(:'prodotto'),
    ROUND(:'quantita'::numeric, 2),
    :'unita'::solidale.unita_misura,
    ROUND(CASE
        WHEN :'unita' = 'kg' THEN ROUND(:'quantita'::numeric, 2)
        ELSE ROUND(:'quantita'::numeric, 2) * c.peso_medio_pz_kg
    END, 2),
    :'causale'::solidale.causale_scarto,
    :'causale',
    o.id
FROM solidale.punto_ritiro p
JOIN solidale.categoria_prodotto c ON c.id = :'categoria_id'::smallint
JOIN solidale.operatore o ON o.id = :'operatore'
JOIN riservato.utente u
  ON u.soggetto_id = o.id
 AND u.ruolo IN ('operatore', 'admin')
 AND u.attivo = true
WHERE p.id = :'punto'
  AND :'quantita'::numeric > 0
  AND length(trim(:'prodotto')) > 0
  AND (:'unita' = 'kg' OR c.peso_medio_pz_kg IS NOT NULL)
RETURNING json_build_object(
    'id', id,
    'data', data,
    'punto', punto_id,
    'categoria_id', categoria_id,
    'prodotto', prodotto_originale,
    'quantita', quantita,
    'unita', unita,
    'kg', kg,
    'kg_stimato', unita = 'pz',
    'causale', causale,
    'operatore', operatore_id
) AS risposta;
COMMIT;

-- =====================================================================
-- Aggiunte del contratto v0.2.3 (le tre richieste del committente)
-- Parametri dal token: :'ruolo' e :'soggetto' (soggetto_id dell'account, V.., D.. o OP..).
-- :'oggi' = data di riferimento (DATA_RIFERIMENTO del .env, altrimenti current_date).
-- =====================================================================

-- ---------------------------------------------------------------------
-- 15. GET /api/turni/{turno_id}/rinforzi        (ruoli: admin, operatore)
-- ---------------------------------------------------------------------
WITH par AS (SELECT :'turno_id'::bigint AS tid, :'ruolo'::text AS ruolo)
SELECT json_build_object(
  'turno', json_build_object('turno_id', t.id, 'punto_id', t.punto_id, 'data', t.data, 'fascia', t.fascia,
                             'ora_inizio', to_char(t.ora_inizio, 'HH24:MI'), 'ora_fine', to_char(t.ora_fine, 'HH24:MI')),
  'probabilita_scoperto', round(rt.probabilita, 3),
  'rinforzi', coalesce((
    SELECT json_agg(json_build_object(
             'posizione', r.posizione, 'volontario_id', r.volontario_id,
             'nome', CASE WHEN p.ruolo IN ('operatore','admin') THEN ar.nome_o_ragione_sociale END,
             'punteggio', round(r.punteggio, 3), 'motivi', to_json(r.motivi)) ORDER BY r.posizione)
    FROM solidale.rinforzo_suggerito r
    LEFT JOIN riservato.anagrafica_riservata ar ON ar.soggetto_id = r.volontario_id
    WHERE r.turno_id = t.id), '[]'::json)
) AS risposta
FROM solidale.turno t
JOIN par p ON t.id = p.tid
LEFT JOIN solidale.rischio_turno rt ON rt.turno_id = t.id;
-- Nessuna riga → 404.

-- ---------------------------------------------------------------------
-- 16. GET /api/miei-turni?dal=&giorni=          (ruolo: volontario)
-- ---------------------------------------------------------------------
WITH par AS (
  SELECT :'soggetto'::text AS vol,
         coalesce(nullif(:'dal', '')::date,
                  date_trunc('week', nullif(:'oggi', '')::date)::date) AS dal,
         coalesce(nullif(:'giorni', '')::int, 14) AS giorni
), periodo AS (
  SELECT vol, dal, dal + giorni - 1 AS al FROM par
), in_turno AS (
  SELECT turno_id, count(*) FILTER (WHERE stato <> 'scoperto') AS n
  FROM solidale.assegnazione GROUP BY turno_id
), miei AS (
  SELECT t.*, a.id AS assegnazione_id, a.stato
  FROM solidale.assegnazione a
  JOIN solidale.turno t ON t.id = a.turno_id
  JOIN periodo p ON a.volontario_id = p.vol AND t.data BETWEEN p.dal AND p.al
), punti_vol AS (
  SELECT punto_preferito_id AS punto_id FROM solidale.volontario v JOIN periodo p ON v.id = p.vol
  UNION
  SELECT DISTINCT t.punto_id FROM solidale.assegnazione a
  JOIN solidale.turno t ON t.id = a.turno_id JOIN periodo p ON a.volontario_id = p.vol
), serve AS (
  SELECT t.*, EXISTS (SELECT 1 FROM solidale.rinforzo_suggerito r
                      WHERE r.turno_id = t.id AND r.volontario_id = p.vol) AS consigliato
  FROM solidale.turno t
  JOIN periodo p ON t.data BETWEEN p.dal AND p.al
  LEFT JOIN solidale.rischio_turno rt ON rt.turno_id = t.id
  WHERE t.punto_id IN (SELECT punto_id FROM punti_vol WHERE punto_id IS NOT NULL)
    AND (coalesce(rt.da_rinforzare, false)
         OR EXISTS (SELECT 1 FROM solidale.assegnazione a WHERE a.turno_id = t.id AND a.stato = 'scoperto'))
    AND NOT EXISTS (SELECT 1 FROM miei m WHERE m.data = t.data AND m.fascia = t.fascia)
)
SELECT json_build_object(
  'volontario_id', p.vol,
  'punto_preferito_id', (SELECT punto_preferito_id FROM solidale.volontario WHERE id = p.vol),
  'dal', p.dal, 'al', p.al,
  'miei_turni', coalesce((SELECT json_agg(json_build_object(
      'turno_id', m.id, 'punto_id', m.punto_id, 'data', m.data, 'fascia', m.fascia,
      'ora_inizio', to_char(m.ora_inizio, 'HH24:MI'), 'ora_fine', to_char(m.ora_fine, 'HH24:MI'),
      'assegnazione_id', m.assegnazione_id, 'stato', m.stato, 'in_turno', coalesce(it.n, 0))
      ORDER BY m.data, m.fascia) FROM miei m LEFT JOIN in_turno it ON it.turno_id = m.id), '[]'::json),
  'serve_una_mano', coalesce((SELECT json_agg(json_build_object(
      'turno_id', s.id, 'punto_id', s.punto_id, 'data', s.data, 'fascia', s.fascia,
      'ora_inizio', to_char(s.ora_inizio, 'HH24:MI'), 'ora_fine', to_char(s.ora_fine, 'HH24:MI'),
      'in_turno', coalesce(it.n, 0), 'consigliato', s.consigliato)
      ORDER BY s.consigliato DESC, s.data, s.fascia) FROM serve s LEFT JOIN in_turno it ON it.turno_id = s.id), '[]'::json)
) AS risposta
FROM periodo p;

-- ---------------------------------------------------------------------
-- 17. POST /api/turni/{turno_id}/adesione        (ruolo: volontario)
--     Prima il backend controlla: turno esistente (404), volontario attivo e turno non passato
--     rispetto a :'oggi' (422). L'INSERT non scrive nulla se il volontario ha già un turno
--     nella stessa data e fascia: zero righe → 409 gia_impegnato.
-- ---------------------------------------------------------------------
WITH nuova AS (
  INSERT INTO solidale.assegnazione (turno_id, volontario_id, ore_pianificate, stato)
  SELECT t.id, :'soggetto', round(extract(epoch FROM (t.ora_fine - t.ora_inizio)) / 3600.0, 1), 'pianificato'
  FROM solidale.turno t
  WHERE t.id = :'turno_id'::bigint
    AND NOT EXISTS (SELECT 1 FROM solidale.assegnazione a2 JOIN solidale.turno t2 ON t2.id = a2.turno_id
                    WHERE a2.volontario_id = :'soggetto' AND t2.data = t.data AND t2.fascia = t.fascia)
  RETURNING *
)
SELECT json_build_object(
  'assegnazione', json_build_object('assegnazione_id', n.id, 'volontario_id', n.volontario_id, 'nome', NULL,
                                    'stato', n.stato, 'sostituto_id', NULL, 'ore_pianificate', n.ore_pianificate),
  'turno', json_build_object('turno_id', t.id, 'punto_id', t.punto_id, 'data', t.data, 'fascia', t.fascia,
                             'ora_inizio', to_char(t.ora_inizio, 'HH24:MI'), 'ora_fine', to_char(t.ora_fine, 'HH24:MI'))
) AS risposta
FROM nuova n JOIN solidale.turno t ON t.id = n.turno_id;

-- ---------------------------------------------------------------------
-- 18. POST /api/assegnazioni/{assegnazione_id}/assenza   body: {"motivo": "..."} facoltativo
--     (ruolo: volontario) Prima il backend controlla: assegnazione esistente (404), del volontario (403),
--     turno non passato rispetto a :'oggi' e stato pianificato/coperto/parziale (422).
--     Dal motivo toglie telefoni, email e codici fiscali come per il feedback. In una transazione.
-- ---------------------------------------------------------------------
BEGIN;
WITH agg AS (
  UPDATE solidale.assegnazione SET stato = 'scoperto', ore_effettive = NULL
  WHERE id = :'assegnazione_id' AND volontario_id = :'soggetto'
    AND stato IN ('pianificato', 'coperto', 'parziale')
  RETURNING *
), segn AS (
  INSERT INTO solidale.segnalazione (origine, autore_ruolo, categoria, priorita, testo_anonimizzato, punto_id, turno_id)
  SELECT 'app', 'volontario', 'turno_scoperto', 'alta', nullif(:'motivo', ''), t.punto_id, t.id
  FROM agg a JOIN solidale.turno t ON t.id = a.turno_id
  RETURNING id
)
SELECT json_build_object(
  'assegnazione', json_build_object('assegnazione_id', a.id, 'volontario_id', a.volontario_id, 'nome', NULL,
                                    'stato', a.stato, 'sostituto_id', NULL, 'ore_pianificate', a.ore_pianificate),
  'segnalazione_id', (SELECT id FROM segn)
) AS risposta
FROM agg a;
COMMIT;

-- ---------------------------------------------------------------------
-- 19. GET /api/donazioni?punto=&stato=          (ruoli: admin, operatore; donatore per le proprie)
-- ---------------------------------------------------------------------
WITH par AS (
  SELECT :'ruolo'::text AS ruolo, nullif(:'soggetto', '') AS soggetto,
         nullif(:'punto', '') AS punto, nullif(:'stato', '') AS stato
)
SELECT json_build_object('donazioni', coalesce(json_agg(json_build_object(
  'id', d.id, 'data', d.data, 'donatore_id', d.donatore_id, 'punto_id', d.punto_id,
  'canale', d.canale, 'stato_corrente', d.stato_corrente,
  'kg_totali', (SELECT round(sum(r.kg), 1) FROM solidale.donazione_riga r WHERE r.donazione_id = d.id),
  'righe', (SELECT json_agg(json_build_object(
              'categoria_id', r.categoria_id, 'categoria', c.nome, 'prodotto', r.prodotto_originale,
              'quantita', r.quantita, 'unita', r.unita, 'kg', r.kg, 'kg_stimato', r.kg_stimato) ORDER BY r.id)
            FROM solidale.donazione_riga r JOIN solidale.categoria_prodotto c ON c.id = r.categoria_id
            WHERE r.donazione_id = d.id))
  ORDER BY d.data DESC, d.id DESC), '[]'::json)) AS risposta
FROM solidale.donazione d
JOIN par p ON true
WHERE d.canale = 'app'
  AND (p.ruolo <> 'donatore' OR d.donatore_id = p.soggetto)
  AND (p.punto IS NULL OR d.punto_id = p.punto)
  AND (p.stato IS NULL OR d.stato_corrente = p.stato::solidale.stato_donazione_t);

-- ---------------------------------------------------------------------
-- 20. PATCH /api/donazioni/{donazione_id}   body: {"stato": "accettata", "nota": "..."}
--     (ruoli: admin, operatore) Prima il backend controlla: donazione esistente (404) e
--     passaggio ammesso dallo stato corrente (409). Il trigger su stato_donazione aggiorna stato_corrente.
--     Poi restituisce la donazione con la stessa forma della query 19 (filtrata per id).
-- ---------------------------------------------------------------------
INSERT INTO solidale.stato_donazione (donazione_id, stato, utente_id, nota)
VALUES (:'donazione_id', :'stato'::solidale.stato_donazione_t, nullif(:'utente_id', '')::bigint, nullif(:'nota', ''));
