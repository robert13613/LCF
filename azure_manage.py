#!/usr/bin/env python3
"""Gestione infrastruttura Azure - Buby Solidale.

Uso:
    python azure_manage.py up   # accende/deploya l'intera infrastruttura
    python azure_manage.py down # spegne/elimina l'intera infrastruttura (chiede conferma)

Usa solo librerie standard Python: subprocess, shutil, secrets, sys, pathlib.
"""

import os
import shutil
import secrets
import sys
import subprocess
import time
from pathlib import Path


def _az_env():
    """Ritorna l'ambiente per i sottoprocessi con encoding UTF-8 (Windows cp1252-safe)."""
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env

# ---------------------------------------------------------------------------
# Nomi risorsa (obbligatori)
# ---------------------------------------------------------------------------
RG = "rg-buby-solidale-eu"
LOCATION = "germanywestcentral"
ACR = "acrbubysolidale"
ENV_NAME = "cae-buby-solidale"
BE_APP = "ca-buby-backend"
FE_APP = "ca-buby-frontend"

BE_IMAGE = f"{ACR}.azurecr.io/buby-backend:v1"
FE_IMAGE = f"{ACR}.azurecr.io/buby-frontend:v1"

# ---------------------------------------------------------------------------
# Percorsi di progetto (risolti rispetto alla posizione di questo script)
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent

BACKEND_CANDIDATES = [
    ROOT / "backend",
    ROOT / "LCF" / "backend",
]
FRONTEND_CANDIDATES = [
    ROOT / "frontend",
    ROOT / "LCF" / "frontend",
]
ENV_CANDIDATES = [
    ROOT / "backend" / "CollegamentoDB" / ".env",
    ROOT / "backend" / ".env",
    ROOT / "LCF" / "backend" / "CollegamentoDB" / ".env",
    ROOT / "LCF" / "backend" / ".env",
]


def die(msg):
    print(f"ERRORE: {msg}")
    sys.exit(1)


def find_existing(paths):
    for p in paths:
        if p.exists():
            return p
    return None


def require_az():
    az = shutil.which("az")
    if not az:
        die("L'eseguibile 'az' (Azure CLI) non e' stato trovato nel PATH. Installalo e riprova.")
    return az


def require_npm():
    npm = shutil.which("npm")
    if not npm:
        die("L'eseguibile 'npm' non e' stato trovato nel PATH. Installa Node.js e riprova.")
    return npm


def run(cmd, cwd=None, check=False, capture=False):
    """Esegue un comando esterno restituendo il CompletedProcess o stdout."""
    # Risolve il primo elemento (eseguibile) con shutil.which così su Windows
    # i percorsi .cmd / .bat (es. az.cmd) vengono trovati correttamente.
    resolved_cmd = [shutil.which(cmd[0]) or cmd[0], *cmd[1:]]
    res = subprocess.run(
        resolved_cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=str(cwd) if cwd else None,
        env=_az_env(),
        check=check,
    )
    if capture:
        return res.stdout.strip()
    if res.returncode != 0:
        if res.stdout:
            print(res.stdout, end="")
        if res.stderr:
            print(res.stderr, end="")
        die(f"Comando fallito: {' '.join(map(str, cmd))}")
    return res

def az(cmd, check=True, cwd=None):
    """Esegue un comando dell'Azure CLI."""
    res = subprocess.run(
        [require_az()] + cmd,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        cwd=str(cwd) if cwd else None,
        env=_az_env(),
    )
    if check and res.returncode != 0:
        if res.stdout:
            print(res.stdout, end="")
        if res.stderr:
            print(res.stderr, end="")
        die(f"Comando az fallito: az {' '.join(cmd)}\n{res.stderr.strip()}")
    return res


def get_containerapp_fqdn(app_name: str, retries: int = 8, delay: int = 5) -> str:
    """Recupera l'FQDN di una Container App con retry per la propagazione DNS."""
    for attempt in range(1, retries + 1):
        fqdn = run(
            [
                "az", "containerapp", "show",
                "--name", app_name,
                "--resource-group", RG,
                "--query", "properties.configuration.ingress.fqdn",
                "-o", "tsv",
            ],
            capture=True,
        )
        if fqdn and ".azurecontainerapps.io" in fqdn:
            return fqdn
        if attempt < retries:
            time.sleep(delay)
    die(f"Impossibile ottenere l'FQDN della Container App '{app_name}' dopo {retries} tentativi.")


def read_env(path):
    """Legge un file .env restituendo un dizionario (solo librerie standard)."""
    env = {}
    if not path or not path.exists():
        return env
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        env[key.strip()] = value.strip().strip('"').strip("'")
    return env


def load_db_env():
    """Legge DB_USER, DB_PASSWORD, DB_HOST, DB_PORT, DB_NAME dal .env del backend."""
    env_path = find_existing(ENV_CANDIDATES)
    if not env_path:
        die(f"File .env del database non trovato. Cercato in: {ENV_CANDIDATES}")
    env = read_env(env_path)
    required = ["DB_USER", "DB_PASSWORD", "DB_HOST", "DB_PORT", "DB_NAME"]
    missing = [k for k in required if not env.get(k)]
    if missing:
        die(f"Chiavi mancanti nel file .env ({env_path}): {', '.join(missing)}")
    return env, env_path


def resolve_backend_dir():
    d = find_existing(BACKEND_CANDIDATES)
    if not d:
        die(f"Cartella backend non trovata. Cercata in: {BACKEND_CANDIDATES}")
    return d


def resolve_frontend_dir():
    d = find_existing(FRONTEND_CANDIDATES)
    if not d:
        die(f"Cartella frontend non trovata. Cercata in: {FRONTEND_CANDIDATES}")
    return d


def check_login():
    """Verifica il login Azure con 'az account show'."""
    res = subprocess.run(
        [require_az(), "account", "show"],
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        env=_az_env(),
    )
    if res.returncode != 0:
        print("Non sei loggato in Azure ('az account show' e' fallito).")
        print("Esegui prima: az login")
        sys.exit(1)
    print("✅ Login Azure verificato.")


def cmd_up():
    npm = require_npm()
    db_env, env_path = load_db_env()
    jwt_secret = secrets.token_hex(24)

    # 1) Verifica login
    check_login()

    # 2) Resource Group e ACR
    print(f"📦 Creazione Resource Group {RG} in {LOCATION}...")
    az(["group", "create", "--name", RG, "--location", LOCATION])

    print(f"📦 Creazione Registro Container {ACR} (SKU Basic, admin abilitato)...")
    az(["acr", "create", "--resource-group", RG, "--name", ACR, "--sku", "Basic", "--admin-enabled", "true"])

    print("🔑 Recupero password ACR...")
    creds = az(["acr", "credential", "show", "--name", ACR, "--query", "passwords[0].value", "-o", "tsv"])
    acr_pass = creds.stdout.strip()
    if not acr_pass:
        die("Impossibile recuperare la password dell'ACR.")
    # acr_pass recuperata per avere le credenziali admin dell'ACR a disposizione

    backend_dir = resolve_backend_dir()

    # 3) Build immagine backend
    print("🏗️  Build immagine backend (buby-backend:v1)...")
    az(["acr", "build", "--no-logs", "--registry", ACR, "--image", "buby-backend:v1", str(backend_dir)], cwd=ROOT)

    # 4) Container Apps Environment
    print(f"☁️  Creazione Container Apps Environment {ENV_NAME}...")
    az(["containerapp", "env", "create", "--name", ENV_NAME, "--resource-group", RG, "--location", LOCATION])

    # 5) Container App backend
    print(f"🚀 Creazione Container App {BE_APP}...")
    secrets_args = [
        f"jwt-secret={jwt_secret}",
        f"db-pass={db_env['DB_PASSWORD']}",
    ]
    env_vars = [
        "JWT_SECRET=secretref:jwt-secret",
        "DB_PASSWORD=secretref:db-pass",
        f"DB_USER={db_env['DB_USER']}",
        f"DB_HOST={db_env['DB_HOST']}",
        f"DB_PORT={db_env['DB_PORT']}",
        f"DB_NAME={db_env['DB_NAME']}",
        # Demo 18/12: l'app "vive" lunedì 13/07/2026. Dopo la demo togliere la riga (o la variabile dal .env).
        f"DATA_RIFERIMENTO={db_env.get('DATA_RIFERIMENTO') or '2026-07-13'}",
    ]
    az([
        "containerapp", "create",
        "--name", BE_APP,
        "--resource-group", RG,
        "--environment", ENV_NAME,
        "--image", BE_IMAGE,
        "--registry-server", f"{ACR}.azurecr.io",
        "--registry-username", ACR,
        "--registry-password", acr_pass,
        "--target-port", "8000",
        "--ingress", "external",
        "--min-replicas", "0",
        "--max-replicas", "2",
        "--cpu", "0.5",
        "--memory", "1.0Gi",
        "--secrets",
        *secrets_args,
        "--env-vars",
        *env_vars,
    ])

    # 6) FQDN backend, frontend/.env.production, npm install + build
    print("🌐 Recupero FQDN del backend...")
    be_fqdn = get_containerapp_fqdn(BE_APP)
    be_url = f"https://{be_fqdn}"

    fe_dir = resolve_frontend_dir()
    env_prod = fe_dir / ".env.production"
    # VITE_USE_MOCK_ADMIN=false: in produzione Scadenze e Impatto devono leggere i dati veri, mai quelli finti.
    env_prod.write_text(f"VITE_API_URL={be_url}\nVITE_USE_MOCK_ADMIN=false\n", encoding="utf-8")
    print(f"📝 Scritto {env_prod} con VITE_API_URL={be_url} e VITE_USE_MOCK_ADMIN=false")

    if not (fe_dir / "node_modules").exists():
        print("📦 Eseguo npm install in frontend/...")
        run([npm, "install"], cwd=fe_dir, check=True)
    else:
        print("✅ node_modules già presente, salto npm install.")

    print("🏗️  Eseguo npm run build in frontend/...")
    run([npm, "run", "build"], cwd=fe_dir, check=True)

    # 7) Build immagine frontend
    print("🏗️  Build immagine frontend (buby-frontend:v1)...")
    az(["acr", "build", "--no-logs", "--registry", ACR, "--image", "buby-frontend:v1", str(fe_dir)], cwd=ROOT)

    # 8) Container App frontend
    print(f"🚀 Creazione Container App {FE_APP}...")
    az([
        "containerapp", "create",
        "--name", FE_APP,
        "--resource-group", RG,
        "--environment", ENV_NAME,
        "--image", FE_IMAGE,
        "--registry-server", f"{ACR}.azurecr.io",
        "--registry-username", ACR,
        "--registry-password", acr_pass,
        "--target-port", "80",
        "--ingress", "external",
        "--min-replicas", "0",
        "--max-replicas", "2",
        "--cpu", "0.25",
        "--memory", "0.5Gi",
    ])

    # 9) URL finali
    print("🌐 Recupero FQDN del frontend...")
    fe_fqdn = get_containerapp_fqdn(FE_APP)
    fe_url = f"https://{fe_fqdn}"

    print("\n==============================================")
    print("🎉 Distribuzione completata con successo!")
    print(f"Frontend:        {fe_url}")
    print(f"Backend Swagger: {be_url}/docs")
    print("==============================================\n")


def cmd_down():
    risposta = input(
        f"⚠️  Sei sicuro di voler eliminare il Resource Group '{RG}' e tutte le risorse Azure? [s/N]: "
    )
    if risposta.strip().lower() != "s":
        print("Operazione annullata dall'utente.")
        sys.exit(0)

    print(f"🗑️  Eliminazione del Resource Group {RG} e di tutte le risorse in esso contenute...")
    az(["group", "delete", "--name", RG, "--yes"])
    print("✅ Resource Group eliminato. I costi Azure sono ora azzerati.")
    print("ℹ️  Il database su Supabase rimane intatto (non e' gestito da questo script).")


def main():
    # Forza UTF-8 su stdout/stderr così le print() con emoji e barre di
    # avanzamento non crashano su terminali con codepage cp1252 (Windows).
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    if len(sys.argv) != 2 or sys.argv[1] not in ("up", "down"):
        print("Uso: python azure_manage.py [up|down]")
        sys.exit(1)
    if sys.argv[1] == "up":
        cmd_up()
    else:
        cmd_down()


if __name__ == "__main__":
    main()

