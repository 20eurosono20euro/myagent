# ADR-0012 — Admin API su listener locale separato

- **Stato:** Accettato (Fase 2, 2026-12-20)
- **Contesto:** le azioni di amministrazione (provider/chiavi, policy, plugin, dispositivi, backup, token API) sono molto più pericolose delle normali azioni di chat/run. Con Tailscale Serve il backend vede le richieste remote come provenienti da loopback: non può distinguere "locale" da "remoto" dall'indirizzo. "Sessione recente" senza un meccanismo di step-up non è una barriera sufficiente.
- **Decisione:** due listener e due audience.
  - **Operatore** (`127.0.0.1:8765`): chat, conversazioni, run, approvazioni, lettura catalogo, usage; può essere esposto solo come reverse proxy TLS sulla tailnet (Tailscale Serve). Android e desktop remoto usano questo.
  - **Admin** (`127.0.0.1:8766` o socket locale): pairing start/confirm, dispositivi, provider/chiavi/quota group, agenti/team/workflow, plugin/MCP, policy grant, token API, backup, diagnostica, impostazioni. Non viene proxato dalla tailnet e non è raggiungibile da client remoti in v1.
  - Gli endpoint admin rispondono `404` sul listener operatore; l'admin API richiede comunque una credenziale admin locale. Il desktop locale e la CLI usano l'admin listener.
- **Motivazione:** elimina la necessità di uno step-up remoto fragile per l'MVP, riduce la superficie raggiungibile da un telefono o da un token remoto compromesso, e mantiene l'amministrazione locale semplice. L'amministrazione remota potrà essere aggiunta in futuro con un meccanismo di step-up esplicito e una decisione dedicata.
- **Conseguenze:**
  - Il desktop remoto può usare chat/run/approvazioni ma non modificare provider, policy o plugin; la UI deve dirlo chiaramente.
  - Tailscale Serve deve inoltrare solo la porta operatore; l'admin listener resta loopback. Test automatici verificano che le route admin non siano raggiungibili dal listener operatore.
  - Pairing e revoca dispositivi avvengono dal desktop locale/CLI; Android non amministra i dispositivi.
  - In futuro, per multi-utente/server, la separazione sarà riesaminata (admin via OIDC/step-up).
- **Riferimenti:** `docs/03-security.md` §3.2.1 e §4, `docs/02-architecture.md` §11, `docs/api/contract.md` §1.1, `docs/01-requirements.md` AUTH-09/DESK-13.
