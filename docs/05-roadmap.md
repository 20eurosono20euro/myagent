# Roadmap tecnica e piano di implementazione

> **Data:** 20 dicembre 2026. **Stime:** relative (XS/S/M/L/XL) e indicative in
> settimane-uomo per una squadra di 2 sviluppatori senior; non sono impegni
> contrattuali. Una stima L richiede discovery e scomposizione prima di essere
> convertita in date.

## 1. Assunzioni e metodo

- Team iniziale: 2 sviluppatori full-stack (uno con più esperienza backend/AI,
  uno con più esperienza desktop/mobile), supporto part-time di QA/sicurezza.
- Fedora è il primo target completo; Android è client.
- Si consegnano **fette verticali funzionanti**, non moduli isolati senza
  integrazione. Ogni fase ha criteri di uscita verificabili.
- Le stime includono test automatizzati e documentazione minima, non il tempo di
  revisione legale né la disponibilità di account/certificati a pagamento
  (Apple Developer, firma Windows, dominio).
- Le settimane sono ordinali di effort; la durata calendario dipende da
  parallelizzazione e revisione. Con 1 sviluppatore moltiplicare per ~1,7–2.
  Le conversioni in settimane di calendario sono extrapolazioni indicative, non
  date di consegna.
- Le funzionalità "could" non sono nel percorso critico e possono slittare senza
  bloccare l'MVP.
- La ricerca è già stata svolta (Fase 1–2); le decisioni di stack sono in
  [ADR](adr/).

## 2. Stato al 20 dicembre 2026

| Fase | Stato | Deliverable |
|---|---|---|
| 0 — Discovery e ispezione | **Completata** | analisi repository, [`apicluster-analysis.md`](research/apicluster-analysis.md) |
| 1 — Ricerca | **Completata** | [`docs/research/`](research/README.md) |
| 2 — Architettura e specifica | **Completata come documento** | [`01-requirements.md`](01-requirements.md), [`02-architecture.md`](02-architecture.md), [`03-security.md`](03-security.md), [`docs/api/contract.md`](api/contract.md), ADR |
| 3 — Design UI/UX | **Quattro schermate in anteprima onesta** | logo, token, Home/Conversazioni/Provider e chiavi/Impostazioni > Utilizzo in React con screenshot reali, de-slop e audit; A4: default vuoto, «Mostra esempi», stati vuoti e marker; collegamento backend da fare (B2/B3) |
| 4 — MVP desktop/backend | **In corso** | `myagentd` nucleo (483 test, Auto Prompting v2 con verifier indipendente C3, Plan Review, checkpoint/rewind, subagenti read-only, ask/waiting_input, streaming v1, evidenze reali, sandbox R2, http.fetch, workflow e agenti/team CRUD/validazione, modalità di permesso stile DSH con auto-review, hardening sicurezza C5, gate OpenAPI A1, backup/ripristino B-11); UI anteprima onesta con 26 test UI + 38 client API (B1); guscio Tauri 2 reale (tray/notifiche/keyring/autostart/comandi nativi) + RPM Fedora con daemon e unità `systemd --user` (C4, ADR-0024, firma e linking UI nativi ancora da fare); Android onboarding + layer Ktor (mock); collegamento UI live lato UI (B2/B3/C1/C2), firma RPM/COPR, screenshot/visual CI mancanti; B-14 (CLI status/start/stop, lock single-writer, unità hardened), SVC-06 (backup pre-migrazione), API spec'd (`/commands`, `/workspace`, `/instructions`, `/settings`), sicurezza batch 2, CI Android/Tauri/supply-chain (SBOM, license, pip-audit, azioni a SHA) e workflow di release fatti |
| 5–10 | **Pianificate** | sotto |
| 11 — Computer use desktop | **Obiettivo ultimo, post-1.0** | [DeskDive v0.2.0](research/deskdive-v0.2.0.md); bridge MCP opzionale, solo sessione locale |

Lo stato è uno snapshot: il backend continua in parallelo (prossime fette:
step-up, conversazioni/SSE, pool; poi client, Tauri, Android). La Fase 4 non è
completa finché UI e backend non sono collegati e impacchettati.

## 3. Fasi

### Fase 4 — MVP desktop e backend

**Obiettivo:** un backend reale, un desktop Fedora collegato, chat e provider con
più chiavi; un utente può usarlo ogni giorno per conversazioni e run semplici.

**Stato al 22 dicembre 2026:** `myagentd` ha scheletro, DB, vault, auth/pairing,
step-up, provider adapter, pool multi-chiave, tool/policy/approvazioni, runtime,
conversazioni/SSE, usage, Auto Prompting v2/loop annidati, Plan Review,
checkpoint/rewind del workspace, subagenti read-only v1, chiarimenti `ask`,
streaming token v1, verifier con evidenze reali, sandbox R2, tool di rete
`http.fetch`, CRUD/validazione workflow e agenti/team, hardening di sicurezza,
contratto allineato e gate OpenAPI automatico (A1), verifier indipendente
configurabile (C3), backup/ripristino (B-11) e chiusura dei residui di sicurezza
C5 (redazione centralizzata, budget/token al provider, limiti, ticket/cursore
SSE, rewind dirfd) — **483 test**. La UI ha 4 schermate in anteprima
"strumento, non vetrina" **onesta** (A4, 26 test UI): default vuoto/`Non
collegato`, «Mostra esempi» con marker unico, stati vuoti e stati
`loading/error/offline/permission` preparati, fixture generiche, target ≥40px;
il client TS generato con ApiClient/auth/stato connessione è in
`apps/desktop/src/api/` (B1, 38 test, `api:check` in CI) ma le schermate non lo
chiamano ancora. Il guscio Tauri 2 è reale (tray con stato/avvio-stop del
servizio, notifiche, autostart, keyring, comandi nativi bootstrap/step-up/
refresh; ADR-0024) e il RPM Fedora include daemon in venv per-utente + unità
`systemd --user` (verificato in container `fedora:42`; firma assente; linking
della UI ai comandi nativi in B2/F-02). L'app Android ha onboarding e layer
Ktor per health/pairing testati con mock (84 test JVM). Restano motore workflow
e runtime team (progettati), collegamento live della UI (B2/B3), B-14, firma
RPM/repo e QA/CI residui.

| Attività | Stima | Dipendenze | Uscita |
|---|---|---|---|
| Scheletro `myagentd`, configurazione, logging, errori, health | S (1 sett.) | — | servizio avviabile con test unitari |
| SQLite + Alembic + repository + migrazioni | S (1 sett.) | scheletro | test migrazione e repository |
| Auth locale, pairing con conferma, dispositivi, sessioni, rate limit, admin listener e API token | M (2,5 sett.) | DB | test auth/revoca/Host-Origin, non esposizione admin |
| Vault segreti (keyring, fallback, AES-GCM), redazione | M (1,5 sett.) | DB | test: DB senza KEK inutile; nessun segreto nei log |
| Provider adapter (OpenAI Responses/Chat, Anthropic, Gemini, OpenAI-compatible per DeepSeek/OpenRouter/Groq/Mistral, Ollama/LM Studio) | L (4–5 sett.) | contratto API/provider | test di mapping, streaming, errori, usage |
| Pool multi-chiave: priorità, quota group, lease, cooldown, budget, affinity | L (2,5 sett.) | adapter + vault | test di strategia/failover/quota; nessun retry dopo output |
| Chat, conversazioni, messaggi, SSE, export base | M (2–3 sett.) | provider + auth | E2E streaming e riapertura |
| API contract, OpenAPI, client TS generato | S (1 sett.) | definizione domini | CI openapi/client in sync |
| Desktop Tauri: shell, connessione, chat, provider/chiavi, tray, notifiche, autostart, impostazioni | L (3–4 sett.) | API + auth | RPM di sviluppo installabile; flussi E2E |
| Package Fedora RPM, unità systemd, AppImage | M (1,5 sett.) | desktop + servizio | installazione pulita e upgrade |
| Log/audit/usage basic, backup/ripristino | S (1–1,5 sett.) | DB | test audit e backup |
| Test di sicurezza Fase 4, documentazione installazione | S (1–1,5 sett.) | tutto | checklist superata |

**Stima Fase 4:** ~23–25 settimane-uomo (2 persone: ~12–13 settimane se
parallelizzate bene). **Criticità:** packaging Python e WebKitGTK da validare
subito con una POC; non aspettare la fine.

**Criterio di uscita:** criteri 1–3 e 6–7 del
[`MVP desktop`](01-requirements.md#51-mvp-desktop-fase-45),
più un run agentico minimale (Fase 5) per considerare il prodotto "usabile".
Consiglio: **non** dichiarare MVP completo senza Fase 5.

### Fase 5 — Runtime agentico

**Obiettivo:** passare da chat a un agente che pianifica, usa tool, chiede
approvazioni, si ferma e riprende.

| Attività | Stima | Uscita |
|---|---|---|
| Modello run/step/eventi, scheduler durevole, checkpoint | L (2,5 sett.) | test crash/resume |
| Tool base: fs read/write, shell, git, http, documenti, memoria, ask | L (2,5 sett.) | test permessi/path/SSRF |
| Policy engine, classi di rischio, approvazioni con hash, grant | L (2 sett.) | test bypass e prompt injection |
| Ciclo agente, planner, verifier, Auto Prompting v2, loop annidati, budget | L (4 sett.) | task reale completato con evidenze; replan tracciato |
| Plan Review, checkpoint/rewind workspace, streaming token-per-token | L (3 sett.) | piano approvato prima dell'esecuzione; rewind sicuro e onesto; delta reali su CHAT-02 |
| Memoria progetto, istruzioni `AGENTS.md`, FTS, compact | M (2 sett.) | test isolamento e cancellazione |
| Trace, audit, cost ledger, UI attività/run/approvazioni | M (2 sett.) | timeline e costo per run |
| Test sicurezza, chaos, E2E | M (1,5 sett.) | gate |

**Stima Fase 5:** ~15–17 settimane-uomo. **Criticità:** sicurezza della shell,
qualità del planner/verifier, costo dei test LLM. Usare mock e budget di test.

**Criterio di uscita:** criteri 4–5 del
[`MVP desktop`](01-requirements.md#51-mvp-desktop-fase-45); un run reale su un
repository di test produce una patch verificata, con approvazioni, costo e audit;
interruzione e ripresa senza side effect duplicati.

### Fase 6 — Plugin, skill, MCP e workflow

**Obiettivo:** ambiente estensibile e automazioni riusabili.

| Attività | Stima | Uscita |
|---|---|---|
| Client MCP dual-era, pinning tool, consenso, OAuth, processo isolato | L (3 sett.) | test modern/legacy, rug pull |
| Skill Agent Skills, loader, import Claude dry-run, AGENTS.md | M (1,5 sett.) | fixture reali importate; report compatibilità |
| Manifest plugin, permessi, digest/firma, lockfile, install/disable | L (3 sett.) | pacchetto alterato rifiutato; audit |
| Plugin host JSON-RPC, sandbox, hook bus opt-in | L (2,5 sett.) | hook malicious isolato |
| Workflow YAML, parser/schema, nodi base, engine durevole | L (3 sett.) | workflow con branch, retry, approval |
| Scheduler, trigger API, log per nodo, libreria | M (1,5 sett.) | trigger programmato testato |
| Ricerca web, RAG/knowledge base, editor/terminale, export/import e versioning | L (4 sett.) | fonti citate, embedding con consenso, editor/terminale con permessi, backup completo |
| UI Plugin & skill, Workflow, run detail | L (2,5 sett.) | schermate collegate, non finte |
| Test di sicurezza e documentazione estensioni | M (1,5 sett.) | gate |

**Stima Fase 6:** ~22–24 settimane-uomo. **Criticità:** superficie di sicurezza
plugin/MCP, compatibilità Claude (non prometterla totale), complessità
workflow. Può essere spezzata in 6a (skill/MCP/plugin) e 6b (workflow e
funzionalità avanzate).

**Criterio di uscita:** un plugin MCP locale e una skill conforme sono
installabili e usabili con permessi; un workflow YAML con approvazione viene
eseguito, interrotto e ripreso; nessun hook/plugin in-process.

### Fase 7 — Multi-agente

**Obiettivo:** team di agenti controllabili.

| Attività | Stima | Uscita |
|---|---|---|
| Profili agente, team, ruoli, template | M (1,5 sett.) | CRUD e versionamento |
| Task DAG, coordinatore, mailbox persistente, budget | L (3 sett.) | fan-out/fan-in, stop/riassegnazione |
| Esecuzione parallela, lock file, contesti separati | L (2 sett.) | test conflitti e isolamento |
| UI Agenti & team, mailbox e trace multi-agente | L (2 sett.) | schermata collegata |
| Valutazione costi/qualità, strategie review | M (1,5 sett.) | metriche per team; budget coerente |
| Sicurezza della delega e test | M (1 sett.) | nessuna escalation di permessi |

**Stima Fase 7:** ~10–12 settimane-uomo. **Criticità:** esplosione di costo e
complessità; limiti di concorrenza e budget non sono opzionali.

**Criterio di uscita:** un team Coordinatore + 2 ruoli completa un task con
task DAG, budget e risultato attribuito; stop e riassegnazione funzionano;
nessun agente vede contesti non concessi.

### Fase 8 — Android (APK) e accesso remoto

**Obiettivo:** usare lo stesso workspace da telefono in mobilità.

| Attività | Stima | Uscita |
|---|---|---|
| Tailscale Serve + ACL + documentazione; test da rete mobile | S (1 sett.) | connessione remota sicura |
| Auth pairing/QR con conferma admin e revoca lato backend | M (1 sett.) | test furto/riuso, pending senza token |
| App Compose: onboarding, connessione, diagnostica | M (1,5 sett.) | APK di sviluppo installabile |
| Chat, streaming, stop, attività/run, approvazioni | L (2,5 sett.) | flussi principali E2E |
| Keystore, token, cache, sicurezza | M (1 sett.) | ispezione storage, revoca |
| Notifiche UnifiedPush/ntfy + FCM opzionale, deep link | M (2 sett.) | notifica testata su dispositivo |
| Backend push: registrazione endpoint, dispatch wake-only, rate limit/audit | S (1 sett.) | API push testata con dispositivo reale |
| UI mobile, accessibilità, test | M (1,5 sett.) | screenshot e test TalkBack |
| Firma APK e pipeline build | S (1 sett.) | APK firmato installabile |

**Stima Fase 8:** ~12–13 settimane-uomo. **Criticità:** background Android,
notifiche, flavor di distribuzione, certificati. Non dipendere solo da FCM se si
vuole una build F-Droid.

**Criterio di uscita:** da Android su rete mobile, via tailnet: pairing, apri
conversazione, invia prompt, ferma run, approva azione; notifica di fine run;
revoca del dispositivo dal desktop.

### Fase 9 — Porting desktop multipiattaforma

**Ordine consigliato:** Ubuntu → Debian → Windows → macOS, salvo diversa
domanda degli utenti. Ubuntu/Debian condividono molto con Fedora; Windows/macOS
richiedono firma e servizi diversi.

| Attività | Stima | Uscita |
|---|---|---|
| Ubuntu/Debian DEB + Flatpak + test integrazione | M (1,5 sett.) | pacchetti installabili |
| Windows: servizio/background, installer MSI/NSIS, notifiche, firma Authenticode | L (3 sett.) | installer firmato, test upgrade/rollback |
| macOS: app bundle, LaunchAgent, Keychain, DMG, notarizzazione | L (3 sett.) | app notarizzata, test Gatekeeper |
| CI matrix multi-OS, SBOM, firme, aggiornamenti | L (2 sett.) | build ripetibili e firmate |
| Test multi-OS, documentazione installazione | M (2 sett.) | matrice testata |
| Eventuale Electron fallback se WebKitGTK non basta | M/L (2 sett.) | decisione basata su POC; non preventivato nel percorso base |

**Stima Fase 9:** ~11–13 settimane-uomo (senza fallback Electron). **Criticità:**
certificati Apple/Windows, differenze WebView, servizi OS, test hardware.

**Criterio di uscita:** per ogni OS: installazione, pairing locale, chat, run,
notifiche, autostart, aggiornamento e keyring funzionano; test automatici e
manuali documentati. Funzionalità principali equivalenti a Fedora.

### Fase 10 — Stabilizzazione e release

| Attività | Stima | Uscita |
|---|---|---|
| Test funzionali, API, multi-agente, connettività, compatibilità | L (3 sett.) | report e difetti risolti |
| Test di sicurezza e pen test esterno | M (2 sett.) | remediation |
| Performance, memoria, tempi di avvio, carico | M (1,5 sett.) | misure reali, regressioni |
| Documentazione utente, admin, contributori, API | M (2 sett.) | sito/docs completa |
| Packaging, firme, SBOM, release notes, canali | M (1,5 sett.) | release candidata |
| Release 0.1 stabile, changelog, supporto | S (1 sett.) | artefatti pubblicati |

**Stima Fase 10:** ~10–11 settimane-uomo. **Criticità:** non chiedere a QA di
scoprire alla fine problemi di sicurezza o packaging già evitabili.

### Fase 11 — Computer use desktop (obiettivo ultimo, post-1.0)

**Obiettivo:** dare a mYagent la capacità **opzionale** di osservare il desktop
fisico e usare mouse/tastiera, con HUD, takeover umano, stop immediato e conferma
locale delle azioni distruttive. Riferimento operativo:
[DeskDive v0.2.0](https://github.com/lymvista/DeskDive/tree/v0.2.0), analisi in
[`research/deskdive-v0.2.0.md`](research/deskdive-v0.2.0.md).

**Perché è l'ultimo obiettivo:** è la funzionalità con il rischio più alto
(screenshot di dati sensibili, input injection, azioni irreversibili), dipende
dal compositor/OS e richiede che auth, policy, approvazioni e multipiattaforma
siano già stabili. Non è richiesta per 0.1 o 1.0.

**Harness:** il loop decisionale, il contesto, i provider, la policy, le
approvazioni e l'audit restano di mYagent. DeskDive (se scelto) fornisce solo
cattura e attuazione come motore sostituibile, dietro i tool dell'harness.

| Attività | Stima | Uscita |
|---|---|---|
| POC bridge MCP opzionale verso DeskDive, pin di versione/commit, processo separato | L (2–3 sett.) | `desktop_observe`/`desktop_act`/`session_*` visibili come tool con policy mYagent |
| Policy R4/R5, solo sessione locale, divieto per listener operatore/Android, audit | L (3 sett.) | Nessun client remoto può iniziare o confermare azioni desktop |
| Doppio gate: policy mYagent + gate locale distruttivo; stop, takeover, envelope anti-stale | M (2 sett.) | Test di bypass superati; conferma locale non aggirabile via MCP/agente |
| UI: stato sessione, stop/ripresa, richiesta di conferma locale, log redatti | M (2 sett.) | Schermata collegata, nessuno screenshot in chiaro nei log |
| Matrice Linux X11/XWayland, limiti Wayland, test Windows/macOS | M (2–3 sett.) | Limiti dichiarati; nessun claim oltre il testato |
| Threat model, prompt injection, audit, pen test | M (2 sett.) | Report e remediation |

**Stima Fase 11:** ~11–13 settimane-uomo, da rivedere dopo il POC e con la
versione di DeskDive scelta. **Non è un impegno né una data.**

**Criterio di uscita:** un utente può abilitare esplicitamente la funzione solo
in una sessione locale; un agente può osservare e proporre azioni; le azioni
distruttive restano bloccate finché l'utente non conferma fisicamente; Stop e
takeover interrompono; Android e i client remoti non possono avviare né
influenzare la sessione; nessun provider key/screenshot segreto finisce in log
o memoria non cifrata; la matrice di supporto è pubblicata e onesta.

**Non-obiettivi della Fase 11:** uso remoto non presidiato, automazione in
background senza utente, conferma remota del gate distruttivo, controllo di
Wayland nativo dove input/HUD non sono disponibili, promessa di parità
Windows/macOS senza test reali.

### Fasi future (oltre la Fase 11)

- Multi-utente/OIDC/PostgreSQL.
- Marketplace firmato di plugin e workflow.
- Browser automation e sandbox VM.
- A2A/ACP.
- Provider/plugin dei provider.
- iOS (solo se richiesto).
- Web app opzionale (backend già API-first, ma auth/browser e CSP diversi).
- Voce bidirezionale per computer use (dopo CUSE-01..07).

## 4. Percorso critico e parallelizzazione

```mermaid
flowchart LR
  A[Fase 4: scheletro + auth + vault] --> B[Provider + pool]
  A --> C[API contract + client TS]
  B --> D[Chat + SSE]
  C --> E[Tauri shell]
  D --> E
  A --> F[Desktop shell/POC WebKitGTK]
  B --> G[Fase 5: runtime + policy]
  E --> H[Fase 5 UI run/approvazioni]
  G --> H
  H --> I[Fase 6: MCP/skill/workflow]
  H --> J[Fase 7: team]
  H --> K[Fase 8: Android]
  I --> L[Fase 9: porting]
  J --> L
  K --> L
  L --> M[Fase 10: release]
```

La **Fase 11 — Computer use desktop** è volutamente fuori da questo percorso:
parte solo dopo la 1.0 stabile e non è necessaria per il rilascio.

- **Inizio immediato, in parallelo:** POC Tauri su Fedora + misura memoria/tempo
  di build; POC Python packaging; definizione OpenAPI minima; design/implementazione
  del vault e dell'auth.
- **Non parallelizzare** modifiche allo schema del runtime o della policy senza
  un owner; il resto può procedere con mock/contract test.
- **Gate POC** prima di consolidare lo stack: WebKitGTK, RPM, avvio a freddo,
  notifiche/tray, updater firmato, sidecar/servizio, migrazione DB, pairing.

## 5. Milestone

| Milestone | Contenuto | Fase |
|---|---|---|
| M0 | Decision brief, ricerca, architettura, design system, dashboard preview | 1–3 |
| M1 | `myagentd` con auth, vault, DB, health, OpenAPI; test | 4 |
| M2 | Chat reale con almeno un provider e pool multi-chiave | 4 |
| M3 | Desktop Fedora collegato + RPM di sviluppo; chat e provider/chiavi | 4 |
| M4 | Runtime agente con tool, approvazioni, budget, ripresa | 5 |
| M5 | MCP/skill, plugin manifest, workflow engine | 6 |
| M6 | Team multi-agente | 7 |
| M7 | Android APK collegato in remoto | 8 |
| M8 | Desktop Ubuntu/Debian/Windows/macOS | 9 |
| M9 | Release stabile 0.1 | 10 |

La "prima versione utilizzabile" è M4 (backend + desktop + agente); Android e
multi-agente completano la visione ma non devono bloccare il feedback iniziale.

## 6. Strategia di test per fase

| Fase | Test obbligatori |
|---|---|
| 4 | unità, repository/migrazioni, auth, vault, provider contract, SSE, E2E chat; secret scan |
| 5 | policy/approvazioni, path traversal, shell sandbox, prompt injection, crash/resume, budget, E2E run |
| 6 | MCP legacy/modern, rug pull, manifest, digest/firma, sandbox plugin, workflow engine, import Claude |
| 7 | DAG, isolamento contesti, lock file, budget team, stop/riassegnazione |
| 8 | pairing, TLS, Keystore, Doze/notifiche, revoca, E2E Android |
| 9 | packaging, keyring per OS, notifiche/tray/autostart, updater firmato, upgrade/rollback |
| 10 | funzionali, sicurezza, performance, accessibilità, API, multi-agente, connettività |

## 7. Rischi e mitigazioni

| Rischio | Probabilità | Impatto | Mitigazione / trigger |
|---|---|---|---|
| Scope Fase 4–5 troppo ampio | Alta | Alto | Fette verticali; mock provider; non includere estensioni/team prima del runtime base |
| WebKitGTK scadente su Fedora | Media | Alto | POC subito; fallback Electron con stima dedicata; evitare API CSS esotiche |
| Packaging Python pesante/AV | Media | Medio | POC PyInstaller onedir; health check; alternativa servizio Python installato o Axum |
| Prompt injection in tool output | Alta | Alto | Policy engine, egress, approvazioni, test adversariali, triade letale |
| Costi provider imprevedibili | Media | Medio | Budget per run/team/giorno; stime visibili; mock in CI; kill switch |
| Quota condivisa non capita | Media | Medio | `quota_group`, UX chiara, dati di consumo; niente promesse di capacità |
| Android background/notifiche | Media | Medio | UnifiedPush/ntfy + FCM opzionale; test Doze; niente socket persistente obbligatorio |
| Certificati/firme non disponibili | Media | Alto | Iniziare presto la richiesta; build di sviluppo non firmate solo per test interni |
| Chiavi di firma perse | Bassa | Critico | Backup offline, doppia custodia, rotazione, runbook |
| Churn MCP/skill | Media | Medio | Dual-era, versioni pinnate, moduli isolati |
| Licenze dipendenze | Media | Medio | License scan in CI, policy ADR-0011, review nuove dipendenze |
| Multi-utente richiesto presto | Bassa | Medio | `workspace_id`/`user_id` nello schema; non implementare RBAC ora |
| Bassa adozione (prodotto troppo complesso) | Media | Alto | Onboarding, preset, modalità manuale/assistita, UX mobile, docs; misurare time-to-first-task |

## 8. Prima iterazione — scope da negoziare

Non è una data di consegna né uno sprint vincolante: è l'ordine di partenza
consigliato. Le voci vanno negoziate e scomposte dopo i POC (T-03/T-04).

1. Inizializzare Git mYagent; escludere/collegare `apicluster` come riferimento
   senza toccarne il working tree; commit iniziale.
2. Scrivere OpenAPI minimo e generare i client; definire errori e SSE.
3. Creare `services/myagentd` con health, config, SQLite/Alembic e test; provider
   fake deterministico.
4. Implementare `SecretStore` + keyring + fallback; test di cifratura.
5. Implementare auth/pairing locale e middleware; test Host/Origin/token.
6. POC Tauri su Fedora: aprire la dashboard attuale dentro il guscio, tray,
   notifica, build RPM; misurare tempo e memoria. Se WebKitGTK non regge,
   documentare e valutare Electron.
7. POC packaging Python (onedir, size, avvio) e unità systemd utente.
8. Aggiungere al frontend il client API generato e uno stato "connesso/non
   connesso"; mantenere la fixture demo solo in modalità dev.
9. Definire i test di contratto provider (streaming, tool call, errori, usage).
10. Preparare il primo task verticale: "chat con un provider reale, due chiavi,
    storico persistente" con criterio di accettazione end-to-end.

## 9. Cosa non fare

- Non iniziare tutte le piattaforme desktop insieme.
- Non implementare plugin/hook prima di un runtime agentico con policy solide.
- Non inserire un marketplace pubblico prima di firma e sandbox.
- Non pubblicare il backend su Internet per "comodità".
- Non dichiarare compatibilità Claude Code/MCP totale senza matrice e test.
- Non accumulare dipendenze "perché possono servire".
- Non simulare risultati di run o connessioni per riempire la UI.
