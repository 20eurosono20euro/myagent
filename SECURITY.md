# Politica di sicurezza di mYagent

**Data di riferimento:** 20 dicembre 2026.

mYagent è un progetto open source in fase pre-release. Questo documento è la
politica di segnalazione delle vulnerabilità: spiega come inviare una
segnalazione in privato, quali versioni sono supportate, cosa rientra nello
scope e quali sono i tempi di risposta indicativi. Il modello di sicurezza
tecnico (minacce, controlli previsti, limiti dichiarati e rischi residui) è in
[docs/03-security.md](docs/03-security.md): quel documento non è questa policy
e descrive in gran parte controlli ancora da implementare.

Stato attuale: l'unico codice presente è l'anteprima UI desktop in
`apps/desktop/`; backend, guscio Tauri, Android e plugin/MCP non sono ancora
implementati (vedi [docs/05-roadmap.md](docs/05-roadmap.md)).

## Versioni supportate

**Stato: pre-release; nessuna versione supportata per produzione.**

| Versione | Stato | Supporto |
|---|---|---|
| `0.1.0-preview` (preview 0.1) | Pre-release, non ancora rilasciata | Sviluppo e test; nessun supporto per la produzione |
| Versioni precedenti | — | Non supportate |

mYagent non ha ancora una release stabile. Le build di anteprima possono
cambiare senza preavviso e non hanno garanzie di correzioni di sicurezza. Una
policy di supporto per le versioni stabili sarà pubblicata prima della prima
release stabile.

## Segnalare una vulnerabilità in privato

Non aprire issue, pull request, discussioni o post pubblici con dettagli
tecnici, proof of concept o exploit. Non condividere la segnalazione con terzi
prima di aver concordato la divulgazione con i maintainer.

### Canale primario: GitHub Security Advisory

Se il repository è pubblico su GitHub e la funzione è abilitata, usa la scheda
**Security** del repository e seleziona **Report a vulnerability**. La
segnalazione resta privata e visibile solo a chi segnala e ai maintainer
invitati; nel thread dell'advisory si concordano dettagli, verifiche e
correzione. È l'opzione primaria prevista per questo progetto.

### Canali di contatto

Il canale di contatto dedicato alla sicurezza è **da definire prima della
release**. Non esiste ancora un indirizzo email pubblico per la sicurezza e
questo documento non ne inventa uno: non usare indirizzi personali dei
contributori e non pubblicare i dettagli della segnalazione. Il canale
definitivo sarà annunciato in questo file prima della release. Fino ad allora,
se il repository non è pubblico su GitHub o la funzione di advisory non è
disponibile, conserva i dettagli senza pubblicarli e attendi l'annuncio del
canale.

## Cosa includere nella segnalazione

- **Descrizione e impatto:** che cosa permette di fare la vulnerabilità e quale
  confine di fiducia viene attraversato (riservatezza, integrità,
  disponibilità, esecuzione di codice, accesso a segreti o dati di altri
  progetti).
- **Componente e versione:** backend, desktop, Android, plugin/MCP/skill o
  build/supply chain; versione o commit, sistema operativo e architettura;
  configurazione e precondizioni, indicando se si tratta di configurazione
  predefinita o non predefinita.
- **Riproduzione:** passi minimi e deterministici, richieste/risposte o estratto
  di log, ed eventuale proof of concept. Riduci al minimo i dati e non usare
  dati di terzi.
- **Prove:** log, screenshot o `trace_id` **redatti**. Non includere segreti
  reali, chiavi API, token o dati personali; usa credenziali fittizie o revocate.
- **Stato noto:** se il problema è già noto, segnalato upstream o divulgato
  altrove, e se ritieni che ci sia sfruttamento attivo o rischio immediato.
- **Contatto e preferenze:** il thread privato dell'advisory è il canale
  preferito per i riscontri; indica se desideri essere accreditato e con quale
  nome.
- **Mitigazione suggerita (opzionale):** una correzione proposta o una
  mitigazione temporanea.

Testa solo sistemi di tua proprietà o per cui hai autorizzazione esplicita.
Non accedere a dati di altri, non interrompere servizi e non eseguire attacchi
di tipo denial of service. Se una segnalazione riguarda un segreto esposto,
revocalo o ruotalo subito presso il servizio interessato.

## Tempi di risposta indicativi

I tempi sono **best effort, indicativi e non vincolanti**: non esiste un SLA né
un impegno contrattuale. Il progetto è pre-release e non ha un team di sicurezza
dedicato.

- **Conferma di ricezione:** obiettivo entro 5 giorni lavorativi.
- **Prima valutazione e piano di gestione:** obiettivo entro 10 giorni
  lavorativi.
- **Aggiornamenti su una segnalazione aperta:** almeno ogni 15 giorni
  lavorativi, salvo diverso accordo nel thread.

I tempi possono allungarsi in base a gravità, disponibilità dei maintainer e
complessità. Se ritieni che la vulnerabilità sia in sfruttamento attivo o
presenti un rischio immediato, indicalo chiaramente nel titolo e nella
descrizione.

## Coordinamento della divulgazione

Chiediamo di non pubblicare dettagli, proof of concept o exploit prima di un
accordo con i maintainer e, in ogni caso, prima che sia disponibile una
correzione o una mitigazione. Concorderemo tempi e modalità nel canale privato.
Il riconoscimento pubblico è gradito e avviene solo con il consenso di chi
segnala. **Non è previsto un programma di bug bounty né ricompense
economiche.**

## Scope

Lo scope copre i componenti di mYagent e i confini di fiducia descritti in
[docs/03-security.md](docs/03-security.md). Oggi l'unico codice presente è
l'anteprima UI desktop; backend, guscio Tauri, Android e plugin/MCP sono
pianificati. Le segnalazioni su questi ultimi sono comunque benvenute, ma la
correzione potrà richiedere più tempo o essere applicata insieme
all'implementazione.

### In scope

- **Backend `myagentd` (previsto):** autenticazione, pairing, sessioni e revoca;
  autorizzazione; vault e gestione dei segreti (KEK/keyring, DEK, cifratura,
  rotazione, redazione); policy engine, classi di rischio, approvazioni e
  grant; esecuzione dei tool, sandbox e isolamento dei processi; accesso al
  filesystem, path traversal e symlink; shell; rete in uscita, SSRF e DNS
  rebinding; API REST/SSE, rate limit, Host/Origin e CORS; audit, export/import
  e backup.
- **Desktop (anteprima React presente; guscio Tauri 2 previsto):** XSS e
  sanitizzazione di Markdown/HTML, CSP, deep link, updater firmato,
  keyring e token di sessione, capability Tauri minime, isolamento del
  renderer.
- **Android (previsto, Kotlin/Compose):** Keystore, TLS e network security
  config, deep link e notifiche, cache locale, pairing e revoca.
- **Estensioni (previste):** plugin (manifest, permessi, firma, sandbox),
  server MCP (consenso, pinning, OAuth, processo isolato), skill e hook
  (import, esecuzione, sandbox) e marketplace.
- **Trasversali:** prompt injection o contenuti esterni che aggirano policy,
  approvazioni o sandbox; fuga di provider key verso client, plugin o log;
  isolamento tra progetti e workspace; fuga di segreti o dati sensibili in log,
  eventi ed errori; compromissione della supply chain (dipendenze, build,
  firma, aggiornamenti).

### Fuori scope

- Vulnerabilità esclusivamente in servizi o prodotti di terzi (provider LLM,
  dipendenze a monte) senza impatto specifico su mYagent: segnalale al
  fornitore; puoi comunque informarci.
- Bassa qualità, risposte errate del modello o prompt injection che non aggira
  alcun controllo di sicurezza: sono problemi di qualità o robustezza, non
  vulnerabilità di questo progetto.
- Attacchi di tipo volumetrico o denial of service, forza bruta senza bypass di
  un controllo, spam, social engineering, phishing e attacchi fisici.
- Attaccante locale che controlla lo stesso account del sistema operativo o il
  keyring sbloccato: è un non-obiettivo dichiarato in
  [docs/03-security.md](docs/03-security.md), sezione 1.
- Configurazioni di sviluppo o test esplicitamente insicure e non destinate
  alla produzione.
- Bug o richieste funzionali senza impatto di sicurezza: usa le issue normali
  seguendo [CONTRIBUTING.md](CONTRIBUTING.md).
- Vulnerabilità nel codice di plugin o server MCP di terze parti, che sono dei
  rispettivi autori, a meno che sfruttino un difetto di mYagent.
- Vulnerabilità in `apicluster`: è un progetto separato e oggi nessun suo codice
  è incorporato in mYagent. Se e quando porzioni di codice saranno incorporate,
  le vulnerabilità di quelle porzioni nel contesto di mYagent rientreranno nello
  scope.

## Riferimenti

- [docs/03-security.md](docs/03-security.md) — modello di sicurezza tecnico,
  non-obiettivi, rischi residui e risposta agli incidenti.
- [docs/02-architecture.md](docs/02-architecture.md) — componenti e confini di
  fiducia.
- [CONTRIBUTING.md](CONTRIBUTING.md) — contributi, DCO, segreti e comportamento.
- [docs/adr/](docs/adr/) — decisioni architetturali e di sicurezza.
