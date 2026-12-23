# Ricerca: Frutiger Aero + Apple Liquid Glass per la UI mYagent

Data: 2026-12-23. Direzione scelta dall'utente (vedi `PROMPT.md`,
«Aggiornamento direzione UI — 2026-12-23»): colori chiari bianco/azzurro/
verde, estetica **Frutiger Aero** come parola chiave, **Liquid Glass** di
Apple, accento grafico 8-bit, pattern di layout/interazione Hermes e
DeepSeek replicati fedelmente ma riscritti da zero (niente codice, asset,
loghi, nomi o testi proprietari). Motivi decorativi veri (bolle, acqua,
pesci) disegnati da zero in SVG/CSS, nessun asset copiato.

## Frutiger Aero: storia e tratti

- Estetica consumer-tech circa **2004–2013**, detta anche Web 2.0 Gloss:
  tecnologia in armonia con la natura, ottimismo ambientale, interfacce
  amichevoli per utenti non tecnici. Il nome, coniato retrospettivamente nel
  2017 dal Consumer Aesthetics Research Institute (CARI), unisce il carattere
  **Frutiger** di Adrian Frutiger e **Windows Aero**, il tema traslucido di
  Windows Vista/7.
- Radici: Mac OS X **Aqua** (2001, pulsanti «goccia d'acqua» glossy) e
  Windows XP **Bliss** (collina verde sotto cielo azzurro). Apice con Vista
  (2007), primo iPhone e Mac OS X Leopard. Declino 2012–2013 con Metro
  (Windows 8) e iOS 7 flat.
- Tratti ricorrenti: superfici **glossy e bagnate** con highlight speculare
  superiore; vetro traslucido smerigliato; **acqua, bolle, gocce**,
  condensa; **pesci tropicali** da acquario; **cielo azzurro, nuvole, prato
  verde**; lens flare, bokeh, luce solare; skeuomorfismo lucido (icone come
  oggetti 3D riflettenti); palette bianco/verde/azzurro quasi senza rosso;
  tipografia umanista (Frutiger, Segoe, Myriad).
- Non è glassmorphism anni 2020 (sistema neutro di profondità): è un mondo
  tematico, la scena naturale è soggetto, la lucentezza è esagerata e
  ottimista, gli affordance gel sono benvenuti. Non è Y2K cromato: è il suo
  successore pulito ed eco-ottimista.

## Apple Liquid Glass: ricerca artistica

- Materiale introdotto alla **WWDC25** (9 giugno 2025) per iOS 26/macOS
  Tahoe e le altre piattaforme 26: il più ampio redesign Apple da iOS 7.
- È un **meta-materiale** traslucido che si comporta come vetro vero:
  riflette e **rifrange** il contenuto circostante (lensing: piega la luce
  ai bordi come una lente spessa), reagisce a tocco/movimento con
  **specular highlight** sul bordo, colore informato dal contenuto dietro,
  si adatta a chiaro/scuro. Scopo: i controlli galleggiano sopra il
  contenuto e recedono (deference), restando vivi e tattili.
- Due varianti: **Regular** (sfoca e regola la luminosità dietro per la
  leggibilità) e **Clear** (molto traslucida sopra media ricchi; su
  contenuti chiari Apple consiglia uno strato scurente ~35%).
- Accessibilità di sistema: Riduci trasparenza → superfici più opache;
  Aumenta contrasto → bordi e meno traslucenza; Riduci movimento → niente
  risposte elastiche.
- Sul web non esiste la primitiva: si ricostruisce con `backdrop-filter`,
  bordi luminosi a gradiente, highlight speculari inset e ombre morbide
  colorate; la rifrazione vera richiede displacement SVG o shader. Qui si
  usa CSS puro con fallback solidi.

## Traduzione in mYagent

- **Scena ambientale vera**: sfondo cielo→acqua→prato con bolle traslucide,
  onde, pesci tropicali stilizzati, foglie e luce solare come SVG originali
  `aria-hidden` in Home e Chat (sfondo, composer, sidebar, stati vuoti),
  evidenti ma dietro superfici vetro che garantiscono contrasto AA.
- **Liquid Glass CSS**: pannelli bianchi traslucidi con `backdrop-filter:
  blur+saturate`, filo luminoso superiore (specular), bordo chiaro, ombre
  morbide azzurre/verdi; pulsanti gel azzurro→verde con highlight; fallback
  solidi senza backdrop-filter e in forced-colors.
- **Palette chiara**: bianco, azzurro cielo/acqua, verde prato; inchiostro
  blu-verde scuro per il testo (AA verificato).
- **Accento 8-bit**: marchio e indicatori pixel (quadrati a gradini,
  micro-pattern a scacchiera tenue), senza sacrificare leggibilità.
- **Pattern Hermes/DeepSeek** (già presenti dai round precedenti e
  mantenuti): sidebar chat-first con cronologia per data e fissate, palette
  Ctrl/Cmd+K, slash palette, timeline azioni collassata, azioni sotto le
  risposte, status bar con stato vero, suggerimenti Home, permessi nel
  composer, trova nella conversazione.
- Vincoli: target ≥40px, testo ≥12px, italiano, verbo «Invia», niente
  controlli finti, default «Non collegato», esempio marcato, reduced-motion
  senza animazioni bolle, preferenze Aspetto funzionanti.

## Fonti

- Icons8, «What Is Frutiger Aero?»: https://icons8.com/blog/articles/what-is-frutiger-aero/
- Know Your Meme, guida Frutiger Aero: https://trending.knowyourmeme.com/editorials/guides/what-is-frutiger-aero-the-glossy-2000s-aesthetic-thats-making-a-comeback-explained
- Edgepedia, «Frutiger Aero»: https://www.edgepedia.org/frutiger-aero
- Apple Newsroom, «Apple introduces a delightful and elegant new software design» (9 giugno 2025): https://www.apple.com/mu/newsroom/2025/06/apple-introduces-a-delightful-and-elegant-new-software-design/
- Liquid Glass Design, «What Is Liquid Glass?»: https://liquidglassdesign.com/what-is-liquid-glass
- UI Glass, «Apple Liquid Glass Explained»: https://uiglass.com/apple-liquid-glass-design/
- Edgepedia, «Liquid Glass»: https://www.edgepedia.org/liquid-glass
