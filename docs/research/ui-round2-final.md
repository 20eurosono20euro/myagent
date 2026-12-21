# Verifica finale — terza ondata «strumento, non vetrina»

> 21 dicembre 2026 · Preview `http://127.0.0.1:4173`, build 14:54 (`index-CwEI-t4P.css` 36.024 B, gzip 9.102; `index-BTfpKuZV.js` 251.896 B). Metodo: Playwright/Chromium a 1440×900 e 320×800, DOM/computed style, lettura di sorgenti e CSS; nessuna visione delle immagini. Sola lettura: scritto solo questo file.

## 1. Numeri (1440×900; convenzione dell'ondata: `body *` senza SVG e senza sr-only/visually-hidden; fra parentesi il valore precedente)

| Schermata | nodi | testi | bottoni | link | fs min | <12px | upper | grad. | ombre | overflow | alto doc |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Home | **52** (86) | 17 (32) | 2 | 6 | 12 | 0 | 0 | 0 | 0 | no | 900 |
| Conversazione | **90** (147) | 29 (45) | 2 | 6 | 12 | 0 | 0 | 0 | 0 | no | 900 |
| Utilizzo | **104** (215) | 57 (85) | 4 | 6 | 12 | 0 | 0 | 0 | 0 | no | 900 |
| Provider e chiavi | **152** (146) | 81 (75) | 1 | 6 | 12 | 0 | 0 | 0 | 0 | no | 900 |

- Con tutti i nodi `body *`: 59/101/109/161 (inclusi `html`/`head`: 71/113/121/173). **Provider è l'unica salita** (+6 nodi, +6 testi): 3 intestazioni di colonna ripetute una per provider (15 `span`), e non è una tabella semantica.
- CSS build **36.024 B** (gzip 9.102), da 60,6 kB: −40%. Sorgenti CSS 2.241 righe in 7 file; `audit:css`: 0 regole/classi/keyframe morti. `pnpm test` 17/17, `pnpm typecheck` verde.
- 320×800: 0 overflow orizzontale in tutte e 4 le rotte; alto documento 800/800/800/1.072; barra sticky 49px. In `main`: Provider 0 pulsanti/input/switch; Conversazione nessun Dettagli/Pausa/Budget; la tabella Utilizzo a 320 nasconde Cache (≤620) e Richieste (≤460) — 12 celle, nessuno scroll.
- Console: 0 errori su 8 caricamenti (4 rotte × 2 viewport). Contrasto campionato ≥6,7:1.

## 2. Flussi verificati

- **Home**: label `sr-only` «Cosa deve fare mYagent», placeholder ok; `Avvia` disabilitato→abilitato; Invio/click → `role=status` «Non inviato: l'invio non è ancora collegato.», bozza conservata, hash invariato.
- **Opzioni avanzate**: chiuse non sono nel DOM; aperte: 2 switch (`aria-checked`; il secondo si disabilita col primo off), select 1/2/3, radiogroup con frecce (focus + descrizione seguono), stato conservato chiudendo/riaprendo. Bozza e opzioni **non** sopravvivono al cambio vista.
- **Sidebar**: 6 link reali, `aria-current` su Home/thread attivo; thread→hash+h1+focus `main`; Cerca e Ctrl+K; status `role=status` «Non collegato» (senza «server locale»). Palette: 4 comandi reali, filtro, «Nessun risultato.», frecce+Invio, sfondo `inert`, Esc→focus al trigger, selezione→focus su `main`.
- **Conversazione**: deep link rispettato; select→hash→h1/sidebar sincronizzati; id sconosciuto ricade sul primo thread (hash non normalizzato); tool `<details>` apribili (2 nel primo thread, 1 nel secondo); Invio invia, Shift+Invio va a capo; il cambio thread **azzera** la bozza del composer.
- **Utilizzo**: 7/30/90 aggiornano `aria-pressed`, periodo, date e totali; 5 righe, 6 colonne; nota «Valori di esempio · nessun server collegato.» **dopo** la tabella; «Altre sezioni in arrivo.» ancora presente.
- **Provider**: 3 `article`, 5 chiavi, 0 controlli propri; nota «Dati di esempio · la gestione reale non è ancora collegata.» sopra l'elenco.
- **Mobile**: barra orizzontale sticky con brand + «Nuova conversazione» + 2 icone (310/320px usati). **Nascosti**: Cerca, stato «Non collegato», «Conversazioni di esempio». La palette si apre solo con Ctrl+K (nessun trigger touch). Target <40px: icone sidebar 30×30, CTA 161×32, range 50×24, Invia 56×36, select 168×32, summary tool 28px.
- **Tastiera/focus**: skip link primo nel tab order, Invio→`main` senza cambio hash; anelli `focus-visible` 2px lilla; focus su `main` dopo ogni navigazione da sidebar/palette.
- **Onestà mobile**: in Conversazione **non esiste** alcun «Esempio»/«Dati di esempio»; a ≤760px sparisce anche «Conversazioni di esempio». Il thread con «Fatto: … I test passano» e «12 test superati» resta quindi non dichiarato su mobile.

## 3. Giudizio anti-slop

**Funziona / è misurabile.** Superfici piatte, un solo Inter, primario crema, 0 gradienti/ombre/uppercase, pavimento 12px, 0 errori console, 0 controlli finti su Provider, 0 Dettagli/Pausa/Budget, tool `<details>`, palette con sole destinazioni reali, focus/tastiera sopra la media, CSS −40%. I nodi scendono su 3 schermate su 4. Non è più una dashboard mascherata.

**Suona ancora AI/generico:**
1. **Dati inventati con finta precisione**: «Claude Sonnet 5.5», «GPT-6.2 Sol», «DeepSeek V4.1 Flash», «Gemini 3.8 Flash» in Utilizzo; «42 pacchetti», «12 test superati», «36 superati · 2 falliti» in Conversazione. Etichettati come esempio in Provider/Utilizzo, **non** in Conversazione. È il residuo più riconoscibile.
2. **«Fatto: … I test passano»** in un thread che sembra memoria dell'utente, soprattutto a 320 dove non c'è marker: la critica P0-3 non è stata recepita.
3. **Home come empty state**: h1 «Nuova conversazione» 24px + lede + tre thread d'esempio già in sidebar. Il composer non è il titolo; resta la vetrina minima. «Conversazioni di esempio» è la toppa giusta, ma i tre titoli restano in primo piano.
4. **Porte e verbi doppi**: composer Home + «Nuova conversazione» + 3 thread + select + voce palette «Conversazioni»; «Avvia» in Home e «Invia» in chat. Il select duplica la sidebar su desktop.
5. **Copy da admin**: «Ogni provider raccoglie le proprie chiavi, con stato, priorità e spesa.», «In quarantena · 401 ripetuti, da ruotare», «gruppo di quota», «adapter», «strategia», «Priorità 1 · peso 3»; «Altre sezioni in arrivo.». Le cause in italiano della review UX non ci sono.
6. **Nota per schermata invece di stato unico**: «Dati di esempio»/«Valori di esempio» restano didascalie; manca un «Modalità esempio» persistente con uscita. Il lilla resta su switch acceso e segmento di autonomia (non solo focus): dettaglio, non più accento primario.

## 4. Confronto con le critiche

| Raccomandazione | Esito | Giudizio |
|---|---|---|
| P0-4 tipografia/colori (Inter, crema, via serif/override) | **Adottata** quasi tutta; lilla su switch/segmento | ok, chiusa |
| P0-3 conversazione credibile | **Parziale**: via Dettagli/typing/inspector, tool `<details>`, esito solo dopo submit; restano «Fatto/I test passano/12 test superati» | problema: è il segnale AI più forte |
| P0-2 default vuoto + «Modalità esempio» | **Ignorata**; scelto il minimo etichettato (UX §1) | problema: a 320 non c'è marker, le fixture sono il default |
| P0-1 Home=Conversazioni, via select e voce palette | **Ignorata** | difendibile come scope, ma restano 5 porte e il select doppio |
| P1-1 Impostazioni come documenti | **Parziale**: struttura e 0 KPI fatti; nomi/modelli/cause/costo in evidenza/nota sopra tabella no | problema di credibilità, non di layout |
| P1-2 icone/movimento/chrome | **Quasi adottata**: hover piatti, 120ms, niente lift, icone solo dove servono; mobile con nav a icone ma Cerca/stato nascosti | parziale: target <40px, palette non raggiungibile touch |
| P1-3 passata di copy | **Parziale**: «Conversazioni di esempio» e «Non collegato» adottati; titolo hero, Avvia/Invia, «Esempio», «al server» no | problema: la copia è ancora la parte più «AI» |
| P2-1 a11y/regressioni | **Quasi adottata**: focus ring, skip link, main, dialog+trap+ritorno focus, status live; target e stato mobile no | buono; restano i target |
| UX P0 1–3 (stato, recenti, composer) | **Parziale**: stato e label adottati; focus da CTA alla textarea, bozza tra viste, hint visibile per disabilitato no | da chiudere |
| UX P0-4, P1 5–7, P2-8 | **Ignorate o rimandate**: vuoti/loading/errore/offline, approvazioni, «Modelli e chiavi», costo in testa; «Preferenze» tolto ma «Altre sezioni…» resta | i vuoti sono dichiarati limite; il copy no |

Lette le due critiche: hanno cambiato layout e tipografia, non ancora la sostanza dei dati né la copia. Trattare come «fatta» la sola P0-4 è corretto; P0-2/P0-3 sono il debito vero.

## 5. Prossimo giro: azioni e rischi

**P0**
1. **Togliere la finta competenza**: neutralizzare «Fatto/I test passano/12 test superati/42 pacchetti» (risposta neutra + riga tool senza esito celebrativo) oppure marcare il thread «Esempio» accanto al titolo, **anche a ≤760px**. Stessa cosa per i modelli inventati: nomi neutri o reali.
2. **Un solo stato di esempio**: o default vuoto + interruttore «Modalità esempio», o un indicatore persistente unico (sidebar + testa conversazione) con note per schermata rimosse; in ogni caso non nasconderlo sotto 760px.

**P1**
3. **Mobile**: stato «Non collegato» e marker esempio sempre visibili (barra o riga sotto l'header), trigger visibile per Cerca/palette, target ≥40px (icone 30→40, range 24→40, Invia 36→40, select 32→40); non perdere Richieste/Cache con `display:none` (scroll o seconda riga).
4. **Home/IA**: «Nuova conversazione» solo come azione (o h1 che si dissolve nel composer), un verbo solo («Invia»), select thread sotto «Altre conversazioni» o rimosso su desktop, «Conversazioni» in palette → «Ultima conversazione»; bozza+opzioni persistono tra le viste e tra i thread, CTA «Nuova conversazione» → focus textarea.
5. **Copy Provider/Utilizzo**: «Modelli e chiavi», cause in italiano («Bloccata: la chiave non è più valida, va sostituita»), «Valori di esempio» **sopra** la tabella, costo in evidenza, dettagli tecnici sotto disclosure, via «Altre sezioni in arrivo.»; intestazione colonne una sola volta (non 3).

**Rischi di regressione**
- **Test e docs agganciati alla copy attuale**: `App.test.tsx` asserisce «Avvia», «Dati di esempio · …», «Nuova conversazione»; `04-design-system.md` descrive già lo stato attuale come «onestà nel punto del dato» senza modalità esempio. Cambiare copy/fixture richiede aggiornamento contestuale di test e documenti, altrimenti 17/17 rossi e docs che mentono.
- **Barra mobile satura a 320** (310/320px): aggiungere stato, Cerca e marker senza ridisegnarla produce overflow/scroll o target ancora più piccoli. Provider è già l'unico in salita (152 nodi, header colonne ripetuto 3×): aggiungere marker/etichette senza guardia (`audit:css` + conteggio nodi) fa riemergere il rumore.

## Verdetto

1. **De-slop visivo riuscito**: 0 gradienti/ombre/uppercase, 12px, Inter, crema, CSS 36,0 kB (−40%), nodi 86→52, 147→90, 215→104, 0 errori console, 17 test verdi; Provider 146→152.
2. **Onestà e copia non chiuse**: «Fatto/I test passano/12 test superati» e modelli inventati restano il vero marcatore AI; «Esempio» manca in conversazione (invisibile a 320), restano titolo-hero, Avvia/Invia, 5 porte, copy admin, nota Utilizzo sotto la tabella, target <40px e stato/Cerca nascosti su mobile.
3. **Direzione confermata**: strumento, non vetrina; il prossimo giro è sostanza dei dati + copy + mobile, non un altro restyling.

**Top 3 next step:** (1) neutralizzare/etichettare i thread d'esempio e i modelli inventati, con marker visibile anche su mobile; (2) stato esempio unico + trigger Cerca e target ≥40px nella barra a 320; (3) passata copy Home/Provider/Utilizzo con test e docs aggiornati nello stesso commit.
