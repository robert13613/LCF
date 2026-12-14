# Frontend — Buby Solidale

Questa cartella contiene il **frontend** del progetto Buby Solidale, un'applicazione React per la gestione di turni, scadenze, impatto, messaggi e moduli dei volontari.

---

## 📂 Struttura dei file e cartelle

```
frontend/
├── public/
│   ├── favicon.svg
│   ├── icons.svg
│   └── staticwebapp.config.json
├── src/
│   ├── main.jsx                  # Entry point: React + React Router + AuthProvider
│   ├── styles/
│   │   └── index.css             # Reset globale (sfondo bianco, testo nero)
│   ├── assets/
│   │   └── .gitkeep              # Placeholder per future immagini/loghi
│   ├── components/
│   │   ├── ProtectedRoute.jsx      # Componente per le route protette
│   │   └── RoleLayout.jsx          # Layout per la gestione dei ruoli
│   ├── context/
│   │   └── AuthContext.jsx         # Contesto per l'autenticazione
│   ├── pages/
│   │   ├── Login/
│   │   │   └── Login.jsx            # Pagina di login
│   │   ├── Scadenze/
│   │   │   └── Scadenze.jsx          # Pagina per la gestione delle scadenze
│   │   ├── Impatto/
│   │   │   └── Impatto.jsx            # Pagina per la visualizzazione dell'impatto
│   │   └── Home/
│   │       └── Home.jsx               # Pagina principale
│   ├── services/
│   │   ├── adminApi.js                # API per la gestione delle scadenze e impatti
│   │   └── apiClient.js              # Client per le chiamate API
│   └── styles/
│       └── index.css                 # Stili globali
├── Dockerfile
└── nginx.conf
```

---

## 🚀 Stack Tecnologico
- React
- React Router
- Axios per le chiamate API
- Context API per la gestione dello stato

---

## 🔒 Architettura di Autenticazione e Gestione Ruoli
- `AuthContext`: gestisce l'autenticazione e il token utente.
- `ProtectedRoute`: protegge le route in base ai ruoli.
- Redirect automatico per `admin` su `/scadenze` e pagina `/home` per gli altri ruoli.

---

## 📄 Dettaglio delle Pagine Implementate
- **Login** (`/`): pagina di accesso.
- **Scadenze** R1 (`/scadenze`): gestione delle scadenze.
- **Impatto** R3 (`/impatto`): visualizzazione dell'impatto.
- **Home** (`/home`): pagina principale.

### Endpoint Backend Collegati
- `/api/auth/login`
- `/api/auth/me`
- `/api/scadenze`
- `/api/trasferimenti`
- `/api/impatto`

### Regole di Layout Fluido
- Menu del ruolo in alto, righe che vanno a capo senza larghezze fisse in pixel.
- Configurazione di deploy su Azure Container Apps tramite `Dockerfile` + `nginx.conf`.

---

## 🎨 Design

- **Sfondo:** bianco (`#ffffff`)
- **Testo:** nero (`#000000`)
- **Font:** font di sistema (sans-serif)
- Grafica essenziale e minimale, pronta per essere estesa.

---

## 📄 Note

- Il deploy di produzione resta su **Azure Container Apps** tramite `Dockerfile` + `nginx.conf`.
- Nessuna credenziale `.env` viene esposta nel codice sorgente.
- La cartella `src/assets/` contiene solo un `.gitkeep` ed è pronta per future immagini.
- Il file `staticwebapp.config.json` in `public/` resta come riferimento secondario.
