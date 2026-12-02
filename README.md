<<<<<<< HEAD
# React + Vite

This template provides a minimal setup to get React working in Vite with HMR and some Oxlint rules.

Currently, two official plugins are available:

- [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react) uses [Oxc](https://oxc.rs)
- [@vitejs/plugin-react-swc](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react-swc) uses [SWC](https://swc.rs/)

## React Compiler

The React Compiler is not enabled on this template because of its impact on dev & build performances. To add it, see [this documentation](https://react.dev/learn/react-compiler/installation).

## Expanding the Oxlint configuration

If you are developing a production application, we recommend using TypeScript with type-aware lint rules enabled. Check out the [TS template](https://github.com/vitejs/vite/tree/main/packages/create-vite/template-react-ts) for information on how to integrate TypeScript and Oxlint's TypeScript related rules in your project.
=======
# Buby Solidale

## Obiettivo
Buby Solidale è un'applicazione web sviluppata per ottimizzare la gestione della rete solidale di Buby Group. Il progetto unisce le competenze del team Data & AI (DAI) e del team Web Solutions Architecture (WSA) per raggiungere tre traguardi principali:
*   **Ridurre gli sprechi alimentari:** implementando logiche FEFO (First Expired, First Out) e modelli di previsione per redistribuire le eccedenze tra i punti di ritiro.
*   **Garantire la copertura dei turni:** identificando i turni a rischio scopertura e suggerendo i volontari più adatti per le sostituzioni.
*   **Misurare l'impatto sociale:** calcolando KPI chiari come pasti equivalenti distribuiti e kg di merce recuperata.

## Struttura del Repository
Il progetto segue un'architettura a servizi separati per facilitare lo sviluppo parallelo.

*   `/backend/` - Applicazione server e API (Python, FastAPI). Legge dal database PostgreSQL e rispetta il contratto API stabilito.
*   `/frontend/` - Interfaccia utente (Node.js/React/Vue). Contiene le schermate operative (Scadenze, Turni, Impatto, Messaggi).
*   `/pipeline/` - Script e job di data ingestion, pulizia dati, NLP e Machine Learning (Python, Prefect).
*   `/docs/` - Documentazione tecnica, contratto API e schema del database.

## Come Contribuire
1.  Crea un branch dal ramo `main` per la tua funzionalità (es. `feature/wsa-nuova-dashboard` o `feature/dai-modello-turni`).
2.  Assicurati che il codice rispetti il contratto API concordato.
3.  Apri una Pull Request descrivendo i cambiamenti effettuati.

⚠️ **REGOLA TASSATIVA SUI DATI PERSONALI (GDPR)** ⚠️
**È severamente vietato caricare dati reali, anagrafiche in chiaro, email o file forniti dal committente all'interno di questo repository.** 
*   Il codice deve operare esclusivamente su dati pseudonimizzati (schema `solidale`) o file di mock generati per lo sviluppo.
*   Qualsiasi file contenente nomi, telefoni, dati sulla salute o credenziali deve rimanere locale e non deve mai essere tracciato da Git.
>>>>>>> 51315510e65b2450dbc310340da8ee059067fd82
