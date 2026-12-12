"""Test di integrazione dell'area volontario, dei rinforzi e delle donazioni (contratto v0.2.3).

Girano sul database del .env (meglio una copia locale con la migrazione v0.2.3 e i dati della demo):
creano utenti di prova con password casuali e alla fine cancellano tutto quello che hanno scritto.
Se il database non è raggiungibile o manca la migrazione, i test vengono saltati.
Da backend/:  DATA_RIFERIMENTO=2026-07-13 python -m pytest server/test_area_utenti.py -q
"""
import os
import secrets

import bcrypt
import pytest
from sqlalchemy import text

os.environ.setdefault("DATA_RIFERIMENTO", "2026-07-13")

from CollegamentoDB.collegamentoDB import db  # noqa: E402

try:
    with db.engine.connect() as c:
        c.execute(text("SELECT 1 FROM solidale.rinforzo_suggerito LIMIT 1"))
    DB_OK = True
except Exception:  # database assente o migrazione v0.2.3 non eseguita
    DB_OK = False

pytestmark = pytest.mark.skipif(not DB_OK, reason="database di prova non disponibile")

if DB_OK:
    from fastapi.testclient import TestClient
    from main import app
    client = TestClient(app)


def _sql(query, **par):
    with db.engine.begin() as c:
        return c.execute(text(query), par)


@pytest.fixture(scope="module")
def scenario():
    oggi = os.environ["DATA_RIFERIMENTO"]
    riga = _sql("""
        SELECT r.turno_id, r.volontario_id FROM solidale.rinforzo_suggerito r
        JOIN solidale.turno t ON t.id = r.turno_id
        WHERE t.data >= :oggi AND r.posizione = 1 ORDER BY t.data, t.fascia LIMIT 1""", oggi=oggi).first()
    if riga is None:
        pytest.skip("nessun turno da rinforzare dopo la data di riferimento")
    turno_passato = _sql("SELECT id FROM solidale.turno WHERE data < :oggi ORDER BY data DESC LIMIT 1",
                         oggi=oggi).scalar()
    altra_ass = _sql("""SELECT a.id FROM solidale.assegnazione a JOIN solidale.turno t ON t.id = a.turno_id
                        WHERE a.volontario_id <> :v AND t.data >= :oggi LIMIT 1""",
                     v=riga.volontario_id, oggi=oggi).scalar()
    donatore = _sql("SELECT id FROM solidale.donatore ORDER BY id LIMIT 1").scalar()
    categoria = _sql("SELECT id FROM solidale.categoria_prodotto ORDER BY id LIMIT 1").scalar()

    pw = secrets.token_urlsafe(12)
    h = bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()
    tag = secrets.token_hex(4)
    utenti = {"volontario": (f"vol-{tag}@test.local", riga.volontario_id),
              "donatore": (f"don-{tag}@test.local", donatore),
              "operatore": (f"op-{tag}@test.local", None)}
    for ruolo, (email, soggetto) in utenti.items():
        _sql("INSERT INTO riservato.utente (email, password_hash, ruolo, soggetto_id) VALUES (:e, :h, :r, :s)",
             e=email, h=h, r=ruolo, s=soggetto)
    token = {}
    for ruolo, (email, _) in utenti.items():
        r = client.post("/api/auth/login", json={"email": email, "password": pw})
        assert r.status_code == 200, r.text
        token[ruolo] = {"Authorization": f"Bearer {r.json()['access_token']}"}

    yield {"turno": riga.turno_id, "vol": riga.volontario_id, "turno_passato": turno_passato,
           "altra_ass": altra_ass, "donatore": donatore, "categoria": categoria, "h": token}

    _sql("DELETE FROM solidale.segnalazione WHERE origine = 'app' AND autore_ruolo = 'volontario' "
         "AND creata_il > now() - interval '1 hour'")
    _sql("DELETE FROM solidale.assegnazione WHERE id >= 'T50000' AND volontario_id = :v", v=riga.volontario_id)
    _sql("DELETE FROM solidale.donazione WHERE canale = 'app' AND id IN (SELECT donazione_id FROM solidale.stato_donazione "
         "WHERE utente_id IN (SELECT id FROM riservato.utente WHERE email LIKE :t))", t=f"%-{tag}@test.local")
    _sql("DELETE FROM riservato.utente WHERE email LIKE :t", t=f"%-{tag}@test.local")


def test_rinforzi_operatore_e_ruoli(scenario):
    h = scenario["h"]
    r = client.get(f"/api/turni/{scenario['turno']}/rinforzi", headers=h["operatore"])
    assert r.status_code == 200
    rinforzi = r.json()["rinforzi"]
    assert rinforzi and rinforzi[0]["volontario_id"] == scenario["vol"]
    assert [x["posizione"] for x in rinforzi] == sorted(x["posizione"] for x in rinforzi)
    assert client.get(f"/api/turni/{scenario['turno']}/rinforzi", headers=h["volontario"]).status_code == 403
    assert client.get(f"/api/turni/{scenario['turno']}/rinforzi").status_code == 401
    assert client.get("/api/turni/99999999/rinforzi", headers=h["operatore"]).status_code == 404


def test_flusso_volontario(scenario):
    h, turno = scenario["h"], scenario["turno"]
    r = client.get("/api/miei-turni", headers=h["volontario"])
    assert r.status_code == 200
    serve = {t["turno_id"]: t for t in r.json()["serve_una_mano"]}
    assert turno in serve and serve[turno]["consigliato"] is True
    assert client.get("/api/miei-turni", headers=h["operatore"]).status_code == 403

    r = client.post(f"/api/turni/{turno}/adesione", headers=h["volontario"])
    assert r.status_code == 201, r.text
    ass = r.json()["assegnazione"]
    assert ass["assegnazione_id"] >= "T50000" and ass["stato"] == "pianificato"
    assert client.post(f"/api/turni/{turno}/adesione", headers=h["volontario"]).status_code == 409

    miei = client.get("/api/miei-turni", headers=h["volontario"]).json()
    assert any(t["assegnazione_id"] == ass["assegnazione_id"] for t in miei["miei_turni"])
    assert all(t["turno_id"] != turno for t in miei["serve_una_mano"])

    r = client.post(f"/api/assegnazioni/{ass['assegnazione_id']}/assenza", headers=h["volontario"],
                    json={"motivo": "Imprevisto, chiamatemi al 333 1234567"})
    assert r.status_code == 200, r.text
    assert r.json()["assegnazione"]["stato"] == "scoperto"
    testo = _sql("SELECT testo_anonimizzato FROM solidale.segnalazione WHERE id = :i",
                 i=r.json()["segnalazione_id"]).scalar()
    assert "333" not in testo
    assert client.post(f"/api/assegnazioni/{ass['assegnazione_id']}/assenza",
                       headers=h["volontario"]).status_code == 422


def test_limiti_volontario(scenario):
    h = scenario["h"]
    if scenario["turno_passato"]:
        r = client.post(f"/api/turni/{scenario['turno_passato']}/adesione", headers=h["volontario"])
        assert r.status_code == 422 and r.json()["errore"]["codice"] == "turno_passato"
    if scenario["altra_ass"]:
        r = client.post(f"/api/assegnazioni/{scenario['altra_ass']}/assenza", headers=h["volontario"])
        assert r.status_code == 403


def test_flusso_donazione(scenario):
    h = scenario["h"]
    corpo = {"donatore_id": "D999", "punto_id": "PR02", "data": "2026-07-16", "nota": "Ritiro con il furgone",
             "righe": [{"categoria_id": scenario["categoria"], "prodotto": "Prova", "quantita": 12.5, "unita": "kg"}]}
    r = client.post("/api/donazioni", headers=h["donatore"], json=corpo)
    assert r.status_code == 201, r.text
    don = r.json()
    assert don["donatore_id"] == scenario["donatore"]          # il codice viene dal token, non dal corpo
    assert don["stato_corrente"] == "offerta" and don["kg_totali"] == 12.5
    assert client.post("/api/donazioni", headers=h["volontario"], json=corpo).status_code == 403

    mie = client.get("/api/donazioni", headers=h["donatore"]).json()["donazioni"]
    assert any(d["id"] == don["id"] for d in mie) and all(d["donatore_id"] == scenario["donatore"] for d in mie)
    offerte = client.get("/api/donazioni?stato=offerta", headers=h["operatore"]).json()["donazioni"]
    assert any(d["id"] == don["id"] for d in offerte)

    assert client.patch(f"/api/donazioni/{don['id']}", headers=h["donatore"],
                        json={"stato": "accettata"}).status_code == 403
    r = client.patch(f"/api/donazioni/{don['id']}", headers=h["operatore"], json={"stato": "accettata"})
    assert r.status_code == 200 and r.json()["stato_corrente"] == "accettata"
    r = client.patch(f"/api/donazioni/{don['id']}", headers=h["operatore"], json={"stato": "rifiutata"})
    assert r.status_code == 409


def test_equilibrio():
    from datetime import date
    from server.area_utenti import calcola_equilibrio
    sessione = db.get_session()
    try:
        righe = calcola_equilibrio(sessione, date.fromisoformat(os.environ["DATA_RIFERIMENTO"]))
    finally:
        sessione.close()
    con_prev = [r for r in righe if r["copertura"] is not None]
    if not con_prev:
        pytest.skip("nessuna previsione per la settimana di riferimento")
    coperture = [r["copertura"] for r in con_prev]
    assert coperture == sorted(coperture)
    totale_prev = sum(r["kg_previsti"] for r in con_prev)
    assert abs(sum(r["quota_equa_kg"] for r in con_prev) - totale_prev) < 1.0
