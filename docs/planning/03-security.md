# Revisione sicurezza — stato reale post-fix (21 dic 2026)

Ambito: `services/myagentd/myagentd` a HEAD `c4d9742` (fix `61e6870` + CRUD agenti/team `4298171`, workflow `9fa2d68`, Android `491b65e`). Analisi read-only, nessun exploit, nessun accesso a `apicluster`/segreti. Fonti: audit `docs/research/security-audit.md`, `docs/03-security.md`, contratto, codice e test.

## 1. Tabella F-01..F-16

| ID | Stato | Evidenza |
|---|---|---|
| F-01 | CHIUSO | `runtime/service.py:66-177` rifiuta `/`, top-level di sistema, home e antenati; `:485` rivalida all'avvio run; `:261` in create. Residui: `bwrap` reale non ri-testato qui; passphrase vault via env non rivalutata. |
| F-02 | CHIUSO | Denylist condivisa `.env*`, chiavi, credenziali, `.git/.ssh/.aws/.gnupg` in `tools/registry.py:123-190`, applicata a list/read/write/patch (`:215,246,261,329`). `AGENTS.md`/`CLAUDE.md` non scrivibili (`:176-185`). |
| F-03 | CHIUSO | Git con env ripulito, `GIT_CONFIG_GLOBAL=/dev/null`, `core.fsmonitor=false`, `core.hooksPath=/dev/null`, `diff.external=`, `protocol.allow=never`, `--no-ext-diff --no-textconv` (`tools/registry.py:406-491`); test `test_tools_git_security.py` (6). |
| F-04 | PARZIALE | `AGENTS.md`/`CLAUDE.md` restano caricati come istruzioni con "priorità" (`runtime/engine.py:375-430`, `runtime/subagents.py:55`): repo di terzi ostile resta prompt injection persistente. Scrittura bloccata (F-02) e `project.instructions` limitate a 32k (`service.py:265`). |
| F-05 | PARZIALE | Tool result, messaggi, delta, verifiche ed evidenze redatti (`engine.py:1356-1401,1921,555-584,660-661,2840`; `conversations.py:111-123`). Residui dichiarati: segreto spezzato su più delta SSE può comparire nei delta già emessi; `runtime/service.py` note manuali e `approval_view` non redatte. |
| F-06 | PARZIALE | Engine redige audit, argomenti/effetto approvazione (`engine.py:216-224,2235-2243,1514`). NON centralizzato: `AuditRepository.append` salva `details` grezzi (`db/repositories.py:185-228`); chiamanti diretti auth/provider/pool/team/workflow/checkpoint/runtime service senza redactor (`auth/service.py:137`, `runtime/service.py:216-233`, ecc.); `approval_view` espone `args_canonical/effect` grezzi e `decision_note` non redatta (`runtime/service.py:1035-1055`). |
| F-07 | CHIUSO | `_stopped_status` dopo ogni LLM e prima di ogni tool (`engine.py:226-238,825,988,1993-2021,3151,3174,3211`); cancel/pausa non esegue tool né sovrascrive `completed`. Test `test_runtime_security.py` (5). Finestra non atomica tra check e scrittura (nessun lock di riga) residua. |
| F-08 | CHIUSO | Esclusioni ampliate (`.ssh/.aws/.gnupg`, `id_*`, `.netrc`, `.gitconfig`, `credentials*`, `*.p12/.pfx/.kdbx/.token`) in `checkpoints/store.py:29-84`. Store ancora non cifrato (rischio dichiarato). |
| F-09 | PARZIALE | Rewind rifiutato se altro run attivo nello stesso progetto (`checkpoints/service.py:572-583`); path rivalidati prima di `os.replace` (`:628-634,645-649`). Resta finestra TOCTOU symlink (nessun `openat2`/dirfd, nessun lock di progetto) e nessun test con symlink creato tra check e restore. |
| F-10 | PARZIALE | Rate key per dispositivo su refresh e per sessione su pairing (`api/routers/auth.py:63-91`), testati dietro proxy (`test_api_security.py:373,417`). Residui: token/ID sconosciuti ricadono sul peer; limiter in memoria, azzerato al riavvio; nessun IP reale da proxy fidato. |
| F-11 | CHIUSO | Scope gerarchici `read<write<approve` applicati alle route operatore (`api/deps.py:36-113`; `routers/chat.py`, `runs.py`), admin soddisfa tutti; test scope in `test_api_security.py:62,128`. |
| F-12 | PARZIALE | Body limit 1 MiB con 413 anche chunked (`api/middleware.py:160-265`, `settings.py:89`). Restano: `fs.read` legge l'intero file (`tools/registry.py:248`), `input.task` senza cap (`runtime/service.py:465-469`), `getaddrinfo` senza timeout (`core/netguard.py:196`), `http.fetch` solo timeout per-operazione (`tools/http_fetch.py:76-80`), `list_approvals` e `usage_summary` caricano tutte le righe prima di paginare/aggregare (`runtime/service.py` list_approvals, `conversations.py:700-711`). |
| F-13 | PARZIALE | Ticket rate-limited per device, limiter connessioni SSE con release (`routers/chat.py:216-229,303-311`, `api/limits.py`). Restano: ticket in query string; ticket non legato al device (bucket `workspace:{id}`); `MAX(seq)`/`event_cursor_expired` ancora globali senza filtro workspace (`chat.py:288-290`) — latente multi-workspace. Test `test_api_security.py:473,494,536`. |
| F-14 | APERTO | Invariato: il motore non invia `max_tokens` al provider (`engine.py:833-845`; `CompletionRequest` lo supporta ma non viene valorizzato), budget controllato solo prima delle chiamate (`:1199-1230`), stream interrotti non registrano usage/costo (`:880-920`), `max_tokens_per_step`/`max_concurrency` accettati ma ignorati (`api/schemas.py:152-153`; nessun uso in engine). |
| F-15 | PARZIALE | `cancel_pairing` ora richiede workspace e, senza sessione, code+nonce (`auth/service.py:1022-1060`); ma ogni dispositivo autenticato dello stesso workspace può cancellare (contratto: admin o richiedente). `list_pairings` senza filtro workspace (`:721-740`); hint `assert_admin` suggerisce ancora `POST /auth/refresh` che non rinnova la freschezza (`:528-533`). |
| F-16 | PARZIALE | IP letterali ora ammessi se in allowlist/approvati (`core/netguard.py:187-195`, `tools/http_fetch.py:67`, `engine.py:1290`). Restano: `validate_provider_base_url` non risolve DNS (`netguard.py:56-122`); token di step-up monouso host-wide. |

## 2. Nuovi finding

- **N-01 — Medio — Audit non centralizzato bypassa il redactor.** Ogni nuovo called `AuditRepository.append` (agenti/team, workflow, checkpoint, auth) può persistere segreti in `details`. Prova: `db/repositories.py:185-228` nessun redactor; `team/service.py:99`, `workflows/service.py:69`, `auth/service.py:137` passano `details` grezzi. Oggi i payload sono strutturati (nome/id/campi), ma `fields`/`name`/`label` liberi possono contenere segreti.
- **N-02 — Basso — Definizioni agenti/team non ancora eseguite ma già contengono istruzioni.** CRUD solo admin (`api/app.py:79-83`), `extra="forbid"`, range stringenti, scansione pattern segreti (`team/validation.py:9-18,130-150`), nessun uso in `runtime/engine.py`/`service.py`: rischio prompt-injection latente quando il runtime le userà come system prompt; la scansione è euristica e non blocca istruzioni ostili.
- **N-03 — Basso — `fs.read`/`usage`/`approvals` memory DoS** (già F-12): un solo file/usage enorme o molte approvazioni possono saturare memoria/thread; body limit non copre output.
- **N-04 — Info — Android:** cleartext solo loopback (`res/xml/network_security_config.xml:9-16`), rete tailnet in HTTPS; default `http://127.0.0.1:8765` (`OnboardingModels.kt:10`) confina il chiaro al loopback. Da verificare in device reale: storage token in Keystore e assenza di log; HTTP client non è stato sottoposto a test di sicurezza dedicati.

## 3. Backlog sicurezza ordinato

| P | Intervento | Effort | Criterio di accettazione | Test |
|---|---|---|---|---|
| P0 | Redigere in un unico punto dentro `AuditRepository.append` e in `runtime/service._audit`/`approval_view`/`decision_note`; non salvare `args_preview` completi | M | Nessun segreto registrato in audit/approvazioni/note con redactor iniettato; hash calcolato sul dato redatto | Audit e approvazioni con segreto noto → assente da DB e API |
| P0 | Chiudere F-14: cap token/step al provider, uso stimato su stream interrotti, applicare o rifiutare `max_tokens_per_step`/`max_concurrency` | M | Budget e cap rispettati anche su cancel/stream; chiavi non supportate rifiutate | Fake adapter bloccante; cancel a metà stream; usage registrato |
| P1 | `fs.read` con `stat` + lettura limitata; cap su `input`/`task`/dict; timeout DNS e deadline totale `http.fetch`; paginazione SQL approvals/usage | M | File/usage/approvazioni oltre soglia → 4xx/limite senza caricare tutto; request lenta interrotta | File grande, task 10 MB, server a goccia, DNS lento |
| P1 | Sicurezza rewind: lock di progetto o `openat2`/dirfd e rivalidazione atomica; test symlink tra check e restore | L | Nessuna scrittura fuori root sotto concorrenza; rewind concorrente rifiutato | Symlink atomico + due run concorrenti |
| P1 | `AGENTS.md`/`CLAUDE.md` come contenuto non fidato delimitato, senza "priorità", con digest/conferma; escluderli dal ruolo system | M | Istruzioni di repo ostile non hanno autorità di system; modifica → richiede conferma | Repo con AGENTS.md ostile nel prompt |
| P2 | Ticket SSE in header o binding device; `MAX(seq)`/cursore per workspace; limiter persistente/per-device | M | Multi-workspace non espone conteggi/eventi altrui; ticket non appare in query log | Due workspace, ticket rubato, riavvio |
| P2 | F-15: cancel pairing solo admin/richiedente code+nonce; `list_pairings` filtrato per workspace; hint step-up corretto (`admin-token` + `/auth/step-up`) | S | Test di autorizzazione e hint; nessun 403-loop | Auth test dedicati |
| P3 | Pairing Android: verifica Keystore, niente token in log, TLS pinning/fingerprint QR opzionale | S | Token solo in Keystore, log puliti, cleartext solo loopback | Test strumentato su device |
| P3 | Valutare cifratura store checkpoint e redazione provider base_url con risoluzione DNS | L | Store cifrato o rischio dichiarato; provider a IP privato rifiutato | Test con keyring e host che risolve a 127.0.0.1 |

## 4. Test di sicurezza esistenti e buchi di copertura

- File: `test_api_security.py` (10: scope, body limit, rate limit proxy, SSE limiter), `test_checkpoint_security.py` (4), `test_project_root_security.py` (6), `test_runtime_security.py` (5: cancel/pausa, redazione), `test_tools_git_security.py` (6: repo malevolo), `test_redaction.py` (10), `test_http_fetch.py` (9), `test_auth.py` (23), `test_agents_teams.py` (9), `test_workflows.py` (13). ~95 test in area sicurezza/validazione; `bwrap` reale saltato se assente.
- Buchi: stream interrotto vs budget (F-14); audit/approvazioni con segreto (F-06); symlink TOCTOU rewind (F-09); AGENTS.md ostile (F-04); ticket SSE cross-workspace e `seq` globale (F-13); rate limiter dopo riavvio/multi-istanza; Android security (Keystore/log/TLS); fuzzing URL/YAML; `input`/`task` oversize; provider base_url con DNS privato; pairing cancel da dispositivo non admin.

## 5. Rischio residuo accettabile vs bloccare prima dell'esposizione

**Accettabile (dichiarato e mitigato):** limiter in memoria per processo (v1 single-process, riavvio azzera), store checkpoint non cifrato + TOCTOU symlink con concorrenza locale, rebinding DNS tra validazione e connessione, sandbox non VM, passphrase in ambiente (se documentata), SSE frammentato su delta già emessi, provider `base_url` non risolto (solo admin), `AGENTS.md` come contenuto non fidato solo se trattato come tale.

**Da chiudere PRIMA di tailnet/Tauri/Android reale:** (1) F-14 budget/costi non applicati al provider (rischio economico diretto), (2) F-06/N-01 audit e approvazioni non redatti (segreto persistito), (3) F-12 DoS autenticato su file/usage/approvals e deadline rete, (4) F-15 hint step-up errato e cancel pairing non-admin, (5) F-04 istruzioni di progetto elevate a system prompt, (6) F-13 cursore/seq globale appena esiste più di un workspace. F-09/F-10/F-16 restano accettabili in locale se il servizio non è multi-utente e il disco/DB non sono condivisi.

## Top 5 interventi

1. Redazione centralizzata in `AuditRepository` + `approval_view`/`decision_note` (P0, M).
2. F-14: cap token, usage su stream interrotti, applicare `max_tokens_per_step`/`max_concurrency` (P0, M).
3. F-12: limiti su `fs.read`/`input.task`/DNS/deadline + paginazione SQL approvals/usage (P1, M).
4. F-04: `AGENTS.md`/`CLAUDE.md` come dato non fidato (P1, M).
5. F-13: ticket SSE per device e `seq`/cursore per workspace (P2, M).

## Verdetto

**Non pronto per uso reale esposto (tailnet/Tauri/Android reale).** In locale loopback a singolo utente, con accesso operatore consapevole, il servizio è utilizzabile come **beta con rischi dichiarati**: F-01/F-02/F-03/F-11 chiusi e testati, ma restano aperti P0 di redazione audit/approvazioni e di budget/costi, più i residui P1 su DoS autenticato e istruzioni di progetto. Chiudere i P0 e i P1 entro la prossima iterazione; poi dichiarare il rischio residuo accettabile e ri-valutare l'esposizione.

## Aggiornamento C5 (22 dicembre 2026) — stato dopo i fix

Il blocco **C5** ha chiuso o ridotto i P0/P1 di questo report (tabella sotto:
fotografia pre-C5). Stato corrente, verbatim dal codice e da
`services/myagentd/tests/test_security_residuals.py` (19 test; backend a 421
pytest con B-11):

- **F-06/N-01 CHIUSO** (residuo: righe audit legacy redatte in lettura):
  `AuditRepository.append` redige `details` con redactor esplicito o di
  processo; `runtime/service.py` redige note piano, `decision_note`,
  `approval_view`; chiamate dirette auth/provider/checkpoint coperte.
- **F-14 CHIUSO per il percorso principale** (residui: la chiamata finale di un
  subagente può superare il proprio residuo; retry azzera il budget per-run;
  fake adapter test-only ignora il cap): `max_tokens` inviato al provider
  (min tra `max_tokens_per_step` e budget residuo incl. figli e stream
  interrotti stimati), controllo post-chiamata, token stimati per stream
  interrotti in `checkpoint.interrupted_usage`/`step.output.estimated_usage`/
  audit, `max_tokens_per_step=0` → budget esaurito senza chiamate,
  `max_concurrency>1` → 400 `validation_error`.
- **F-12 PARZIALE chiuso**: `fs.read` stat + lettura limitata; `input.task`
  max 16.000; DNS timeout + deadline totale `http.fetch`; `list_approvals` SQL
  paginato. Residuo: `usage_summary` aggrega in Python; altri campi input
  limitati al body 1 MiB.
- **F-13 PARZIALE chiuso**: ticket legato al `device_id` per il bucket limiter,
  header `X-RateLimit-*` su `/events/ticket`, cursore/gap per workspace
  (`EventRepository.latest_seq(workspace_id)` + `count_after`). Residui: ticket
  in query string (EventSource) con TTL 60 s e valor di bearer; limiter in
  memoria.
- **F-09 ridotto**: rewind con dirfd/`O_DIRECTORY|O_NOFOLLOW`, temp file
  `O_EXCL|O_NOFOLLOW` + `os.replace` dirfd-relativo; symlink testato. Residuo:
  nessun lock di progetto (race tra processi locali).
- **F-04 ridotto**: `AGENTS.md`/`CLAUDE.md` passati al modello come contenuto
  di repository non fidato delimitato (`<project_file trust="untrusted">`), non
  più come istruzioni di sistema; restano senza digest/conferma.
- Testi aggiornati in `docs/03-security.md` e contratto (SSE/usage/budget).
- Restano aperti/parziali: F-05 (delta SSE spezzati), F-10/F-15/F-16 (limiter
  in memoria, cancel pairing/list pairing, DNS base_url provider), F-07
  finestra non atomica, F-08 store checkpoint non cifrato, N-02/N-04 Android.

Verdetto aggiornato: i P0 di questo report sono chiusi; in locale loopback
resta accettabile come beta con i residui dichiarati, mentre l'esposizione
tailnet/Tauri/Android reale richiede ancora F-05/F-10/F-15/F-16 e la firma dei
pacchetti (C4/Q-03).

## Aggiornamento batch 2 (23 dicembre 2026)

Dopo C5 restavano F-05, F-10, F-15, F-16 parziali. Stato corrente (test in
`services/myagentd/tests/test_security_residuals_2.py`, 11 test):

- **F-05 ridotto**: il motore trattiene una coda limitata (lookback) prima di
  emettere `message.delta`; segreti registrati (`Redactor.register`) o con
  pattern noto (`sk-...`, password/bearer/authorization) spezzati tra chunk non
  compaiono in delta già emessi; i delta concatenati uguali al testo finale.
  Residuo: latenza limitata dei delta; segreti sconosciuti/senza pattern non
  rilevabili.
- **F-15 chiuso**: `cancel_pairing` consente solo admin del workspace o
  richiedente con `code`+`client_nonce` (altri dispositivi operatore → 403);
  `list_pairings` filtrato per workspace; hint di `assert_admin` corretto verso
  `myagentd admin-token` + `/auth/step-up`.
- **F-16 ridotto**: `validate_provider_base_url` risolve DNS con timeout e
  rifiuta loopback/privato/link-local/metadata/riservato (salvo adapter locale
  o `allow_private_endpoints=true`); NXDOMAIN fail-open dichiarato; timeout
  fail-closed. Residuo: nessun pinning DNS/TLS tra validazione e connessione.
- **F-10 ridotto**: token refresh e pairing_id sconosciuti in 256 shard
  SHA-256 (non più bucket unico del peer), cardinalità limitata; limiter in
  memoria. Residui: azzeramento al riavvio, nessun IP reale da proxy fidato.
- **SVC-06**: backup pre-migrazione completo non cifrato (0600/0700) con
  manifest/retention/fail-safe; documentato in docs/03-security.md §12.

Restano aperti/parziali: F-05 (segreti senza pattern), F-07 (finestra atomica
cancel), F-08 (store checkpoint non cifrato), F-10 (limiter in memoria),
F-12 (`usage_summary` in Python), F-13 (ticket query/bearer), F-16 (pinning),
F-04 (digest/conferma istruzioni), F-15 (enable/disable reali systemd non
testati), N-02/N-04 Android, firma pacchetti (Q-03).
