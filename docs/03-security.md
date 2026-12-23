# Sicurezza e controllo dell'autonomia

> **Stato:** modello di sicurezza proposto per Fase 2; i controlli descritti sono
> requisiti di implementazione, non funzionalità già realizzate. Riferimenti:
> [architettura](02-architecture.md), [requisiti](01-requirements.md),
> [provider e credenziali](research/providers-and-credentials.md),
> [estensioni](research/extensibility-and-protocols.md).

## 1. Obiettivi e non-obiettivi

**Obiettivi**

1. Un agente autonomo non deve poter leggere, esfiltrare o modificare dati oltre
   i permessi che l'utente ha concesso a quel progetto.
2. Le API key dei provider non devono mai raggiungere client mobili/desktop,
   plugin, prompt, log o backup non cifrati.
3. Un dispositivo smarrito o revocato non deve poter accedere al workspace.
4. Il backend non deve essere raggiungibile da Internet per configurazione
   predefinita.
5. Ogni azione sensibile deve essere spiegabile: chi l'ha chiesta, con quali
   argomenti, con quale decisione e con quale risultato.
6. I contenuti di terzi (web, file, plugin, MCP, altri agenti) non devono poter
   ottenere privilegi o esfiltrare dati tramite prompt injection.

**Non-obiettivi della v1**

- Garanzia di isolamento contro un utente locale malintenzionato che controlla
  lo stesso account (un processo dello stesso utente può generalmente leggere i
  suoi file e il suo keyring sbloccato).
- Sandbox a livello di VM per ogni comando shell.
- Resistenza a un provider LLM compromesso che collabora con un attaccante:
  possiamo limitare ciò che inviamo e tracciarlo, non controllare l'inferenza.
- Sicurezza multi-tenant enterprise. Il modello dati la prepara, non la vende
  come già disponibile.

Questi limiti vanno comunicati chiaramente nella documentazione utente.

## 2. Asset e confini di fiducia

| Asset | Perché è critico | Dove vive |
|---|---|---|
| API key dei provider | Costo, accesso ai dati, reputazione | Solo backend, cifrate a riposo |
| Conversazioni, memoria, file di progetto | Privacy e proprietà intellettuale | Backend/DB |
| Credenziali dei dispositivi | Accesso al workspace | Client (Keystore/keyring), hash nel backend |
| Prompt, output, tool call, audit | Integrità, debug, responsabilità | Backend/DB |
| Esecuzione di comandi e file | Controllo del computer | Host/sandbox |
| Plugin, hook e server MCP | Codice di terzi con privilegi | Processi separati |
| Canale di rete | Intercettazione/modifica | Loopback/tailnet/TLS |
| Artefatti di build e aggiornamenti | Supply chain | CI/repository/updater |

**Confini**

1. Internet/fornitore LLM ↔ `myagentd`.
2. Dispositivo utente ↔ `myagentd` (loopback o tailnet/TLS).
3. Backend ↔ worker di tool (processo, filesystem, rete).
4. Backend ↔ plugin/MCP host (processo non fidato).
5. Modello LLM ↔ ambiente: il modello non ha accesso diretto a nulla; agisce
   solo tramite tool che passano dalla policy.
6. Contenuti esterni ↔ istruzioni del sistema: confini logici, non basta un
   delimitatore testuale.

## 3. Autenticazione, dispositivi e sessioni

### 3.1 Primo dispositivo e pairing

- **Bootstrap locale**: al primo avvio il servizio crea un segreto di bootstrap
  monouso con scadenza breve, scritto con permessi `0600` nella directory di
  runtime o nel keyring dell'utente; il desktop sullo stesso account lo usa per
  registrarsi. In assenza di keyring, il CLI stampa un codice monouso; il codice
  non viene mai scritto nei log.
- **Pairing remoto**: solo una sessione **admin locale** crea una sessione di
  pairing con codice monouso, TTL breve (es. 2 minuti) e rate limit. Il nuovo
  dispositivo inserisce il codice o scansiona un QR che contiene URL del server,
  identificativo, codice e fingerprint del certificato/chiave del server. La
  richiesta resta `pending_confirmation` finché un dispositivo admin non vede
  nome/piattaforma del nuovo dispositivo e conferma; solo allora il nuovo
  dispositivo può ottenere la propria credenziale. Rifiuto, scadenza o annullamento
  non emettono token.
- Il pairing **non** è un semplice "token condiviso": genera una credenziale
  distinta per dispositivo, revocabile singolarmente. In v1 la credenziale è un
  refresh token ad alta entropia legato al dispositivo e salvato solo nel
  keyring/Keystore; i token di accesso sono opachi, a breve scadenza (15 minuti)
  e conservati in memoria. Refresh monouso con rotazione; riuso di un refresh già
  usato revoca la famiglia di sessioni e genera un allarme audit.
- **Rate limit** su pairing, login e refresh; blocco temporaneo dopo tentativi
  falliti; audit di successi e fallimenti.
- **Pairing su tailnet**: Tailscale identifica la rete, ma l'accesso richiede
  comunque auth applicativa. Un dispositivo nella tailnet senza credenziale
  valida viene rifiutato. Le ACL Tailscale sono una seconda barriera, non
  l'unica.

**Stato implementato (aggiornato al 23 dicembre 2026, C5 + batch 2).**

> **Aggiornamento batch 2 (23/12/2026)** — residui F-05/F-10/F-15/F-16:
> - **Segreti spezzati sui delta SSE (F-05):** il motore trattiene una coda
>   limitata (lookback) prima di emettere `message.delta`, così un segreto
>   registrato o con pattern noto spezzato tra due chunk non compare in un
>   delta già emesso; concatenati, i delta coincidono col testo finale. Coda
>   rilasciata a fine stream/pausa/cancel. Test in
>   `tests/test_security_residuals_2.py` (3). Residuo: piccola latenza dei
>   delta; segreti non registrati e senza pattern noto non sono rilevabili.
> - **Pairing (F-15):** `POST /auth/pairings/{id}/cancel` accetta solo una
>   sessione admin del workspace o il richiedente con `code`+`client_nonce`
>   (non un altro dispositivo operatore dello stesso workspace); 
>   `GET /auth/pairings` è filtrato sul workspace dell'admin; l'hint di
>   `assert_admin` quando la sessione non è recente punta a
>   `myagentd admin-token` + `POST /auth/step-up` (non a `/auth/refresh`).
> - **DNS/SSRF `base_url` provider (F-16):** `validate_provider_base_url`
>   risolve DNS con timeout e rifiuta loopback/privato/link-local/metadata/
>   riservato salvo adapter locale (`ollama`/`lmstudio`/`fake`) o
>   `adapter_options.allow_private_endpoints=true`; link-local/metadata sempre
>   rifiutati; NXDOMAIN fail-open dichiarato (la connessione fallisce finché
>   non risolve); timeout DNS fail-closed. Residuo: nessun pinning DNS/TLS tra
>   validazione e connessione (stessa finestra rebinding di http.fetch).
> - **Rate limit (F-10):** token refresh e pairing_id sconosciuti non ricadono
>   più nell'unico bucket del peer: vanno in 256 shard derivati da SHA-256
>   (bucket per valore, cardinalità limitata); due token/ID sconosciuti diversi
>   non si bloccano a vicenda; lo stesso valore resta limitato. Limiter sempre
>   in memoria (azzerato al riavvio).
>
> **Aggiornamento C5 (22/12/2026)** — chiusi o ridotti i residui dichiarati:
> - **Redazione centralizzata (F-06/N-01):** `AuditRepository.append` redige da
>   sé `details` (hash calcolato sul dato redatto; fallback su un redactor di
>   processo impostato da `AuthService`/`RuntimeService`); note manuali di piano,
>   `decision_note` e `approval_view` passano dal redactor. Test in
>   `tests/test_security_residuals.py`. Residuo: righe DB legacy redatte solo in
>   lettura.
> - **Budget/token al provider (F-14):** il motore invia `max_tokens` derivato
>   dal budget residuo (inclusi figli e token stimati di stream interrotti) e da
>   `max_tokens_per_step`, con controllo post-chiamata; stream interrotti
>   registrano token stimati in `checkpoint.interrupted_usage`/
>   `step.output.estimated_usage`/audit `estimated_tokens` (nessun `UsageEvent`,
>   costo sconosciuto); `max_tokens_per_step=0` esaurisce il budget senza
>   chiamate; `max_concurrency>1` è rifiutato con `400 validation_error` (worker
>   seriale). Residui: la chiamata finale di un subagente può superare il
>   proprio residuo (il parent lo conta alla chiamata successiva); retry azzera
>   il budget per-run; l'adapter fake ignora il cap.
> - **Limiti (F-12):** `fs.read` fa `stat` e legge al massimo `max_bytes+1`;
>   `input.task` limitato a 16.000 caratteri; DNS con timeout (thread) e
>   deadline totale in `http.fetch`; `list_approvals` paga con `LIMIT
>   page_size+1` e join per progetto. Residuo: `usage_summary` aggrega ancora in
>   Python.
> - **Ticket/cursore SSE (F-13):** il ticket porta il `device_id` che lo ha
>   emesso (bucket limiter `device:{id}`), `POST /events/ticket` restituisce
>   anche `X-RateLimit-*`; il gap del cursore è calcolato sugli eventi del
>   workspace (`latest_seq(workspace_id)` + `count_after`) e non su `MAX(seq)`
>   globale. Residui: ticket in query string (EventSource) con TTL breve, bearer
>   se rubato; limiter in memoria.
> - **Rewind (F-09):** le scritture usano dirfd/`O_DIRECTORY|O_NOFOLLOW` e file
>   temporanei `O_EXCL|O_NOFOLLOW` con `os.replace` dirfd-relativo; un symlink
>   che sostituisce una directory durante il restore fa saltare il file senza
>   scrivere fuori root (test). Residuo: nessun lock di progetto (race tra
>   processi locali).
> - **Istruzioni di progetto (F-04):** `AGENTS.md`/`CLAUDE.md` sono passati al
>   modello come contenuto non fidato del repository delimitato
>   (`<project_file trust="untrusted">`), non più come system prompt; restano
>   leggibili come dati e non hanno digest/conferma di approvazione.
>
> Dettaglio e criteri in `docs/planning/03-security.md` e
> `services/myagentd/tests/test_security_residuals.py` (19 test).

- **Root di progetto (F-01):** la root deve essere una directory dedicata con
  almeno due componenti; sono rifiutate `/`, le directory di primo livello di
  sistema (`/proc`, `/sys`, `/etc`, `/usr`, `/var`, `/home`, `/tmp`, ...), la
  home dell'utente e i suoi antenati, i file e i path inesistenti; la
  validazione si ripete all'avvio del run. Con `MYAGENTD_PROJECTS_BASE`
  impostata la root deve stare strettamente dentro quella base (fail-closed se
  la base non è valida).
- **Tool filesystem e git (F-02/F-03/F-04):** `fs.read/list/write/patch` hanno
  una denylist per `.env*` (tranne `.env.example`), chiavi/certificati,
  credenziali, `.git/`, `.ssh/`, `.aws/`, `.gnupg/`; `AGENTS.md`/`CLAUDE.md`
  sono leggibili ma non scrivibili dall'agente (evita l'auto-elevazione del
  system prompt). `git.status`/`git.diff` girano con ambiente ripulito, config
  globale/system disabilitata, `core.fsmonitor=false`,
  `core.hooksPath=/dev/null`, `diff.external=`, `protocol.allow=never`,
  `--no-ext-diff --no-textconv --no-color`.
- **Redazione (F-05/F-06):** i tool result sono redatti prima del messaggio al
  modello, dello step, degli eventi, dell'audit e dei checkpoint; sono redatti
  anche contenuti/errori dei messaggi finali, verifiche, note di approvazione
  scritte dal motore e payload audit del motore. Limiti: i frammenti di un
  segreto spezzato su più delta SSE possono comparire nei delta già emessi;
  dal 22/12/2026 (C5) note manuali, `decision_note`, `approval_view` e ogni
  chiamata ad `AuditRepository` passano dal redactor (vedi aggiornamento C5
  sopra).
- **Cancel/pausa durante chiamata LLM (F-07):** lo stato del run viene
  ricontrollato dopo ogni chiamata LLM e prima di ogni tool; un cancel/pausa
  concorrente non esegue tool e non sovrascrive lo stato terminale.
- **Checkpoint (F-08/F-09):** escluse anche `.ssh/`, `.aws/`, `.gnupg/`,
  `id_rsa*`, `id_ed25519*`, `.netrc`, `.npmrc`, `.pypirc`, `.gitconfig`,
  `.git-credentials`, `credentials*`, `*.p12`, `*.pfx`, `*.kdbx`, `*.token`.
  Il rewind è rifiutato se un altro run dello stesso progetto è attivo e
  rivalida i path prima di ogni scrittura; dal 22/12/2026 (C5) le scritture
  usano dirfd/`O_NOFOLLOW` (nessuna scrittura fuori root via symlink; resta
  l'assenza di un lock di progetto tra processi locali).
- **Rate limit e API (F-10..F-16):** refresh limitato per dispositivo, pairing
  per sessione, ticket SSE legato al dispositivo (dal 22/12/2026 C5; bucket
  `device`), limite connessioni SSE,
  body limitato (`413 payload_too_large`), scope `read < write < approve`
  applicati alle route operatore. I limiter sono in memoria per processo;
  i token sconosciuti ricadono nel bucket del peer.

### 3.2 Autorizzazione

- In v1 l'utente locale è l'owner del workspace; i dispositivi hanno capacità
  limitate dal pairing (es. "può approvare", "solo lettura" in futuro).
- Ogni richiesta autenticata porta `device_id` e `session_id`; i token API per
  automazioni hanno scope espliciti e non ereditano i permessi di un dispositivo
  interattivo.
- Le azioni sensibili (cambiare provider/chiave, installare plugin, modificare
  policy, revocare dispositivi, creare token API) sono servite **solo dal
  listener admin locale**, non raggiungibile dalla tailnet né da Tailscale Serve.
  Un client remoto, anche autenticato, non può eseguirle in v1. Un token API non
  può auto-concedersi permessi né raggiungere l'admin API.
- **Multi-utente futuro**: ruoli owner/admin/operator/viewer, `workspace_id` e
  `user_id` sin dallo schema; OIDC + PKCE quando ci sarà un server condiviso.
  Non implementare RBAC finto in v1.

### 3.2.1 Due listener, due audience

| Listener | Indirizzo default | Chi lo raggiunge | Cosa serve |
|---|---|---|---|
| **Operatore** | `127.0.0.1:8765` | desktop locale; Android/desktop remoto via Tailscale Serve o reverse proxy TLS sulla tailnet | chat, conversazioni, run, approvazioni, lettura catalogo modelli/agenti, usage |
| **Admin** | `127.0.0.1:8766` o socket locale | solo processi locali sull'host (desktop admin, CLI, `myagentd`) | pairing start/confirm, dispositivi, provider/chiavi/quota group, agenti/team/workflow, plugin/MCP, policy grant, token API, backup, diagnostica, impostazioni |

- Tailscale Serve inoltra **solo** la porta operatore. L'admin listener non viene
  proxato; un dispositivo remoto non può raggiungerlo via tailnet. Se in futuro
  servirà amministrazione remota, richiederà una decisione e un meccanismo di
  step-up separato, non l'apertura silenziosa di questa porta.
- L'admin API richiede comunque una credenziale admin distinta; la separazione di
  rete è difesa in profondità, non l'unica autenticazione.
- In caso di dubbio, un endpoint admin risponde `404` sul listener operatore
  (non rivela la sua esistenza).
- La CLI locale amministra tramite socket/porta admin con permessi utente; non
  esiste un'opzione "esponi admin su 0.0.0.0".
- Le azioni admin richiedono una **sessione interattiva recente**. La freschezza
  si misura dalla prima autenticazione interattiva della famiglia di sessione
  (bootstrap, pairing/claim o `complete` senza conferma); il refresh non la
  rinnova. Scaduta, serve uno **step-up locale**: `myagentd admin-token` scrive un
  token monouso in `$XDG_RUNTIME_DIR/myagentd/admin-token.json` (0600, TTL 120 s,
  mai in argv/log), consumato da `POST /auth/step-up` sul listener admin con una
  sessione admin valida. Nessun endpoint remoto di step-up.
- L'ultimo dispositivo admin attivo non può essere revocato via API: si evita
  l'auto-lockout dal desktop; il recupero resta locale via CLI.
- **Flusso desktop locale (ADR-0022, deciso il 21/12/2026):** il guscio Tauri
  legge nativamente `bootstrap.json` e `admin-token.json` (0600 nella runtime
  dir dell'utente) e chiama l'admin listener per bootstrap e step-up; segreti e
  token di ri-autenticazione non entrano mai nella WebView. Access/refresh
  restano in memoria nel client TS finché C4 non aggiunge il keyring OS. Le
  route admin restano `404` sul listener operatore e nessuno step-up remoto
  esiste. Stato: decisione accettata; il comando nativo di step-up e il
  keyring si implementano con il guscio C4.

### 3.3 Sessione e revoca

- Revoca immediata lato server: invalidare access/refresh, cancellare i lease,
  terminare stream e notificare i dispositivi connessi.
- Rotazione delle chiavi di firma/pepper documentata; un dispositivo revocato
  non può rientrare con il vecchio refresh.
- Il logout locale cancella credenziali e cache sensibile dal client; il
  backend registra l'evento.

## 4. Accesso remoto

- **Default**: bind solo su `127.0.0.1` (e opzionalmente loopback IPv6). Il
  servizio rifiuta di partire su `0.0.0.0`/`::` senza flag esplicito, TLS e
  avviso ripetuto.
- **Percorso raccomandato**: **Tailscale** sulla macchina server e sui client.
  `tailscale serve` espone HTTPS solo sulla tailnet e fa da reverse proxy verso
  il solo listener operatore su `127.0.0.1:8765`; **non usare Funnel**, non
  esporre la porta admin e non aprire porte sul router. La tailnet cifra il
  trasporto (WireGuard), Serve fornisce TLS valido; l'app applica comunque auth,
  pairing e rate limit.
- **Host allowlist**: il backend accetta di default solo `localhost`,
  `127.0.0.1` e `[::1]` come `Host`. Con Tailscale Serve va configurato
  esplicitamente il nome tailnet (es. `<host>.ts.net`) in
  `MYAGENTD_TRUSTED_HOSTS`; non usare wildcard ampie come `*.ts.net` come
  default. La guida R-01 deve mostrare la configurazione esatta.
- **ACL minime**: tag `tag:myagent-server` e `tag:myagent-client`; consentire
  solo la porta HTTPS del server verso il server, negare il resto. Il default
  Tailscale può essere permissivo: la guida deve fornire una policy esplicita.
- **Alternativa self-hosted**: Headscale come control plane; WireGuard puro con
  reverse proxy (Caddy/Traefik) legato all'indirizzo della VPN e TLS. Stessi
  controlli applicativi.
- **Cloudflare Tunnel**: non consigliato per il backend completo; se usato,
  solo dietro Cloudflare Access e con auth applicativa, mai come esposizione
  pubblica implicita.
- **Desktop local**: HTTP su loopback è accettato solo con auth e validazione
  Host/Origin. Per un hardening futuro si può passare a un socket locale o TLS
  locale con certificato dell'istanza. Android non si collega mai in HTTP in
  chiaro: solo HTTPS (tailnet o reverse proxy).
- **Diagnostica**: errori distinti per rete, TLS, auth, versione e pairing;
  nessun messaggio che suggerisca di "disattivare l'auth" per risolvere.

## 5. Gestione dei segreti

### 5.1 Vault

- **KEK** (key encryption key) nel keyring del sistema operativo: Secret
  Service/KWallet su Linux, Credential Manager su Windows, Keychain su macOS.
  Su server headless senza keyring: passphrase fornita all'avvio (Argon2id) o
  credenziale systemd cifrata; il servizio non parte con i segreti in chiaro.
- **DEK** casuale per segreto, cifrato con KEK; ciphertext AES-256-GCM in tabella
  separata con nonce univoco e AAD (`workspace_id`, `provider_id`,
  `credential_id`, versione). Rotazione: nuovo DEK + re-wrap; la vecchia versione
  resta decifrabile finché la rotazione è completa.
- **Fallback esplicito**: se il keyring non è disponibile, il servizio entra in
  modalità "segreti bloccati" e chiede sblocco; non scrive in chiaro su disco e
  non restituisce chiavi. Un fallback a file cifrato con chiave in chiaro
  accanto sarebbe una sicurezza finta e non è ammesso.
- **Permessi**: directory `0700`, file `0600`, backup cifrati; nessun segreto in
  variabili d'ambiente leggibili da altri processi se evitabile (systemd
  credentials o file con permessi ristretti). Docker futuro: secret mount, non
  `-e API_KEY=...`.
- **Accesso**: solo il componente che deve chiamare il provider riceve il
  segreto, per il tempo minimo. La UI riceve metadati mascherati (prefisso/suffisso
  e fingerprint). Non esiste un endpoint "get raw key".
- **Rotazione/eliminazione**: cancellazione del ciphertext + invalidazione delle
  cache; la chiave non compare nei log di audit. La rotazione è un'operazione
  esplicita e atomica, con verifica di una chiamata minima prima di dismettere la
  vecchia chiave.
- **Memoria**: Python non garantisce zeroizzazione perfetta; evitiamo copie
  inutili, disabilitiamo dump/core dove possibile, redigiamo eccezioni e log.
  Il limite va dichiarato.

### 5.2 Provider key e client

- Desktop e Android non ricevono **mai** una provider key. Il backend fa le
  chiamate ai provider; il client vede solo lo stato aggregato e il saldo.
- Mobile conserva solo la credenziale di sessione del backend, nel Keystore;
  desktop nel keyring. La cache locale non contiene segreti provider.
- Un plugin non riceve il vault: se deve effettuare una chiamata autenticata,
  usa un broker interno con scope e host in allowlist. Non può cambiare `base_url`
  del provider né leggere il keyring.
- I segreti non sono inclusi in prompt, tool result, eventi SSE, export non
  cifrati o messaggi di errore. La redazione è una **allowlist** di campi noti,
  non una blacklist di pattern.

## 6. Controllo dell'autonomia

### 6.1 Classi di rischio e decisione

| Classe | Esempi | Default |
|---|---|---|
| `R0 read` | leggere file nel workspace, list, search | consentito in tutti i profili |
| `R1 local_write` | patch file, creare artefatti nel progetto | allow in Assistita/Autonoma entro lo scope del progetto; ask in Manuale |
| `R2 execute` | shell, test, build, git locale | ask in Manuale/Assistita; allow in Autonoma solo se comando in allowlist e sandbox attiva |
| `R3 network` | HTTP fetch, ricerca web, API esterna | allow in Assistita/Autonoma solo verso domini in allowlist; altrimenti ask; ask in Manuale |
| `R4 sensitive` | segreti, file fuori progetto, credenziali, PII | ask/deny; mai auto-approvazione |
| `R5 destructive` | cancellazioni, reset/force-push, invio email, pagamenti | ask rafforzato, ogni volta; niente "sempre" |
| `R6 system` | installazione plugin, modifica policy, nuova chiave, cambio provider | solo listener admin locale + credenziale admin, audit |

La policy engine valuta la richiesta **prima** dell'esecuzione. Un tool può
dichiarare una classe, ma la dichiarazione di un plugin non è fidata: la classe
effettiva viene determinata dal runtime/registry e limitata dal manifest.

### 6.2 Approvazioni

- Una richiesta di approvazione contiene: tool, azione, argomenti **canonicalizzati**,
  hash SHA-256, classe di rischio, progetto, agente, motivo, effetto previsto,
  scadenza. La UI mostra il comando o il diff esatto, non una descrizione
  addolcita.
- L'approvazione è legata all'hash: se gli argomenti cambiano, l'approvazione
  non vale più. L'approvazione ha un TTL (es. 10 minuti) e non è riutilizzabile
  per un'altra azione.
- "Consenti per questo progetto" è un grant esplicito, con scope, classe e
  scadenza, mostrato nelle impostazioni e revocabile. Per R5/R6 non è concesso
  in modo permanente. In v1 **non** esistono grant persistenti implementati:
  solo approvazioni one-shot.
- `Approval` ha `source` (`policy`/`auto_review`) e `review`
  (`{risk, decision, reason?}`); il motivo del revisore è visibile a
  utente/audit/eventi ma non nel tool result del modello principale.
- Un plugin o un hook può proporre una richiesta, non decidere. Il revisore di
  `auto-review` non crea né approva `Approval` e non auto-approva `high` o
  R4–R6: può consentire solo R1–R3 `low`/`medium` (per `medium` serve
  autorizzazione utente esplicita). Un deny crea un'`Approval`
  (`source=auto_review`) decisa dall'utente; output invalido, errore o timeout
  sono fail-closed (nessuna esecuzione/`Approval`, `auto_review_failed`,
  evento/audit `auto_review.failed`).
- Se l'utente non risponde entro il TTL, l'azione viene negata (fail-closed) e il
  run si mette in pausa con stato esplicito.

### 6.3 Modalità

- **Modalità di permesso (implementate).** `permission_mode` del run: `read-only`, `workspace-write` (default), `danger-full-access`, `auto-review`; `custom` derivato per i legacy (`autonomy` manual/autonomous). Matrice R0–R6 in [`api/contract.md`](api/contract.md) §7.5: `read-only` = `bwrap` con root e `/tmp` in sola lettura, R1/R4–R6 deny, R2 ask solo con sandbox (altrimenti deny); `workspace-write` = matrice Assistita con `bwrap` se disponibile; `danger-full-access` = nessuna sandbox, approval `never` (ask→deny `policy_denied`, nessun `Approval`), R0–R3 allow (R3 senza allowlist ma anti-SSRF), R4–R6 deny; `auto-review` = nessuna sandbox, approval `ask`, R0 allow, R1–R3 mediati dal revisore, R4/R5 ask umano, R6 deny. Subagenti non ereditano (legacy, soli R0).
- **Auto review.** Revisore = stesso provider/credenziale/modello del run senza tool; input minimo (task utente, istruzioni progetto come vincolo, ultime ~10 tool call senza output, tool pendente con argomenti redatti/troncati; esclusi testo assistente, output tool, file/web); prompt fisso low/medium/high, JSON stretto, parse severo; costo in budget/usage, non in `iterations`/`llm_calls` (`counters.auto_reviews`); eventi/audit `auto_review.decided`/`auto_review.failed`.
- **Limiti dichiarati.** Revisore probabilistico e stesso modello (nessuna indipendenza); R0 esente da review (deviazione da DSH); nessuna sandbox in `danger-full-access`/`auto-review`; `read-only` richiede `bwrap` (se manca R2 è deny); niente grant persistenti né `never` con `auto-review`; in `workspace-write` senza sandbox un comando approvato gira senza `bwrap` (fallback legacy dietro approvazione).
- **Manuale**: solo R0 automatico; ogni scrittura/esecuzione/rete richiede
  approvazione.
- **Assistita**: R0 e R1 entro scope automatici; R3 solo verso domini in
  allowlist; R2, R4/R5 e R6 secondo grant/approvazione/policy.
- **Autonoma**: R0, R1 e R2 (allowlist+sandbox) automatici; R3 solo allowlist;
  R4/R5/R6 sempre soggetti a policy/approvazione.
- La modalità **non** è un prompt e non può essere cambiata dall'agente. Un
  cambio richiesto dal modello è una proposta che l'utente deve accettare.
- `autonomy` resta supportata e invariata quando `permission_mode` non è
  inviato; con entrambi i campi solo `(workspace-write, assisted)` è accettato,
  altrimenti 400 `validation_error`. `permission_mode` è in audit
  `run.created`/`run.started`.
- Il budget è un controllo di sicurezza economica: massimo iterazioni, tempo,
  token, costo, token per step e chiamate tool; esaurito il budget il run si
  ferma con report. Le richieste concorrenti prenotano il budget in modo
  transazionale.

## 7. Prompt injection e provenienza

### 7.1 Modello di fiducia

Ogni contenuto porta una provenienza: `user`, `system_policy`, `project_instructions`,
`tool_output`, `web`, `plugin`, `mcp`, `agent`, `memory`. Non tutti diventano
istruzioni: il sistema distingue contenuto e istruzione. I messaggi del modello
sono output; le azioni che propone passano sempre dalla policy.

**Difese a strati**

1. Istruzioni di sistema che dichiarano esplicitamente che output di tool, web,
   file, plugin e altri agenti sono dati non fidati.
2. Delimitazione e metadati di provenienza nel contesto; niente concatenazione
   ingenua di contenuti esterni.
3. Policy engine e approvazioni: anche se il modello fosse convinto, un tool
   R2+ non parte senza permesso.
4. Egress control: domini allowlist, blocco IP privati/metadata, nessun invio di
   segreti via HTTP; recording delle destinazioni.
5. **Regola della triade letale** (mitigazione, non garanzia formale): se uno
   step ha incorporato contenuto non fidato, l'accesso a dati privati e l'uscita
   di rete verso nuove destinazioni non sono automatici nella stessa catena;
   serve approvazione esplicita. Il runtime marca i run "tainted" in modo
   conservativo.
6. Nessuna esecuzione automatica di comandi suggeriti da una pagina o da un
   file; "apri questo link" non diventa una chiamata di rete se il dominio non è
   in allowlist.
7. Sanitizzazione dell'output nell'UI (Markdown/HTML) per bloccare XSS; il
   contenuto non fidato non viene mai renderizzato come HTML attivo.

**Limite**: nessuna difesa basata solo sul prompt è sufficiente. Un modello può
sbagliare o essere ingannato; la sicurezza si gioca su permessi, rete e
isolamento.

**Auto review e provenienza (implementato).** Il revisore non vede testo dell'assistente, output dei tool, contenuti di file o web; il task utente è `user-instruction`, le istruzioni progetto solo `constraint`, tool call e argomenti redatti/troncati sono `fact`. Nessun contenuto di progetto, file, web o tool può autorizzare un'azione; il revisore non può declassare un rischio né autorizzare `high`; output JSON stretto, parse severo, fail-closed su output invalido/errore/timeout; il motivo non entra nel contesto del modello principale. Resta un classificatore probabilistico dello stesso modello, con R0 esente: non è una barriera indipendente, ma un livello sopra policy, approvazioni e audit.

### 7.2 Memoria

- Il contenuto non fidato non scrive automaticamente memoria durevole. Un
  "fatto" appreso da web/tool richiede provenienza, scope e conferma (o una
  verifica indipendente).
- Le memorie sono ispezionabili ed eliminabili; un contenuto corrotto deve
  poter essere rimosso da indice/FTS/embedding.
- Il progetto A non vede la memoria del progetto B; un agente non vede quella di
  un altro agente salvo condivisione esplicita.

## 8. Sicurezza dei tool

### 8.1 Filesystem

- Root di progetto esplicita; il tool risolve il path reale e verifica che sia
  dentro una root consentita; symlink e junction vengono risolti prima del
  controllo (niente "path traversal" mascherato).
- Regole allow/deny per path; file di configurazione e `.git` protetti; scritture
  fuori progetto solo con grant esplicito.
- Su Windows: normalizzazione case, path lunghi, device path e UNC; su macOS:
  case-insensitive e resource fork. Test per OS.
- Limiti di dimensione, rate e output; contenuto binario non inviato al modello
  se non richiesto e possibile.
- Nessun accesso a `/proc`, `/sys`, chiavi SSH, `/etc/shadow`, credenziali di
  sistema, directory di altri utenti; se un tool li richiede è R4.

### 8.2 Shell e processi

- Argv esplicito senza shell di default; `sh -c`/`cmd /c` solo per comandi noti
  e con risk class superiore.
- Allowlist di comandi e argomenti per l'esecuzione automatica; niente sudo,
  niente `curl | sh`, niente download+execute senza approvazione.
- `cwd` nel progetto, ambiente sanificato (niente provider key in env),
  timeout, output limitato, terminazione del process tree, niente processi
  orfani.
- Sandbox: Linux `bubblewrap`/namespace dove disponibile; Windows Job Objects e
  AppContainer; macOS profilo sandbox/seatbelt o VM in Fase 6. Se la sandbox non
  è disponibile, il tool non è automatico (fallback fail-safe).
- Rete dei processi: negata di default, consentita per dominio/porta con grant.
  Esecuzione codice arbitraria in sandbox con limiti CPU/memoria/disco.
- Login shell e profili utente non vengono caricati se non esplicitamente
  richiesti; variabili come `GIT_*` e token non sono passate se non necessarie.

Stato Fase 5 (implementato, Linux): `shell.exec` in autonomia Autonoma è
automatico solo con `bubblewrap` disponibile e comando nell'allowlist esplicita;
altrimenti resta `ask`. La sandbox monta il sistema in sola lettura, la root del
progetto in scrittura, `/tmp` tmpfs, senza rete e senza home utente; `HOME` è la
root e l'ambiente è minimale. Limiti dichiarati: niente Windows/macOS, niente
garanzia VM, eseguibili fuori dalle directory di sistema non sono visibili, il
match dell'allowlist è sul nome di `argv[0]` e non interpreta la shell. Un
comando approvato viene eseguito in sandbox se disponibile; se la sandbox non è
disponibile, l'esecuzione automatica è negata. Il test di sandbox reale viene
eseguito dove `bwrap` è utilizzabile e saltato altrimenti.

Stato Fase 5 (implementato): il tool `http.fetch` (R3) esegue solo GET/HEAD,
non invia header/cookie/credenziali, non segue redirect, valida l'URL contro
SSRF risolvendo il DNS e verificando tutti gli indirizzi (metadata/link-local/
CGNAT/riservati sempre rifiutati; loopback/privati solo con allowlist esplicita
o approvazione manuale legata all'hash), usa https per gli host non in
allowlist. La allowlist è `MYAGENTD_HTTP_ALLOWLIST`; l'auto-allow R3 vale solo
in Assistita/Autonoma e solo verso host in allowlist; in Manuale è sempre `ask`.
Il contenuto è non fidato e non entra in audit/log (solo host, status e byte;
l'anteprima dell'URL omette la query). Limite: tra risoluzione DNS e connessione
resta una finestra di rebinding, senza pinning TLS in v1.

### 8.3 Rete in uscita

- Allowlist di domini; blocco di IP privati/link-local/metadata e redirect verso
  destinazioni non consentite; DNS pinning per evitare rebinding.
- Timeout, limite di byte, content-type e scansione di contenuti attivi; niente
  HTML/JS eseguito dal backend.
- Proxy di egress per provider (dove supportato) configurato come segreto;
  nessuna credenziale del proxy nei log.
- Web fetch non è un canale per exfiltrare chiavi: il tool non ha accesso ai
  segreti e l'URL viene validato; anche un prompt compromesso non può usare un
  key come parametro.

### 8.4 Browser automation e code execution

- Profilo browser separato, effimero, senza cookie personali; allowlist di
  domini; screenshot come artefatti.
- Azioni su siti esterni (click che invia, acquisti, login) sono R5 e richiedono
  approvazione specifica.
- Code execution in container/VM effimera con rete spenta; output e artefatti
  riportati nel workspace. Non usare la macchina dell'utente come sandbox
  implicita.

## 9. Plugin, MCP e skill

- **MCP**: consenso esplicito per server e per tool; definizioni pinnate (hash) e
  ri-consenso al cambiamento; niente fiducia nelle annotazioni del server;
  timeout, kill, limiti output; OAuth e token gestiti dal backend per server;
  processo isolato; nessun bridge localhost senza auth.
- **Plugin**: manifest come unico confine di fiducia, permessi default-deny,
  digest/firma, runtime separato, niente codice in-process nel MVP; un update
  che aumenta i permessi richiede nuovo consenso. Log delle operazioni e audit.
- **Skill**: sono istruzioni/conoscenza, non privilegi; possono essere caricate
  senza eseguire script. Script e binari inclusi richiedono approvazione e
  sandbox. L'import da Claude Code è dry-run e mostra cosa non è supportato;
  hook e binari esclusi di default.
- **Hook**: opt-in, eventi mappati, sandbox, timeout, niente auto-approvazione
  (`PermissionRequest` non può concedere permessi), fail-closed, audit. Non
  eseguire hook al primo avvio.
- **Marketplace**: indice firmato, nessun auto-update silenzioso, revoca e
  advisory; un pacchetto non firmato non è installabile come "verified".

## 10. API e applicazione

- **Trasporto**: TLS su qualunque rete non loopback. HTTPS obbligatorio per
  Android. Loopback HTTP solo con auth e controlli Host/Origin.
- **Host/Origin/CORS**: allowlist di Host; l'API non usa cookie di sessione, ma
  richiede Origin consentita per client browser di sviluppo; rifiuto di richieste
  cross-origin con credenziali. Tauri usa origini proprie e capability minime.
- **Header**: CSP restrittiva nella UI (niente `unsafe-eval`; script self),
  `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`; HSTS gestito
  dal reverse proxy TLS.
- **Input**: Pydantic/JSON Schema, limiti di dimensione, paginazione, timeout;
  nessun path remoto arbitrario; upload in area quarantena, MIME sniffing e
  limiti; nomi file sanificati; niente esecuzione automatica.
- **SSE/WebSocket**: auth, Origin, rate limit, timeout di inattività, limite
  eventi al client; niente dati di altri workspace. `Last-Event-ID` deve essere
  validato per workspace.
- **Errori**: Problem Details; stack trace solo nei log redatti, non nella
  risposta. Nessun segreto, path host o dettaglio provider in eccesso.
- **SSRF**: endpoint provider e tool web passano da validazione URL (schema,
  host, IP, redirect); provider locali solo su loopback/link esplicito; niente
  `file://`, metadata cloud o reti private di default.
- **Rate limit**: auth, pairing, upload, avvio run, SSE, tool web; protezione
  contro abuso di costo (budget) e brute force.
- **Admin API**: separata per audience e servita su un listener locale non
  proxato dalla tailnet; non è raggiungibile da token API o client remoti in v1.
  Le modifiche di policy/provider richiedono una credenziale admin locale.

## 11. Desktop e Android

### Desktop (Tauri)

- Capacità Tauri minime: finestra, notifiche, autostart, updater, dialoghi file,
  deep link (validato), single-instance. **Nessun** plugin shell/process
  general-purpose esposto alla UI; nessun accesso filesystem arbitrario dal
  renderer.
- CSP stretta, niente contenuto remoto non fidato nella WebView, isolamento
  attivo se compatibile; link esterni aperti solo con allowlist/opener.
- Il renderer non contiene segreti; il token di sessione è nel keyring OS tramite
  comando Rust ristretto e non è leggibile da JavaScript oltre il necessario.
- Tray/notifiche non mostrano contenuti sensibili se non richiesto; le
  notifiche di approvazione mostrano solo il necessario e aprono la schermata
  autenticata.
- Aggiornamenti firmati; verifica versione/changelog; rifiuto di downgrade non
  firmati.

### Android

- Keystore per credenziale di sessione; niente provider key. Cache locale
  cifrata con chiave nel Keystore dove possibile; database dell'app non
  esportabile (`allowBackup=false` per dati sensibili o backup controllato).
- Network security config solo HTTPS, certificate validation standard; nessun
  bypass per debug in release.
- Notifiche push senza contenuto sensibile di default; deep link validati;
  intent espliciti.
- Permessi Android minimi (notifiche, rete); niente storage/contatti/
  posizione se non richiesti. Background limitato a streaming attivo/
  notifiche; rispettare Doze e le policy Play/F-Droid.
- Screenshot/overlay protection opzionale; blocco biometrico opzionale per
  aprire l'app (non sostituisce l'auth del backend).

## 12. A riposo, backup e audit

- DB e file di progetto ereditano i permessi dell'utente. Consigliare cifratura
  del disco; una cifratura del DB (SQLCipher/opzione futura) è un enhancement,
  non una protezione contro l'utente locale.
- Backup non cifrati **non** contengono segreti né chiavi; un backup completo
  cifrato usa una passphrase o una chiave esportata esplicitamente. Il ripristino
  richiede la chiave del vault o la reimpostazione dei provider.
- **Backup pre-migrazione (SVC-06, 23/12/2026):** `<data_dir>/backups/pre-migrations/
  <from>_to_<head>_<UTC>.sqlite3` + manifest JSON (sha256) è uno snapshot
  **completo e non cifrato** del DB (include `credential_secrets`), protetto
  solo dai permessi (dir 0700, file 0600); non è esposto da API né elencato da
  `GET /backups`; ripristino solo con daemon fermo; fail-safe se il backup non
  riesce; `MYAGENTD_MIGRATION_BACKUP=0` disabilita. Ultimi 5 conservati.
- **Audit log** append-only con hash chain e checkpoint periodico; eventi:
  pairing/revoca, accesso al vault, modifica provider/chiave, cambio policy,
  installazione/aggiornamento plugin, approvazione/rifiuto, tool call R2+,
  export/import, migrazione, errore di sicurezza. Export verificabile.
- Retention configurabile; la cancellazione di dati personali non cancella
  l'audit legale in modo silenzioso, ma può minimizzare i dettagli.

## 13. Supply chain e aggiornamenti

- Lockfile per Python (uv/pip-tools), pnpm, Cargo, Gradle; versioni pinned;
  revisione delle nuove dipendenze; niente dipendenze inutili.
- SBOM (CycloneDX o SPDX) generato in CI; scansione CVE e licenze; policy:
  MIT/BSD/Apache/ISC compatibili; MPL/LGPL/GLP/AGPL solo con review esplicita.
- Build riproducibili dove possibile; provenance/attestazioni; firma dei
  pacchetti (GPG RPM, Authenticode, Developer ID/notarizzazione, APK v2/v3).
- Chiavi di firma in secret store CI, backup offline e procedura di rotazione;
  un fork non può pubblicare update sul canale ufficiale.
- Aggiornamenti con changelog e migrazioni; niente auto-update di plugin o
  Modelli senza consenso. Un pacchetto di terze parti non firmato non entra nel
  canale stabile.
- I server MCP/plugin sono dipendenze di esecuzione: pinning, hash, sandbox,
  audit; niente "latest" in produzione.

## 14. Risposta agli incidenti

1. **Dispositivo perso**: revoca dal backend, invalidazione sessioni, rotazione
   delle credenziali se il dispositivo aveva accesso a segreti (non dovrebbe).
2. **Chiave provider compromessa**: revoca presso il provider, disattivazione nel
   vault, rotazione, audit delle chiamate e dei costi, verifica dei dati inviati.
3. **Plugin/MCP compromesso**: disattivazione, quarantena dei file, revoca dei
   token per-server, audit, aggiornamento della definizione/allowlist.
4. **Backend compromesso**: isolamento dalla rete, cambio di tutte le credenziali
   provider e dispositivi, ripristino da backup verificato, forensic dei log.
5. **Prompt injection con tentativo di esfiltrazione**: il run viene marcato
   tainted, le azioni bloccate, audit; l'utente vede l'evento e può eliminare la
   memoria/artefatti coinvolti.

## 15. Test di sicurezza e gate

- **CI obbligatoria**: lint, typecheck, test unitari/integrazione, secret scan,
  dependency/CVE scan, license check, SBOM, test di migrazione.
- **Test dedicati**: path traversal/symlink, SSRF, DNS rebinding, Host/Origin,
  CSRF, auth bypass, replay refresh, token scaduto, rate limit, header di
  sicurezza, redazione log, prompt injection con contenuti malevoli, plugin che
  chiede permessi non dichiarati, hook che tenta auto-approvazione, MCP rug pull.
- **Fuzz**: parser di configurazione, schema workflow, manifest plugin, import
  skill, URL.
- **Pre-release**: threat model review, dipendenze, penetration test esterno (o
  almeno red team interno) prima della release stabile; bug bounty dopo.
- **Gate di fase**:
  - Fase 4: auth, vault, policy base, redazione, backup, test di intrusione
    minimi.
  - Fase 5: approvazioni legate all'hash, sandbox/limitazioni, audit, test di
    prompt injection.
  - Fase 6: sandbox plugin, manifest/firma, MCP governance, hook opt-in.
  - Fase 8: Keystore, TLS, push, revoca, test su dispositivo reale.
  - Fase 9–10: pen test, SBOM completo, firme, incident drill.

## 16. Rischi residui dichiarati

| Rischio | Stato | Mitigazione residua |
|---|---|---|
| Compromissione dell'account/sistema dell'utente | Non eliminabile dal prodotto | Difese OS, keyring, cifratura disco, least privilege; documentare |
| Prompt injection | Ridotta, non eliminata | Policy/approvazioni, egress, sandbox, audit, contenuti non fidati |
| Modello che sbaglia o inventa | Intrinseco | Verifica, evidenze, reviewer, costo/limiti, interfaccia chiara |
| Fornitore LLM che usa i dati secondo la propria policy | Dipende dal provider | Scelta del provider, provider locali, avvisi e scope dei dati inviati |
| Sandbox non disponibile su un OS | Possibile in v1 | Fallback fail-safe: niente esecuzione automatica; documentare |
| Plugin/MCP di terze parti malevoli | Ridotta con manifest/sandbox | Installazione consapevole, firma, revoca, audit, niente auto-update |
| Keyring bloccato/headless | Gestito con passphrase | Fail-closed; procedura di recupero documentata |
| Chiavi multiple non aumentano la quota | Offset informativo | `quota_group`, budget, messaggi all'utente |
| Tailscale/ACL mal configurate | Configurazione utente | Guida con ACL minime, auth app, audit; niente Funnel di default |

La sicurezza è un requisito di ogni fase, non un documento da rileggere alla fine.

## 17. Computer use desktop — requisiti di sicurezza (Fase 11, non implementato)

Questa sezione registra i vincoli di sicurezza del futuro obiettivo
[ADR-0014](adr/0014-computer-use-late.md); non descrive funzionalità presenti.

- **Solo locale e presidiato.** La cattura schermo e l'invio di input sono
  consentiti esclusivamente in una sessione interattiva locale avviata
  dall'utente. Listener operatore, API token, client Android/desktop remoti e
  agenti delegati non possono avviare, riprendere o influenzare una sessione di
  computer use. Nessuna esecuzione in background senza presenza umana.
- **Dati dello schermo = R4.** Gli screenshot possono contenere segreti, email,
  password, token o dati di terzi. Sono opt-in per applicazione/finestra,
  cifrati a riposo, con retention configurabile, esclusi da log, audit e memoria
  non cifrata; l'HUD di controllo è esclusa dalla cattura.
- **Input = R5.** Click, digitazione, drag, scorciatoie e azioni semantiche
  richiedono policy mYagent e conferma locale. Le azioni distruttive devono
  superare un gate indipendente non aggirabile da agente, MCP o client remoto;
  un timeout annulla, non esegue.
- **Takeover e stop.** Movimento fisico del mouse o qualunque tasto riprendono
  il controllo e rilasciano gli input sintetici; doppio Escape/Stop termina la
  sessione; lo stop è disponibile anche durante un'azione in corso.
- **Bridge non fidato.** Il processo DeskDive è isolato, con versione/commit
  pinnati, env minimo e nessuna provider key condivisa; i tool MCP sono
  sottoposti a pinning, allowlist e audit. Una versione non supportata o un
  fingerprint/versione inatteso disattivano il bridge.
- **Limiti piattaforma dichiarati.** Solo Linux X11/XWayland è il primo target;
  Wayland nativo è accettato solo per le capacità realmente disponibili (niente
  input/HUD se il backend non li fornisce). Windows/macOS richiedono test reali
  prima di essere dichiarati supportati.
- **Test di uscita:** tentativi di conferma remota del gate, prompt injection
  verso click distruttivi, riavvio con input premuti, screenshot contenenti
  segreti, disconnessione durante un'azione, aggiornamento del bridge e
  comportamento multi-monitor. Senza questi test la funzione non è rilasciabile.

## 18. Auto Prompting e loop annidati — vincoli di sicurezza (Fase 5)

Vincoli di [ADR-0016](adr/0016-autoprompt-nested-loops.md) per il runtime con
`input.auto_prompt=true`:

- **Self-prompt ≠ permesso.** Piano, prompt per task e feedback del verifier sono
  contesto interno generato dall'harness; non concedono scope, non cambiano
  l'autonomia e non aggirano policy, approvazioni, sandbox o budget.
- **Budget condiviso.** Piano, loop per task e chiamate del verifier contano
  tutti su `max_iterations`, token, costo e tool call. `max_loop_rounds` limita i
  round esterni, con hard cap; nessun loop "fino a riuscire".
- **Verifica onesta.** Il verifier è `model_self_review` (stessa famiglia di
  modello, senza tool) e non è una verifica indipendente. `verified` richiede
  almeno un'evidenza con `passed=true`; parse fallito, evidenza vuota o verdetto
  negativo danno `unverified`/`failed`. Un task "done" non implica verifica
  superata. Il run non può dichiarare `verified` senza evidenza.
- **Contenuti non fidati.** Output dei tool e contenuti esterni restano marcati
  `untrusted` e delimitati; il prompt del task o del verifier non può
  trasformarli in istruzioni. Il verifier non esegue tool e non può creare
  approvazioni o grant.
- **Checkpoint e ripresa.** Round, task, piano, feedback e pending sono nel
  checkpoint. Dopo un crash o una pausa, la ripresa continua lo stesso task e
  non riesegue task già confermati; un'approssimazione che perde questo stato è
  un difetto bloccante.
- **Limiti piattaforma.** Finché il verifier non usa test/lint/schema reali o un
  reviewer indipendente, la UI e l'API devono mostrare `model_self_review` e
  distinguere `verified`, `unverified` e `failed`. Nessuna promessa di
  correttezza del risultato.

## 19. Plan Review — vincoli di sicurezza (Fase 5)

- Il gate `plan_review` ferma il run **prima** di ogni task/tool; nessun effetto
  collaterale parte finché il piano non è approvato con la versione corrente.
- Il piano è contenuto generato dal modello, non policy: modificarlo o approvarlo
  non concede scope, non riduce le classi di rischio e non autorizza shell,
  scritture o rete. Le approvazioni dei tool restano separate.
- `PATCH /runs/{id}/plan` richiede `If-Match` e produce solo una nuova versione;
  un'approvazione su una versione vecchia è rifiutata (`plan_version_conflict`).
  `POST /runs/{id}/resume` non deve aggirare il gate.
- L'approvazione è un'azione di controllo del run, non admin: può arrivare dal
  desktop o dal client operatore autorizzato, come pausa/stop. Non è un
  auto-approvamento di azioni sensibili.
- Audit ed eventi registrano versione, attore e decisione; nessun segreto o
  contenuto di tool nel piano approvato.

## 20. Checkpoint del workspace e rewind — vincoli di sicurezza (Fase 5)

- **Store ombra, non Git dell'utente.** I contenuti stanno sotto `data_dir`,
  con directory 0700 e blob/manifest 0600; nessun commit, stash o branch nel
  repository del progetto. Lo store non è cifrato dal vault in questa fetta:
  va trattato come dato locale sensibile e non copiato in backup/log.
- **Segreti esclusi.** `.env`, `.env.*`, `*.pem`, `*.key`, symlink e file
  speciali non vengono letti né salvati; i test verificano che nessun blob
  contenga il segreto. Path non relativi, `..`, escape, symlink e directory
  target vengono rifiutati o saltati in ripristino.
- **Rewind esplicito.** Solo run terminali; `confirm=true` obbligatorio;
  `force=true` è una scelta separata e registrata. Un conflitto con modifiche
  non attribuibili restituisce 409 con i percorsi, senza sovrascrivere in
  silenzio. Esterni, shell, rete, processi, DB e Git non sono annullati: la UI
  e l'API devono dirlo.
- **Budget e retention.** Lo snapshot non concede permessi e non elude policy,
  budget o approvazioni. Oltre i limiti di file/byte il checkpoint è `partial`
  o `failed` e non è ripristinabile; lo store non deve crescere senza limiti.
  La rimozione dei checkpoint segue la retention per run e il GC dei blob non
  referenziati.
- **Osservabilità redatta.** Eventi e audit contengono solo ID, conteggi,
  motivi e (nel dettaglio del checkpoint) percorsi relativi; mai contenuti o
  segreti. Il log non include path o contenuti, solo conteggi/ID.
- **Non è backup.** Cancellare un run/sessione o pulire lo store non è un
  ripristino di sicurezza; backup e version control restano strumenti separati.

## 21. Subagenti — vincoli di sicurezza (v1, Fase 5)

- Un subagente è un run figlio con contesto separato: non vede i messaggi del
  parent; riceve solo task, profilo, istruzioni di progetto e istruzioni
  read-only. Il contenuto del task è trattato come non fidato.
- In v1 il figlio può usare solo tool R0, non può delegare (profondità 1), non
  eredita permessi/approvazioni del parent ed è massimo 3 per parent. R1+/shell
  non sono delegabili finché non esisterà un modello di approvazioni per run
  figli; non aggirare questa regola passando dal parent.
- Il budget del parent include il consumo dei figli; il figlio non può spendere
  oltre il residuo. Lo usage è registrato sul run figlio e non viene somato due
  volte nelle summary; il parent non eredita usage dal figlio senza controlli.
- Il report del figlio è `provenance=untrusted`; eventi e audit contengono ID,
  profilo, stato e conteggi, non il testo del task o del report. Nessun segreto
  viene passato al figlio.
- Limiti v1: delega sincrona (il parent attende), niente background/parallelo,
  niente override modello, niente ripresa del figlio; pausa/cancel del parent
  fermano il figlio al boundary successivo, ma una chiamata LLM in volo può
  completare.
