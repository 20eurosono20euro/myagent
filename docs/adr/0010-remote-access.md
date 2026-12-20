# ADR-0010 — Accesso remoto con tailnet e auth applicativa

- **Stato:** Accettato (Fase 2, 2026-12-20)
- **Contesto:** il backend deve essere raggiungibile da Android fuori dalla rete locale senza essere esposto a Internet. Serve un percorso sicuro e semplice per un utente singolo, con alternativa self-hosted.
- **Decisione:** bind loopback; accesso remoto raccomandato via **Tailscale + Serve** (HTTPS solo nella tailnet, niente Funnel/port forwarding), con ACL minime. L'autenticazione applicativa (pairing, dispositivi, sessioni, scope) è sempre obbligatoria e indipendente dalla VPN. Alternative: Headscale, WireGuard self-hosted + reverse proxy TLS. Cloudflare Tunnel solo dietro Access e con auth app, non percorso predefinito.
- **Conseguenze:** l'utente deve installare/configurare Tailscale (o WireGuard) e fare pairing; il backend non viene esposto pubblicamente; niente TLS "fai da te" su Internet. Multi-utente/multi-server restano futuri.
- **Riferimenti:** `docs/research/technology-and-platforms.md`, `docs/03-security.md`, `docs/02-architecture.md`.
