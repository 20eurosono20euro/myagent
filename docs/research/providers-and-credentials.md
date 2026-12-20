# Provider AI e gestione sicura delle credenziali per mYagent

- **Data di riferimento**: 2026-12-20. **Accesso alle fonti**: 2026-12-20.
- **Ambito**: analisi dei provider AI e progetto di adapter, pool multi-chiave e vault credenziali per mYagent.
- **Vincoli**: consegna solo questo file; `apicluster/` non è stata letta né modificata (per indicazione del committente); nessun segreto è stato letto o riportato.
- **Metodo**: solo documentazione ufficiale o repo ufficiali; ogni affermazione fattuale sui provider ha un riferimento `[ID]` nella sezione Fonti. Prezzi e limiti sono snapshot: cambiano senza preavviso. "Non verificato" segnala ciò che non ho potuto confermare.
- **Lettura**: la matrice di §1 serve per lo screening; i profili di §2–§3 per i dettagli; §4–§6 sono la proposta progettuale; §7–§8 priorità, rischi e domande aperte.

## 0. Esito in breve

1. **"OpenAI-compatible" non è un contratto**: Chat Completions è il minimo comune denominatore; Responses, strict tool calling, `json_schema`, streaming usage, embeddings e multimodalità variano e vanno negoziati per modello.
2. **Le chiavi non sono quota**: OpenAI (org/progetto), Anthropic (org), Gemini (progetto), DeepSeek (account), Mistral (org), Groq (org) condividono i limiti tra chiavi dello stesso dominio; OpenRouter dichiara che chiavi/account extra non aumentano i rate limit. Il pool serve per disponibilità, isolamento, rotazione e budget, non per moltiplicare la capacità.
3. **Un `quota_group` è obbligatorio nel modello dati**: il pool deve rispettare sia il tetto della singola chiave sia quello del gruppo condiviso; senza questo, cinque chiavi OpenAI dello stesso progetto sembrano cinque volte la capacità e non lo sono.
4. **Errori e stream non sono uniformi**: 402 DeepSeek/OpenRouter, 403 budget OpenRouter, 498/499 Groq, 529 Anthropic, errori SSE mid-stream in Anthropic/OpenRouter/Ollama; il failover trasparente è sicuro solo prima del primo contenuto utile.
5. **Nessuna chiave ai client**: i provider key restano nel backend; desktop e Android usano token di sessione del backend, revocabili e a breve scadenza. Il backend è l'unico punto che parla con i provider.
6. **Cifratura a riposo obbligatoria**: KEK nel keyring OS (o passphrase Argon2id in headless), DEK casuale per segreto, ciphertext AES-256-GCM in tabella separata; nessun fallback silenzioso in chiaro.
7. **Niente segreti in log/config**: la configurazione contiene solo `secret_ref`; redazione allowlist di header/query/errori; nessuna chiave in prompt, plugin, env o crash dump.
8. **Plugin e agenti non vedono il vault**: chiamano un broker interno; host dei provider in allowlist; il plugin non può cambiare `base_url` o leggere il keyring.
9. **Modello canonico + blocchi opachi**: la storia canonica è nostra; i blocchi nativi (thinking Anthropic, reasoning item OpenAI, thought signature Gemini) vanno preservati verso lo stesso provider e mai riprodotti su un altro.
10. **MVP**: backend singolo, adapter nativi per i provider principali, keyring + fallback passphrase, pool con lease/token bucket/budget/cooldown/circuit breaker, failover pre-stream, audit e masking. **Avanzato**: lease distribuiti, budget per task/utente, fallback cross-provider, vault esterno/KMS, rotazione automatizzata.

## 1. Matrice comparativa

| Provider | API principale | Auth | Dominio quota | Embeddings | Compatibilità OpenAI |
|---|---|---|---|---|---|
| OpenAI | Responses (raccomandata); Chat Completions (supportata) | Bearer; Org/Project header | Organizzazione e progetto | Sì (`text-embedding-3-*`) | Nativa |
| Anthropic | Messages (`/v1/messages`) | Bearer o `x-api-key`; `anthropic-version` | Organizzazione (workspace solo lower cap) | No; indica Voyage AI | No |
| Google Gemini | Interactions (raccomandata); `generateContent` legacy | `x-goog-api-key`; auth key o standard key | Progetto Google Cloud | Sì (`gemini-embedding-*`) | Parziale/beta |
| DeepSeek | Chat/Responses OpenAI; Anthropic | Bearer | Account (concorrenza) | Non indicati in [D1] | Sì + Anthropic |
| Mistral | API nativa `/v1`; `/openai/v1` preview | Bearer | Organizzazione (chiave su workspace) | Sì (`mistral-embed`, Clipstral) | Preview |
| Groq | OpenAI Chat/Responses | Bearer | Organizzazione | Non elencati | Quasi completa |
| OpenRouter | Responses; Chat; Anthropic Messages | Bearer | Globale (rate); cap/budget per chiave | Sì | Sì + Anthropic |
| Ollama | API locale; OpenAI; Anthropic subset | Nessuna in locale; API key in cloud | Locale (hardware); cloud non verificato | Sì | Subset |
| LM Studio | REST locale; OpenAI; Anthropic | Nessuna di default; token opzionali | Locale (hardware) | Sì | Subset |
| OpenAI-compatible generico | Chat Completions | Variabile | Variabile | Variabile | Per definizione, parziale |

## 2. Profili dei provider

### 2.1 OpenAI

- **API e auth**: base `https://api.openai.com/v1`; `POST /v1/responses` è l'interfaccia raccomandata, `POST /v1/chat/completions` resta supportata; `Authorization: Bearer $OPENAI_API_KEY`, header opzionali `OpenAI-Organization` e `OpenAI-Project`. [O1][O8]
- **Modelli e capacità**: GPT-6.3 Astra (flagship), 6.2 Sol, 6.1 Terra, 6 Luna; testo+immagini in input, vision, output testo; embedding `text-embedding-3-small` (1536 dim) e `-large` (3072 dim, 8192 token input); famiglie audio, immagini, realtime. [O3][O7]
- **Streaming/tool/structured**: SSE con eventi semantici (`response.output_text.delta`, `response.completed`); tool calling con JSON Schema e `strict`; custom tool e grammar; structured output con `text.format` JSON Schema (gestire `refusal` e `incomplete`); JSON mode per modelli più vecchi. [O4][O5][O6]
- **Compatibilità**: GPT-6 Astra e GPT-6.1 Sol richiedono Responses per il tool calling; Chat Completions resta il denominatore comune degli "OpenAI-compatible", non Responses. [O4][O6]
- **Limiti**: per organizzazione e progetto; tier Free/Build/Launch/Grow; header `x-ratelimit-*` e `Retry-After`; 429 con codici `rate_limit_exceeded`, `slow_down`, `credit_balance_exhausted`, `project_spend_limit_exceeded`, `organization_spend_limit_exceeded`; 503 `server_is_overloaded`; l'accesso al modello è separato dai limiti (può dare 403). [O1]
- **Prezzi (snapshot, $/1M short context)**: Astra 8/40, Sol 2/10, Terra 1/5, Luna 0.10/0.50; sopra 272K token valgono tariffe long-context; embedding 3-small 0.02, 3-large 0.13. [O2]
- **Note**: dopo l'avvio dello stream gli errori possono arrivare come evento; non rigiocare automaticamente dopo aver consumato output. [O1][O6]

### 2.2 Anthropic

- **API e auth**: base `https://api.anthropic.com`; `POST /v1/messages`; `Authorization: Bearer` oppure `x-api-key` (uno solo); `anthropic-version` obbligatorio; chiave org-scoped richiede `anthropic-workspace-id`. [A1][A10]
- **Modelli**: Fable 5.2, Opus 5.5, Sonnet 5.5, Haiku 5.5; 1M token di contesto e 128K output; input testo+immagini, vision, tool use, thinking adattivo. [A4]
- **Streaming/tool/structured**: SSE con eventi tipizzati (`message_start`, `content_block_delta`, `message_delta`, `message_stop`, `ping`, `error`); tool client/server, strict tool use, parallel tool use; structured output via `output_config.format` JSON Schema. [A5][A6][A7]
- **Embeddings**: nessun modello proprietario; la documentazione rimanda a Voyage AI (MongoDB) e ad altri vendor. Non usare Anthropic per la ricerca semantica. [A8]
- **Limiti**: per organizzazione; tier Start/Build/Scale/Custom; token bucket RPM/ITPM/OTPM, ITPM cache-aware, ramp limit; 429 con `retry-after` (tranne spend cap, codice `enforced_spend_limit_reached`); 529 overloaded; header `anthropic-ratelimit-*` e `x-should-retry`; 401/402/403/413/529. [A2][A9]
- **Chiavi**: personal/service account/workspace legacy; scope workspace o organizzazione; scadenza 3h/1g/7g/30g/data custom/never; disable e delete; IP allowlist in beta. I limiti di workspace possono solo abbassare il tetto org: chiavi della stessa org non aggiungono capacità. [A10][A2]
- **Prezzi (snapshot)**: Fable 5.2 8/40, Opus 5.5 4/20, Sonnet 5.5 2/10, Haiku 5.5 da 0.10/0.50; cache write/read e batch -50%; nessun free tier. [A3]
- **Note**: gli endpoint "Anthropic-compatible" di terzi sono bridge parziali; i blocchi `thinking` e `tool_result` vanno restituiti esattamente e non modificati. [A9][A6][R1][OLL3]

### 2.3 Google Gemini

- **API**: Gemini Developer API su `https://generativelanguage.googleapis.com`; **Interactions API** `POST /v1beta/interactions` è GA da giugno 2026 e raccomandata (stato server con `previous_interaction_id`, `background`, step osservabili); `generateContent` è legacy ma pienamente supportata; l'OpenAI-compat è su `/v1beta/openai/`. [G5][G10][G3]
- **Auth**: `x-goog-api-key` in nativa, Bearer in OpenAI-compat; chiavi standard vs authorization (legate a un service account; nuove chiavi auth dal 28/05/2026; le standard non ristrette vengono rifiutate). [G4][G3]
- **Modelli**: Gemini 4 Carbon/Neon/Helium/Hydrogen, 3.8 Flash; embedding `gemini-embedding-2` (multimodale) e `gemini-embedding-001` (testo); spazi di embedding tra versioni incompatibili. [G2][G8][G9]
- **Streaming/tool/structured**: SSE/`streamGenerateContent`; function calling con `tool_choice` auto/any/none/validated, `defer_loading` e tool search, built-in `google_search`; structured output con `response_format` JSON Schema; multimodale testo/immagini/audio/video/PDF. [G6][G7][G8]
- **Limiti**: per progetto, **non per API key**; RPM/TPM/RPD più limiti di spesa rolling 10 min; 429 `RESOURCE_EXHAUSTED`; tier Free/T1/T2/T3; batch separato; priorità 0.3x; RPD reset a mezzanotte Pacific. Chiavi dello stesso progetto condividono; progetti distinti aggiungono capacità. [G1]
- **Retention**: Interactions salva di default (`store=true`: 55 giorni paid, 1 giorno free); usare `store=false` se non serve lo stato server; per audit per-request, IAM e VPC-SC la doc rimanda a Gemini platform/Vertex (`aiplatform.googleapis.com`). [G5][G4][X6]
- **Prezzi (snapshot, $/1M standard)**: Carbon 4/20, Neon 3/15, Helium 1.50/7.50, Hydrogen 1.50/7.50; batch -50%; grounding/search extra. [G2]
- **Note**: OpenAI-compat dichiarata beta; le feature Gemini-specifiche passano da `extra_body`. Per un adapter completo usare l'API nativa. [G3]

### 2.4 DeepSeek

- **API e auth**: base OpenAI `https://api.deepseek.com`; base Anthropic `https://api.deepseek.com/anthropic`; Bearer. [D1]
- **Modelli**: `deepseek-flash` (V4.1-Flash-1214) e `deepseek-v4-pro` (V4-Pro-0813); 1M contesto, 384K output; thinking di default; JSON output, tool calls, Responses API, Anthropic API; vision solo su Flash; FIM solo in non-thinking. [D1]
- **Limiti**: concorrenza per account (2500 Flash / 500 Pro), **indipendente dalla chiave**; 429; `user_id` per isolamento; keep-alive con SSE comment/righe vuote; 10 minuti senza inizio inferenza → chiusura; 401/402/429/500/503/504. [D2][D3]
- **Prezzi (snapshot)**: Flash $0.15/$0.60 (cache miss, off-peak) e $0.30/$1.20 (peak); Pro $0.66/$1.98 off-peak e $1.32/$3.96 peak; cache hit $0.003/$0.022; peak UTC 01–04 e 06–10 lun–ven. [D1]
- **Note**: più chiavi sullo stesso account non aumentano la concorrenza; 402 è saldo insufficiente e non va ritentato. [D2][D3]

### 2.5 Mistral

- **API e auth**: nativa `https://api.mistral.ai/v1` (chat, responses, embeddings, models, OCR, audio, batch); OpenAI-compat `https://api.mistral.ai/openai/v1` (public preview); Bearer. [M1][M7][M4]
- **Modelli**: Mistral 5 Nano/Flash, Large 4, Medium 3.5, Small 4, Devstral 2.0, Magistral, Codestral, Voxtral; embedding `mistral-embed` e Clipstral multimodale; catalogo completo su [M9], prezzi su [M8]. [M9][M2][M4]
- **Streaming/tool/structured**: chat e streaming; function calling con `tool_choice` auto/any/none e `parallel_tool_calls`; structured output `response_format` JSON Schema `strict`; vision; embeddings; OCR/audio; Responses API; batch. [M1][M2][M3][M4]
- **Limiti**: per Organization (TPM e RPS per modello; audio secondi; OCR pagine); le chiavi sono scoped al Workspace ma contano sui limiti dell'Organization; limiti di spesa per org/workspace/utente/chiave; free mode senza API (402, code 2314). [M5][M6]
- **Chiavi**: workspace, scadenza, scope connettori, policy di scadenza, spend limit per chiave; la chiave completa è mostrata una sola volta; rotazione = nuova chiave + delete della vecchia. [M6]
- **OpenAI-compat**: differenze note: 401/500 in formato nativo `detail`, `name` ignorato; preview. [M1]
- **Prezzi**: non riportati qui (pagina dinamica); usare [M8] e [M9]. [M8][M9]

### 2.6 Groq

- **API e auth**: `https://api.groq.com/openai/v1`, Bearer `GROQ_API_KEY`; OpenAI-compat "mostly"; Responses API supportata; non supportati in Chat: `logprobs`, `logit_bias`, `top_logprobs`, `messages[].name`; `N` deve essere 1; temperatura 0 → 1e-8. [Q2]
- **Modelli**: GPT-OSS 120B/20B, Llama 3.1 8B/3.3 70B, Whisper; es. GPT-OSS 120B $0.33/$0.71 per 1M, 20B $0.17/$0.36; contesto 131K, output 65K; limiti developer plan 250K TPM / 1K RPM. [Q3]
- **Capacità**: streaming, tool use, structured output (strict solo su modelli selezionati; best-effort di default), reasoning, vision/OCR, TTS/STT, prompt caching; embeddings non elencati nella documentazione consultata (non assumere disponibilità). [Q5][Q6][Q3]
- **Limiti**: per organizzazione, non per utente; RPM/RPD/TPM/TPD/ASH/ASD, ITPM/OTPM; limiti esatti in console; i cached token non contano; 429; 401/403/413/422; custom 498 (flex capacity) e 499 (cancelled); 5xx. [Q1][Q4]
- **Note**: `Retry-After` non è documentato nelle pagine consultate → backoff esponenziale e jitter; chiavi della stessa org condividono i limiti. [Q1] (non verificato: presenza header)

### 2.7 OpenRouter

- **API e auth**: `https://openrouter.ai/api/v1`; endpoint di riferimento `/responses`; OpenAI SDK; Anthropic-compat `/api/v1/messages` (base `https://openrouter.ai/api`); embeddings, immagini, audio, video, batch; Bearer. [R1]
- **Modelli**: catalogo ampio e multi-provider; capacità e prezzo variano per modello **e** per provider; `models` array per fallback di modello; `fallbacks` su Messages; si paga il modello effettivamente usato; un fallback da `:free` a paid è possibile. [R1][R3]
- **Capacità**: streaming, tool calling, structured output, vision ed embedding dipendono dal modello/provider scelto; l'API li espone, ma la garanzia è del modello, non del gateway. [R1][R2]
- **Limiti**: tre classi: credito (402: saldo, cap per chiave, in-flight budget), budget (403: guardrail/workspace/chiave), rate (429: free RPM/RPD, key management, per-IP, nuovi account, DDoS); **chiavi/account aggiuntivi non aumentano i rate limit** (capacità globale); per-key cap e budget sì. [R2]
- **Errori**: 402 con `metadata.limit_source`/`remedy_hint` e `Retry-After` per l'in-flight; 403 con `resets_at`; 429 può essere OpenRouter o upstream; errori mid-stream come SSE con `finish_reason: "error"`; `Retry-After` quando disponibile. [R2]
- **Note**: utile come gateway di fallback tra modelli/provider, ma non sostituisce il controllo locale di capability, budget e sicurezza; BYOK e budget per chiave sono i suoi punti forti. [R2]

### 2.8 Ollama

- **API e auth**: locale `http://localhost:11434`, API locale **senza autenticazione**; cloud `https://ollama.com/api` e `/v1` con `OLLAMA_API_KEY`; il server locale ignora la chiave (placeholder). [OLL2]
- **Compat**: OpenAI `/v1/chat/completions`, `/v1/responses` (solo stateless), `/v1/embeddings`, `/v1/models`, audio; Anthropic `/v1/messages` (subset). [OLL1][OLL3]
- **Capacità**: streaming, tool (senza `tool_choice`), JSON mode/`response_format`, vision base64 (no image URL in chat compat), reasoning/thinking, embedding, TTS/STT; niente Responses stateful né replay custom/freeform tool nel cloud; `num_ctx` via Modelfile; conteggi token approssimativi. [OLL1][OLL3]
- **Limiti**: locali = hardware e concorrenza locale, nessun rate limit provider; cloud = chiave e quote non pubblicate nelle pagine consultate (non verificato); nessuna multi-tenancy per chiave. [OLL2]
- **Sicurezza**: se esposto in rete, l'endpoint locale senza auth è un rischio; bind su loopback o reverse proxy con auth. [OLL2]
- **Prezzi**: locale = costo hardware; cloud da verificare (non verificato).

### 2.9 LM Studio

- **API**: locale `http://localhost:1234/v1`; OpenAI `/v1/models`, `/v1/responses`, `/v1/chat/completions`, `/v1/embeddings`, `/v1/completions`; REST `/api/v1`; Anthropic compat. [LS1]
- **Auth**: **nessuna di default**; dalla 0.4.0 token API opzionali con permessi, Bearer, attivabili in Server Settings. [LS2]
- **Capacità**: streaming, structured output con JSON Schema (grammar llama.cpp per GGUF, Outlines per MLX), tool use, vision, Responses; non tutti i modelli sono capaci (modelli piccoli possono fallire parsing/JSON). [LS3][LS4]
- **Limiti**: locali (hardware, contesto, modello caricato); nessun rate limit/billing provider; token API per-app; esposizione di rete da controllare. [LS2]
- **Prezzi/licenza**: locale; condizioni d'uso commerciale da verificare (non verificato).

### 2.10 Provider OpenAI-compatible generici

- **Minimo comune denominatore**: Chat Completions. Esempi verificati di scostamenti: Groq (campi non supportati), Mistral `/openai` (preview, errori in formato nativo), Gemini `/openai` (beta, `extra_body`), Ollama (no `tool_choice`, no stateful), LM Studio (capability per modello), OpenRouter (dipende dal modello). [Q2][M1][G3][OLL1][LS3][R1]
- **Conseguenza**: adapter `openai_chat` con capability flag e test di contratto; non dedurre capability dal nome del modello; probe e sincronizzazione catalogo con TTL; usare `responses` o l'API nativa solo se dichiarati e verificati. [O4][G5]
- **Altri**: Together, DeepSeek, OpenRouter, vLLM/llama.cpp self-hosted (questi ultimi non verificati in dettaglio). [X3][D1]

## 3. Altri provider e gateway emersi

| Realtà | Perché rilevante | Auth / integrazione | Note |
|---|---|---|---|
| Azure OpenAI | Enterprise, deployment dedicati | `api-key` header o Microsoft Entra ID Bearer; URL con `deployments/{id}` e `?api-version=` | Non è drop-in con `base_url` OpenAI: servono deployment e versione API. [X1] |
| AWS Bedrock | Modelli di più vendor via IAM | SigV4, ruoli e credenziali temporanee; policy IAM | Nessuna API key nel senso usuale: l'adapter usa la credential chain AWS, non il keyring. [X2] |
| Gemini platform (Vertex) | IAM, audit per-request, VPC-SC | ADC/IAM su `aiplatform.googleapis.com` | La doc Gemini la indica per chi ha requisiti di audit/governance. [G4][X6] |
| Together AI | Modelli open-weight serverless | OpenAI-compatible | Utile per modelli open-weight specifici; il confronto con OpenRouter/Groq va fatto sui singoli modelli. [X3] |
| LiteLLM | Gateway self-hosted | Master key, virtual keys, Postgres, budget, rate limit, spend tracking, `allowed_ips` | Alternativa "build vs buy" per il provider manager; da valutare per fase avanzata, non per l'MVP. [X5] |
| Cerebras, xAI/Grok, Cohere | Candidate | Cerebras: solo quickstart aperto (contenuto non renderizzato); xAI reindirizza a `docs.grok.com`; Cohere ha restituito 404 | Non inseriti nella matrice finché non verificati. [X4] |

## 4. Architettura: adapter, modello canonico, pool

### 4.1 Adapter e modello canonico

- **Entità**: `Provider` (endpoint logico, dialetto, schema di auth, capability di famiglia), `Model` (id remoto, capability, contesto, output, pricing versionato), `Credential` (riferimento al segreto, hint, quota group, limiti), `QuotaGroup` (dominio di quota condiviso), `Lease` (prenotazione di capacità).
- **Interfaccia adapter**: `chat`/`stream`, `embed`, `listModels`, `probe`; il resto (scheduling, budget, audit) sta fuori. Ogni adapter traduce request/response dal modello canonico e **fallisce chiuso** se una capability richiesta non è dichiarata.
- **Dialetti**: `openai_chat`, `openai_responses`, `anthropic_messages`, `gemini_interactions`, `gemini_generate_content`, più i bridge `openai_compat`/`anthropic_compat` per Ollama, LM Studio, OpenRouter, Mistral `/openai`, Groq, DeepSeek. La scelta del dialetto è per provider/modello, non globale.
- **Modello canonico**: messaggi con blocchi (`text`, `image`, `tool_call`, `tool_result`, `reasoning`), tool schema JSON, schema di output, eventi di stream canonici (`text.delta`, `reasoning.delta`, `tool_call.start/delta/done`, `usage`, `done`, `refusal`, `error`) e `finish_reason` normalizzato. `usage` distingue input, output, cached, reasoning.
- **Blocchi opachi**: la storia canonica conserva un campo `provider_state` per turno (es. thinking Anthropic, reasoning item OpenAI, thought signature Gemini). Va reinviato solo allo stesso provider/dialetto; mai tradotto o riprodotto su un altro. [A9][O4][G3]
- **Endpoint e sicurezza di rete**: template per provider con default e override amministrativo; HTTPS con validazione certificati; HTTP solo loopback (Ollama/LM Studio); allowlist host; nessun redirect cross-origin con header di auth; timeout, proxy e CA configurabili.
- **Capability**: flag per modello (`streaming`, `tools`, `parallel_tools`, `structured_json_schema`, `structured_json_object`, `vision`, `audio`, `embeddings`, `reasoning`, `prompt_cache`, `stateful`, `max_context`, `max_output`). Fonte: catalogo del provider + probe + test di contratto; TTL e data di verifica. Ignoto = non supportato.
- **Pricing**: snapshot versionati per provider/modello (`effective_date`, tariffe input/output/cache, regole long-context, peak/off-peak, batch); il costo stimato serve per prenotare, quello consuntivo viene da `usage` e dal listino. Mai hardcodare i prezzi nel codice.
- **Token**: non esiste un tokenizer unico; usare `usage` del provider per il consuntivo e `countTokens` dove disponibile; la stima pre-request è solo per la prenotazione del budget.

### 4.2 Pool multi-chiave: prima il `quota_group`, poi la chiave

| Provider | Dominio di quota | Effetto di una chiave in più |
|---|---|---|
| OpenAI | Organizzazione e progetto | Stesso progetto/org: condivide; progetto/org distinti: può aggiungere capacità (verificare in console) [O1] |
| Anthropic | Organizzazione | Stessa org: condivide; workspace può solo abbassare; org distinte aggiungono [A2][A10] |
| Gemini | Progetto | Stesso progetto: condivide; progetto distinto aggiunge [G1][G4] |
| DeepSeek | Account (concorrenza) | Stesso account: condivide; account distinti aggiungono [D2] |
| Mistral | Organizzazione | Stessa org: condivide (anche tra workspace); la chiave può avere spend limit [M5][M6] |
| Groq | Organizzazione | Stessa org: condivide [Q1] |
| OpenRouter | Rate globale; credito/budget per chiave | Chiavi/account extra non aumentano i rate; cap e budget per chiave sì [R2] |
| Ollama/LM Studio | Locale | Nessun pool provider: la capacità è hardware/concorrenza locale |
| Azure/Bedrock/Vertex | Deployment/progetto/regione + IAM | Dipende da deployment, quota e regione; non è un pool di API key |

- **Regola**: il tetto effettivo è `min(limite della chiave, limite del quota_group)` per RPM, TPM, concorrenza e budget. Il pool serve per **disponibilità** (failover su chiave/org diversa), **isolamento** (chiavi per ambiente/workspace), **rotazione** e **attribuzione dei costi**; non per aggirare i limiti. Non creare account/org multiple per eludere le quote: oltre al rischio di violazione dei termini d'uso, OpenRouter dichiara esplicitamente che non aumentano i rate limit. [R2]
- **Metadati chiave**: `id`, provider, etichetta, `secret_ref`, hint mascherato, fingerprint, `quota_group`, priorità, peso, limiti (RPM/TPM/concorrenza), budget e periodo, stato, scadenza, cooldown, `last_used_at`.

### 4.3 Scheduling: lease, round robin, sticky, priorità, budget

- **Filtro di eleggibilità**: chiave abilitata, non scaduta, non in cooldown, con permesso sul modello, budget residuo, lease disponibile, capacità del gruppo. Poi scelta tra priorità (primaria/secondaria), weighted smooth round-robin, o chiave sticky se la sessione la richiede.
- **Lease**: prenotazione con TTL e heartbeat; `tokens_reserved = stima_input + max_output`; lease sulla chiave **e** sul gruppo; rilascio a fine stream; riconciliazione con `usage` reale; scadenza automatica su crash. In multi-processo la prenotazione atomica va su DB (o lock distribuito); in MVP può essere in-memory con persistenza minima.
- **Token bucket**: per chiave e per gruppo; aggiornato anche dagli header del provider (`x-ratelimit-*`, `anthropic-ratelimit-*`); il consuntivo corregge la stima; i cached token non vanno contati dove il provider non li conta (es. Groq, ITPM Anthropic). [O1][A2][Q1]
- **Concorrenza**: semaforo per chiave e per gruppo per DeepSeek (limite account), provider locali e limiti di connessione; il lease copre l'intera durata dello stream.
- **Budget**: ledger `spent + reserved` per provider, chiave, gruppo, task e utente; preflight con listino versionato; hard stop o alert; riconciliazione a fine richiesta; i limiti lato provider (OpenAI/Anthropic spend limit, OpenRouter cap/budget, Mistral spend limit) sono la seconda barriera, non l'unica. [O1][A2][R2][M6]
- **Sticky**: affinità per conversazione/task per cache e continuità; TTL; invalidazione su errore della chiave o cambio modello. La cache condivisa tra chiavi nella stessa org non è garantita: non farci affidamento.
- **Fairness**: classi interattiva/batch, riserva di headroom per l'interattivo, limite di tentativi per richiesta, jitter; niente retry storm.

### 4.4 Errori, cooldown, circuit breaker, Retry-After

| Classe | Esempi | Azione | Failover? |
|---|---|---|---|
| 400/413/422 | richiesta o contesto non valido | nessun retry; correggere/compattare | No (salvo model fallback esplicito) |
| 401 | chiave malformata/revocata/scaduta | marcare la chiave `invalid` e disabilitarla; evento di audit | Sì, su altra chiave/provider |
| 402 | DeepSeek saldo, OpenRouter credito, Mistral free mode | non ritentare; disabilitare la chiave o fermare il budget | Solo se un'altra chiave ha credito |
| 403 | permesso modello/workspace/regione, budget OpenRouter, IAM | marcare chiave+modello; non cancellare la chiave | Sì, se policy lo consente |
| 404 | modello/endpoint inesistente | marcare il modello; aggiornare catalogo | Solo via model fallback |
| 429 | rate limit, quota, spend cap | `Retry-After` se presente, altrimenti exp+jitter; cooldown chiave/gruppo | Sì, su chiave/gruppo diverso; se il limite è globale, backoff |
| 408/5xx/529/503/498 | timeout, overload, capacity | backoff con jitter; circuit breaker | Sì, se pre-stream |
| Rifiuto/filtro contenuto | safety, moderation | superficie all'utente; nessun bypass | **No** |
| 499/cancel | richiesta annullata | stop, rilascio lease | No |
| Rete/TLS | connessione, handshake | retry pre-stream con idempotency key | Sì, pre-stream |

- **Retry-After**: interpretare secondi o data HTTP; limitare il wait al deadline; se il wait supera il deadline, fallire subito e rilasciare il lease. OpenAI e Anthropic lo documentano; OpenRouter quando disponibile; Gemini/Groq non lo documentano in modo esplicito → fallback esponenziale (non verificato per Groq). [O1][A2][R2][G1][Q4]
- **Circuit breaker** per provider, modello e chiave: soglie di errore, open con durata, half-open con probe; separare rate-limit (cooldown breve) da errori server (breaker) e auth (disabilitazione). Un 403 non è un 401: non bruciare la chiave.
- **Streaming failover**: solo prima del primo delta utile. Dopo il primo contenuto non si rigioca automaticamente (OpenAI lo sconsiglia esplicitamente; OpenRouter e Anthropic possono emettere errori dentro lo stream); si mostra l'interruzione o si offre una ripresa esplicita. [O1][O6][A5][A9][R2]
- **Ripresa**: OpenAI può riprendere da `previous_response_id`/cursore in background, Anthropic ha strategie di continuazione, ma non sono equivalenti né portabili; non farne la base del failover. I tool già eseguiti non vanno rieseguiti: checkpoint e idempotenza. [O6][A5]
- **Failover cross-provider**: solo per errori di disponibilità/limite e solo tra modelli capability-compatible; storia canonica ri-renderizzata; nessuno stato nativo riusato; policy esplicita per task (`allow_model_fallback`); mai su rifiuto di contenuto. Loggare la decisione e il modello effettivo.
- **Error shape**: ogni adapter normalizza gli errori; non assumere `error.code`. Mistral può rispondere `{"detail": ...}`; Gemini usa `RESOURCE_EXHAUSTED`; Groq ha 498/499; OpenRouter ha `metadata.limit_source`; Anthropic ha `type`/`error.details.error_code`. [M1][G1][Q4][R2][A9]

## 5. Credenziali: dal keyring al client

### 5.1 Nessun segreto in log o configurazione

- **Config**: solo `secret_ref` (es. `vault:<id>` o `keyring:<install>:<credential>`), mai il valore. Export, backup e diagnostica escludono i segreti; import richiede re-inserimento.
- **Log**: allowlist di campi; redazione di `Authorization`, `x-api-key`, `api-key`, `x-goog-api-key`, `key` in query, cookie, `Set-Cookie`; mai header o body completi; gli errori upstream vengono sanificati prima del log; correlazione con `request_id`/provider request id. OWASP Logging elenca token, chiavi, password, query sensibili tra i dati da escludere. [K2]
- **Env**: non è un vault: OWASP Secrets Management cita process listing, ereditarietà dei figli, crash dump e log diagnostici; usarla solo per dev/CI con opt-in esplicito, non come storage primario né per i plugin. [K1]
- **Memoria**: evitare stringhe immutabili per i segreti; buffer mutabili e azzeramento best-effort; disabilitare core dump; `mlock`/`VirtualLock` dove disponibile; in runtime managed l'azzeramento non è garantito — ridurre la finestra e isolare le operazioni in un helper se serve. [K1]
- **UI**: hint mascherato (es. `••••••••abcd`), mai la chiave completa dopo la creazione; copia una sola volta; nessuna chiave in URL, clipboard persistente, screenshot o telemetria.

### 5.2 Cifratura a riposo

- **Envelope**: DEK casuale a 256 bit per segreto (o per vault) con AES-256-GCM; ciphertext, nonce e `kek_version` in tabella separata; KEK nel keyring OS o derivata da passphrase; il DB non contiene mai la KEK. Rotazione: nuova KEK, ri-cifratura, vecchia KEK mantenuta solo per il decrypt transitorio.
- **Alternative**: libsodium sealed box (X25519 + XSalsa20-Poly1305) per cifrare verso la chiave pubblica del backend; la doc avverte che non è post-quantum. Fernet (AES-128-CBC + HMAC-SHA256) con `MultiFernet` per la rotazione, ma è pensato per dati in memoria. Preferire primitive AEAD standard tramite libreria verificata, mai crittografia fatta in casa. [K11][K10]
- **Database**: SQLCipher (AES-256, cross-platform) è un'opzione di difesa in profondità per l'intero DB; non sostituisce il vault dei segreti. [K12]
- **Permessi e backup**: directory `0700`, file `0600`; backup cifrati; niente segreti in chiaro in snapshot, dump, cache o file temporanei.
- **Fallback passphrase**: Argon2id con salt casuale, parametri RFC 9106; la passphrase non viene salvata; vault bloccato finché non viene sbloccato. [K10]

### 5.3 Keyring OS, fallback e limiti headless

- **Linux/Fedora**: Secret Service via D-Bus (GNOME Keyring; KWallet su KDE) tramite `keyring`/`secretstorage`; in headless serve solo D-Bus, ma bisogna avviare `gnome-keyring-daemon --unlock` e restare nella stessa sessione D-Bus; in container spesso serve `--privileged` e `dbus-run-session`. Un servizio di sistema che parte al boot può non avere il keyring sbloccato. [K4][K8]
- **Windows**: Credential Manager (`CredWriteW`/`CredReadW`, credenziali per utente) supportato da `keyring` come "Windows Credential Locker"; attenzione ai contesti servizio/system. [K5][K6][K4]
- **macOS**: Keychain via Security framework; `keyring` la supporta. Attenzione: qualsiasi script/app che usa lo stesso eseguibile Python può accedere ai segreti senza prompt, a meno di modificare le ACL in Keychain Access; per un'app distribuita servono firma e access group. [K7][K4]
- **Android**: Android Keystore è il posto giusto per i **token di sessione del client**, non per le provider key (che restano sul backend). [K9]
- **Fallback espliciti**: (a) passphrase + vault cifrato; (b) secret manager esterno/KMS; (c) env solo in dev, con warning e audit. Se il keyring non è disponibile: modalità degradata dichiarata in UI/health, audit, nessun salvataggio in chiaro. Il keyring protegge da copie del DB, backup e altri utenti; non da malware che gira come lo stesso utente. [K1][K4]

### 5.4 Backend vs client mobile

- **Provider key solo sul backend**. Desktop e Android non ricevono mai `sk-...`/`AIza...`; ricevono un token di sessione del backend (breve, revocabile, con refresh) e parlano solo con l'API mYagent.
- **Android**: il token di sessione va in storage protetto da Android Keystore; nessuna chiave in APK, `SharedPreferences`, log o backup; nessuna chiamata diretta ai provider. [K9]
- **Admin**: creazione/rotazione delle provider key solo da canale admin autenticato (locale o remoto via TLS/VPN), con step-up; la UI mostra solo hint e stato. Il backend non espone mai il segreto via API, nemmeno all'admin dopo la creazione.
- **Backend come servizio**: se gira come utente di servizio senza sessione grafica, il keyring può non essere disponibile: progettare fin dall'inizio il fallback (passphrase all'avvio o secret manager), non scoprirlo in produzione. [K4]

### 5.5 Rotazione, audit, masking

- **Rotazione dual-credential**: creare la nuova chiave dal provider, aggiungerla come secondaria, testarla, promuoverla, poi disabilitare/eliminare la vecchia; per provider a credenziale singola usare una procedura orchestrata con verifica. [K1]
- **Scadenze**: registrare `expires_at`; reminder prima della scadenza; Anthropic/Mistral supportano esplicitamente la scadenza; per gli altri verificare in console. [A10][M6]
- **Leak response**: revoca immediata, nuova chiave, audit dell'uso, controllo dei bill; Gemini ha una checklist dedicata. [G4][A10]
- **Audit**: eventi per creazione, modifica, rotazione, revoca, test, uso (esito, modello, costo), errori auth, reveal; attore, timestamp, `request_id`, esito; nessun valore segreto. OWASP raccomanda audit di accessi, modifiche e rotazioni. [K1]
- **Masking**: hint + label + fingerprint; il fingerprint (hash con pepper) serve solo per deduplica/riconoscimento; non è un segreto ma non va esposto senza necessità. Dopo la creazione non si mostra più la chiave.

### 5.6 Plugin, agenti e superficie di esposizione

- **Broker**: plugin e agenti chiamano `provider_manager.complete(...)`; non ricevono chiavi, non leggono il keyring, non ereditano env con segreti, non possono cambiare `base_url` o aggiungere header di auth. L'allowlist degli host è amministrativa.
- **Prompt injection e tool abuse**: un agente non deve poter esfiltrare ciò che non ha; ma può essere indotto a chiamare tool che espongono dati. Servono autorizzazione dei tool fuori dal contesto dell'agente, minacce di esfiltrazione e budget (Denial of Wallet). [K3]
- **Plugin di terze parti**: trattare come codice non fidato; namespace di credenziali separato per i tool (non riusare le provider key), quota e budget per plugin, audit, sandbox; nessun segreto in prompt, memoria o log.
- **Casi limite**: tool che richiedono una chiave propria (es. API esterne) usano un secondo modello di credenziali con scope e policy distinti; non condividere il vault dei provider.

## 6. Modello dati e API (proposta)

**Tabelle principali** (i segreti non compaiono mai nelle tabelle di configurazione):

| Tabella | Campi chiave |
|---|---|
| `providers` | `id`, `kind`, `name`, `base_url`, `dialect`, `auth_scheme`, `enabled`, `config_json`, `created_at`, `updated_at` |
| `provider_models` | `id`, `provider_id`, `remote_id`, `capabilities`, `context_window`, `max_output`, `price_version`, `enabled`, `discovered_at`, `source` |
| `credentials` | `id`, `provider_id`, `label`, `secret_ref`, `secret_hint`, `fingerprint`, `quota_group_id`, `priority`, `weight`, `max_rpm`, `max_tpm`, `max_concurrency`, `budget_limit`, `budget_period`, `status`, `expires_at`, `cooldown_until`, `last_used_at`, `rotated_from` |
| `credential_secrets` | `credential_id`, `alg`, `nonce`, `ciphertext`, `kek_version`, `created_at` |
| `quota_groups` | `id`, `provider_id`, `scope_key`, `max_rpm`, `max_tpm`, `max_concurrency`, `budget_limit`, `notes` |
| `credential_leases` | `id`, `credential_id`, `request_id`, `reserved_tokens`, `state`, `expires_at` |
| `budget_ledger` | `scope`, `scope_id`, `period`, `spent_usd`, `reserved_usd`, `updated_at` |
| `usage_events` | `id`, `request_id`, `provider_id`, `model_id`, `credential_id`, `tokens`, `cost_estimate`, `latency_ms`, `status`, `error_class`, `occurred_at` |
| `pricing_snapshots` | `provider_id`, `model_id`, `effective_date`, `rates_json`, `source_url` |
| `audit_events` | `id`, `actor`, `action`, `target_type`, `target_id`, `metadata_redacted`, `created_at` |

**API amministrativa** (autenticata, TLS, step-up per scritture sensibili):

- `GET/POST /api/v1/credentials`: POST scrive il segreto una sola volta, restituisce `id` + hint; GET elenca solo hint/stato.
- `PATCH /api/v1/credentials/{id}`: metadati e limiti; `POST .../rotate`: nuovo segreto; `DELETE .../{id}`: revoca locale (la revoca lato provider resta un'azione separata); `POST .../test`: probe di connettività/capability senza restituire il segreto.
- `GET/POST /api/v1/providers`, `POST /api/v1/providers/{id}/sync`; `GET /api/v1/models` (capability e stato); `GET /api/v1/usage`, `GET /api/v1/audit`, `GET /api/v1/health`.

**API runtime**: il client chiama solo il backend (`POST /api/v1/chat` o l'API agenti, con SSE); il backend sceglie provider/modello tramite alias logico e restituisce `model_used` e `request_id`; idempotency key per i retry pre-stream. Nessuna risposta contiene segreti o `secret_ref`.

## 7. Raccomandazioni: MVP e fase avanzata

**MVP (Fedora, backend singolo, uso personale)**

1. Adapter nativi per OpenAI (Responses + Chat), Anthropic Messages, Gemini (Interactions; `generateContent` come fallback), DeepSeek, Mistral, Groq, OpenRouter; adapter `openai_compat` per Ollama e LM Studio; capability esplicite e test di contratto con mock.
2. Vault: KEK nel keyring OS, DEK per segreto, AES-256-GCM in `credential_secrets`; fallback passphrase Argon2id; stato keyring visibile; nessun plaintext.
3. Pool: `quota_group`, priorità/round-robin pesato, sticky, lease, token bucket per chiave e gruppo, budget base, cooldown, circuit breaker, `Retry-After`, tassonomia 401/402/403/429/5xx, failover pre-stream; nessun replay mid-stream.
4. Sicurezza: chiavi solo backend; masking; audit; redazione log; plugin senza accesso; allowlist host; niente env per i segreti in produzione.
5. Embedding: almeno OpenAI e Gemini (Mistral come alternativa); Anthropic escluso per gli embedding.

**Fase avanzata**

- Lease distribuiti su DB, fair queuing interattivo/batch, budget per task/utente, quote di gruppo multi-tenant, pricing sync con revisione umana.
- Fallback cross-provider dichiarato e capability-aware, ripresa stream esplicita, checkpoint dei tool.
- Vault esterno/KMS, secret manager, rotazione automatizzata solo dove le API amministrative la supportano (Anthropic Admin API per inventario/scadenza; Mistral Admin API; per OpenAI/Gemini verificare i permessi), SIEM.
- Token di sessione mobile con attestazione, keyring nativi per desktop, plugin sandbox con quota e credenziali separate, test di abuso e red-team.

**Da evitare nell'MVP**: chiavi sui client; plugin che leggono il vault; failover automatico su rifiuti di contenuto; account/org multiple per aggirare le quote; replay trasparente di stream già iniziati; dipendenza da un unico tokenizer o da cache condivise tra chiavi.

## 8. Limiti, rischi e punti non verificati

- **Prezzi e limiti** sono snapshot al 2026-12-20 e cambiano; i numeri qui riportati vanno rivisti a ogni release. Modelli, alias (`-latest`) e date di retirement possono cambiare: fissare gli ID e monitorare le deprecazioni.
- **OpenAI**: la separazione effettiva tra limiti di progetto e di organizzazione va verificata nella console del proprio account; non ho potuto testare account reali. [O1]
- **Groq**: `Retry-After` non documentato; limiti per-modello variano; strict structured output solo su alcuni modelli. [Q1][Q5]
- **Gemini**: OpenAI-compat in beta; retention Interactions da configurare (`store=false`); il passaggio a Gemini platform per audit/IAM è documentato ma non testato. [G3][G5][G4]
- **OpenRouter**: capacità e qualità dipendono dal modello/provider sottostante; i fallback possono cambiare prezzo; non ho verificato i limiti per-modello. [R1][R2][R3]
- **Ollama/LM Studio**: quote e pricing cloud non verificati; licenza/uso commerciale di LM Studio non verificato; l'assenza di auth locale è un rischio se l'endpoint è raggiungibile.
- **Azure/Bedrock/Gemini platform**: verificata solo la superficie di autenticazione, non la parità di feature né i limiti; richiedono adapter e credenziali IAM/Entra/ADC, non il keyring.
- **xAI/Grok, Cohere, Cerebras**: non verificati (contenuto non renderizzato, URL cambiati o 404); non inseriti nella matrice. [X4]
- **Keyring**: disponibilità e sblocco in headless/servizio dipendono dalla distro e dal gestore di sessione; il comportamento varia tra Fedora, ambienti container e utenti di servizio. [K4]
- **Cache tra chiavi**: non verificata; non assumere che chiavi diverse della stessa org condividano la prompt cache.
- **Costi**: i prezzi con long-context, cache, batch, peak/off-peak e tool built-in non sono lineari; il ledger locale va riconciliato con la fattura del provider.

## Fonti

Le URL ufficiali sono state consultate il **2026-12-20**; per i documenti dinamici (prezzi, limiti) vale la data di accesso. K7, K8 e K9 sono pagine ufficiali referenziate ma non testate operativamente: i comportamenti OS citati sono quelli documentati da K4 (per K9 si tratta di una raccomandazione di design, non di un test).

**OpenAI**

- [O1] Rate limits — https://developers.openai.com/api/docs/guides/rate-limits
- [O2] Pricing — https://developers.openai.com/api/docs/pricing
- [O3] Models — https://developers.openai.com/api/docs/models
- [O4] Function calling — https://developers.openai.com/api/docs/guides/function-calling
- [O5] Structured outputs — https://developers.openai.com/api/docs/guides/structured-outputs
- [O6] Streaming — https://developers.openai.com/api/docs/guides/streaming-responses
- [O7] Embeddings — https://developers.openai.com/api/docs/guides/embeddings
- [O8] Quickstart — https://developers.openai.com/api/docs/quickstart

**Anthropic**

- [A1] API overview — https://platform.claude.com/docs/en/api/overview
- [A2] Rate limits — https://platform.claude.com/docs/en/api/rate-limits
- [A3] Pricing — https://platform.claude.com/docs/en/about-claude/pricing
- [A4] Models — https://platform.claude.com/docs/en/models/overview
- [A5] Streaming — https://platform.claude.com/docs/en/build-with-claude/streaming
- [A6] Tool use — https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview
- [A7] Structured outputs — https://platform.claude.com/docs/en/build-with-claude/structured-outputs
- [A8] Embeddings (Voyage AI) — https://platform.claude.com/docs/en/build-with-claude/embeddings
- [A9] Errors — https://platform.claude.com/docs/en/api/errors
- [A10] API keys — https://platform.claude.com/docs/en/manage-claude/api-keys

**Google Gemini**

- [G1] Rate limits — https://aistudio.google.com/docs/rate-limits
- [G2] Pricing — https://aistudio.google.com/docs/pricing
- [G3] OpenAI compatibility — https://aistudio.google.com/docs/openai
- [G4] API keys e sicurezza — https://aistudio.google.com/docs/api-key
- [G5] Interactions API — https://aistudio.google.com/docs/interactions-overview
- [G6] Function calling — https://aistudio.google.com/docs/function-calling
- [G7] Structured output — https://aistudio.google.com/docs/structured-output
- [G8] Embeddings — https://aistudio.google.com/docs/embeddings
- [G9] Models — https://aistudio.google.com/docs/models
- [G10] Gemini API discovery (v1beta) — https://generativelanguage.googleapis.com/$discovery/rest?version=v1beta

**Altri provider**

- [D1] DeepSeek models & pricing — https://api-docs.deepseek.com/quick_start/pricing
- [D2] DeepSeek rate limit & isolation — https://api-docs.deepseek.com/quick_start/rate_limit
- [D3] DeepSeek error codes — https://api-docs.deepseek.com/quick_start/error_codes
- [M1] Mistral chat completions & OpenAI compat — https://docs.mistral.ai/inference/conversations/chat-completion
- [M2] Mistral function calling — https://docs.mistral.ai/inference/conversations/function-calling
- [M3] Mistral structured outputs — https://docs.mistral.ai/inference/conversations/structured-output/custom
- [M4] Mistral embeddings — https://docs.mistral.ai/api/endpoint/embeddings
- [M5] Mistral usage & rate limits — https://docs.mistral.ai/admin/billing-usage/usage-limits
- [M6] Mistral API keys — https://docs.mistral.ai/admin/identity-access/api-keys
- [M7] Mistral API reference — https://docs.mistral.ai/api/
- [M8] Mistral pricing — https://mistral.ai/pricing
- [M9] Mistral models — https://docs.mistral.ai/models
- [Q1] Groq rate limits — https://console.groq.com/docs/rate-limits
- [Q2] Groq OpenAI compatibility — https://console.groq.com/docs/openai
- [Q3] Groq models — https://console.groq.com/docs/models
- [Q4] Groq errors — https://console.groq.com/docs/errors
- [Q5] Groq structured outputs — https://console.groq.com/docs/structured-outputs
- [Q6] Groq tool use — https://console.groq.com/docs/tool-use/overview
- [R1] OpenRouter quickstart — https://openrouter.ai/docs/quickstart
- [R2] OpenRouter limits — https://openrouter.ai/docs/api_reference/limits
- [R3] OpenRouter model fallbacks — https://openrouter.ai/docs/guides/routing/model-fallbacks
- [OLL1] Ollama OpenAI compatibility — https://docs.ollama.com/api/openai-compatibility
- [OLL2] Ollama authentication — https://docs.ollama.com/api/authentication
- [OLL3] Ollama Anthropic compatibility — https://docs.ollama.com/api/anthropic-compatibility
- [LS1] LM Studio OpenAI compatibility — https://lmstudio.ai/docs/developer/openai-compat
- [LS2] LM Studio authentication — https://lmstudio.ai/docs/developer/core/authentication
- [LS3] LM Studio structured output — https://lmstudio.ai/docs/developer/openai-compat/structured-output
- [LS4] LM Studio tool use — https://lmstudio.ai/docs/developer/openai-compat/tools
- [X1] Azure OpenAI REST — https://learn.microsoft.com/en-us/azure/ai-foundry/openai/reference
- [X2] Amazon Bedrock IAM — https://docs.aws.amazon.com/bedrock/latest/userguide/security-iam.html
- [X3] Together AI OpenAI compatibility — https://docs.together.ai/docs/inference/openai-compatibility
- [X4] Cerebras Inference quickstart — https://inference-docs.cerebras.ai/quickstart
- [X5] LiteLLM virtual keys — https://docs.litellm.ai/docs/proxy/virtual_keys
- [X6] Gemini platform (Google Cloud) — https://docs.cloud.google.com/gemini/platform/models

**Sicurezza e credenziali**

- [K1] OWASP Secrets Management Cheat Sheet — https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html
- [K2] OWASP Logging Cheat Sheet — https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
- [K3] OWASP AI Agent Security Cheat Sheet — https://cheatsheetseries.owasp.org/cheatsheets/AI_Agent_Security_Cheat_Sheet.html
- [K4] Python keyring documentation — https://keyring.readthedocs.io/en/latest/
- [K5] Windows Credentials Management — https://learn.microsoft.com/en-us/windows/win32/secauthn/credentials-management
- [K6] CredWriteW — https://learn.microsoft.com/en-us/windows/win32/api/wincred/nf-wincred-credwritew
- [K7] Apple Keychain Services — https://developer.apple.com/documentation/security/keychain-services
- [K8] freedesktop Secret Service — https://specifications.freedesktop.org/secret-service-spec/latest/
- [K9] Android Keystore — https://developer.android.com/privacy-and-security/keystore
- [K10] Fernet (cryptography) — https://cryptography.io/en/latest/fernet/
- [K11] libsodium sealed boxes — https://doc.libsodium.org/public-key_cryptography/sealed_boxes
- [K12] SQLCipher — https://www.zetetic.net/sqlcipher/
