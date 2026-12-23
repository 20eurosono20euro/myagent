import { describe, expect, it } from "vitest";
import {
  parseInlineSegments,
  parseMessageBlocks,
  visibleInlineText,
  visibleMessageText,
} from "./messageBlocks";

describe("parseMessageBlocks", () => {
  it("separa paragrafi e conserva gli a capo singoli", () => {
    expect(parseMessageBlocks("Prima riga\nseconda riga\n\nAltro paragrafo")).toEqual([
      { type: "paragraph", text: "Prima riga\nseconda riga" },
      { type: "paragraph", text: "Altro paragrafo" },
    ]);
  });

  it("riconosce un blocco di codice con linguaggio", () => {
    expect(
      parseMessageBlocks("Ecco:\n\n```ts\nconst x = 1;\n```\n\nFatto."),
    ).toEqual([
      { type: "paragraph", text: "Ecco:" },
      { type: "code", language: "ts", code: "const x = 1;" },
      { type: "paragraph", text: "Fatto." },
    ]);
  });

  it("un blocco senza chiusura arriva a fine testo (streaming)", () => {
    expect(parseMessageBlocks("```python\nprint(1)\nprint(2)")).toEqual([
      { type: "code", language: "python", code: "print(1)\nprint(2)" },
    ]);
  });

  it("una recinzione più lunga contiene quelle corte", () => {
    expect(parseMessageBlocks("````\n```\ncodice\n```\n````")).toEqual([
      { type: "code", language: null, code: "```\ncodice\n```" },
    ]);
  });

  it("etichette linguaggio implausibili non diventano etichette", () => {
    expect(parseMessageBlocks("```<script>\nx\n```")).toEqual([
      { type: "code", language: null, code: "x" },
    ]);
  });

  it("titoli ed elenchi puntati e numerati", () => {
    expect(
      parseMessageBlocks("## Piano\n\n- uno\n- due\n  continua\n\n1. primo\n2. secondo"),
    ).toEqual([
      { type: "heading", level: 2, text: "Piano" },
      { type: "list", ordered: false, items: [{ text: "uno", checked: null }, { text: "due\ncontinua", checked: null }] },
      { type: "list", ordered: true, items: [{ text: "primo", checked: null }, { text: "secondo", checked: null }] },
    ]);
  });

  it("testo con asterischi e cancelletti non viene mangiato", () => {
    expect(parseMessageBlocks("2*3 fa 6, vedi #42")).toEqual([
      { type: "paragraph", text: "2*3 fa 6, vedi #42" },
    ]);
  });

  it("HTML resta testo di paragrafo", () => {
    expect(parseMessageBlocks("<b>ciao</b>")).toEqual([
      { type: "paragraph", text: "<b>ciao</b>" },
    ]);
  });

  it("elenco numerato conserva il numero iniziale", () => {
    expect(parseMessageBlocks("3. terzo\n4. quarto")).toEqual([
      { type: "list", ordered: true, items: [{ text: "terzo", checked: null }, { text: "quarto", checked: null }], start: 3 },
    ]);
  });

  it("elenco con riga vuota tra le voci resta un elenco solo", () => {
    expect(parseMessageBlocks("1. uno\n\n2. due")).toEqual([
      { type: "list", ordered: true, items: [{ text: "uno", checked: null }, { text: "due", checked: null }] },
    ]);
    // Se la numerazione non prosegue, sono due elenchi distinti.
    expect(parseMessageBlocks("1. uno\n\n5. cinque")).toEqual([
      { type: "list", ordered: true, items: [{ text: "uno", checked: null }] },
      { type: "list", ordered: true, items: [{ text: "cinque", checked: null }], start: 5 },
    ]);
  });

  it("liste di controllo: stato solo con marcatore valido e testo", () => {
    expect(
      parseMessageBlocks("- [x] fatto\n- [ ] da fare\n- [X] maiuscola\n- voce normale\n  continua"),
    ).toEqual([
      {
        type: "list",
        ordered: false,
        items: [
          { text: "fatto", checked: true },
          { text: "da fare", checked: false },
          { text: "maiuscola", checked: true },
          { text: "voce normale\ncontinua", checked: null },
        ],
      },
    ]);
    // Stati ignoti, casella senza testo e numerate restano testo.
    expect(parseMessageBlocks("- [y] ignoto\n- [ ]\n1. [x] numerata")).toEqual([
      {
        type: "list",
        ordered: false,
        items: [
          { text: "[y] ignoto", checked: null },
          { text: "[ ]", checked: null },
        ],
      },
      { type: "list", ordered: true, items: [{ text: "[x] numerata", checked: null }] },
    ]);
    // Il marcatore non è testo visibile: Trova non lo conta.
    expect(visibleMessageText(parseMessageBlocks("- [x] fatto"))).toBe("fatto");
  });

  it("elenchi annidati fino a tre livelli, oltre resta continuazione", () => {
    const blocks = parseMessageBlocks(
      "- padre\n  - figlio\n    1. nipote numerato\n      - troppo profondo\n  - [ ] sotto-attività\n- secondo",
    );
    expect(blocks).toEqual([
      {
        type: "list",
        ordered: false,
        items: [
          {
            text: "padre",
            checked: null,
            children: [
              {
                type: "list",
                ordered: false,
                items: [
                  {
                    text: "figlio",
                    checked: null,
                    children: [
                      {
                        type: "list",
                        ordered: true,
                        items: [
                          {
                            text: "nipote numerato\n- troppo profondo",
                            checked: null,
                          },
                        ],
                      },
                    ],
                  },
                  { text: "sotto-attività", checked: false },
                ],
              },
            ],
          },
          { text: "secondo", checked: null },
        ],
      },
    ]);
    // Trova/palette vedono anche le sotto-voci, in ordine di lettura.
    expect(visibleMessageText(blocks)).toBe(
      "padre\nfiglio\nnipote numerato\n- troppo profondo\nsotto-attività\nsecondo",
    );
    // Tipo diverso allo stesso rientro: elenco nuovo, non sotto-voce.
    expect(parseMessageBlocks("- uno\n1. primo")).toHaveLength(2);
  });

  it("visibleMessageText toglie gli apici del codice inline", () => {
    const blocks = parseMessageBlocks("Usa `pnpm verify` ora");
    expect(visibleMessageText(blocks)).toBe("Usa pnpm verify ora");
  });

  it("visibleMessageText esclude le recinzioni, include l'etichetta linguaggio", () => {
    const blocks = parseMessageBlocks("Prima\n\n```ts\nconst usage = 1;\n```");
    expect(visibleMessageText(blocks)).toBe("Prima\nts\nconst usage = 1;");
  });

  it("riconosce una tabella con allineamenti e righe", () => {
    expect(
      parseMessageBlocks(
        "Ecco:\n\n| Periodo | Giorni | Nota |\n| :--- | ---: | :---: |\n| 7 giorni | 7 | `ok` |\n| 30 giorni | 30 |  |\n\nFine.",
      ),
    ).toEqual([
      { type: "paragraph", text: "Ecco:" },
      {
        type: "table",
        header: ["Periodo", "Giorni", "Nota"],
        alignments: ["left", "right", "center"],
        rows: [
          ["7 giorni", "7", "`ok`"],
          ["30 giorni", "30", ""],
        ],
      },
      { type: "paragraph", text: "Fine." },
    ]);
  });

  it("una frase con barra verticale senza separatore resta testo", () => {
    expect(parseMessageBlocks("Scegli A | B\npoi conferma")).toEqual([
      { type: "paragraph", text: "Scegli A | B\npoi conferma" },
    ]);
    // Separatore con colonne incoerenti: niente tabella inventata.
    expect(parseMessageBlocks("| A | B |\n| --- |")).toEqual([
      { type: "paragraph", text: "| A | B |\n| --- |" },
    ]);
  });

  it("righe tabella irregolari: celle mancanti vuote, eccesso scartato", () => {
    expect(
      parseMessageBlocks("A | B\n--- | ---\nsolo\nx | y | z\n\ntesto"),
    ).toEqual([
      {
        type: "table",
        header: ["A", "B"],
        alignments: [null, null],
        rows: [
          ["solo", ""],
          ["x", "y"],
        ],
      },
      { type: "paragraph", text: "testo" },
    ]);
  });

  it("barra verticale sfuggita resta nella cella", () => {
    expect(parseMessageBlocks("| A |\n| --- |\n| x \\| y |")).toEqual([
      {
        type: "table",
        header: ["A"],
        alignments: [null],
        rows: [["x | y"]],
      },
    ]);
  });

  it("visibleMessageText include le celle senza barre né separatore", () => {
    const blocks = parseMessageBlocks("| A | B |\n| --- | --- |\n| `x` | y |");
    expect(visibleMessageText(blocks)).toBe("A B\nx y");
  });

  it("citazione con paragrafi separati da riga > vuota", () => {
    expect(
      parseMessageBlocks("Prima.\n\n> riga uno\n> riga due\n>\n> secondo paragrafo\n\nDopo."),
    ).toEqual([
      { type: "paragraph", text: "Prima." },
      {
        type: "quote",
        paragraphs: ["riga uno\nriga due", "secondo paragrafo"],
      },
      { type: "paragraph", text: "Dopo." },
    ]);
  });

  it("citazione: livelli annidati appiattiti, niente continuazione pigra", () => {
    expect(parseMessageBlocks(">> annidata\n> esterna\nfuori")).toEqual([
      { type: "quote", paragraphs: ["annidata\nesterna"] },
      { type: "paragraph", text: "fuori" },
    ]);
    // Citazione vuota (streaming): nessun blocco.
    expect(parseMessageBlocks(">\n>")).toEqual([]);
    // Un > a metà riga resta testo.
    expect(parseMessageBlocks("a > b")).toEqual([
      { type: "paragraph", text: "a > b" },
    ]);
  });

  it("separatore orizzontale nelle forme Markdown, prima degli elenchi", () => {
    for (const raw of ["---", "***", "___", "- - -", "  * * *  "]) {
      expect(parseMessageBlocks(`Prima.\n\n${raw}\n\nDopo.`)).toEqual([
        { type: "paragraph", text: "Prima." },
        { type: "rule" },
        { type: "paragraph", text: "Dopo." },
      ]);
    }
    // Due trattini o marcatori misti restano testo.
    expect(parseMessageBlocks("--")).toEqual([
      { type: "paragraph", text: "--" },
    ]);
    expect(parseMessageBlocks("-*-")).toEqual([
      { type: "paragraph", text: "-*-" },
    ]);
  });

  it("visibleMessageText: citazione senza marcatori, separatore vuoto", () => {
    const blocks = parseMessageBlocks("> `x` citato\n\n---\n\nfine");
    expect(visibleMessageText(blocks)).toBe("x citato\n\nfine");
  });
});

describe("parseInlineSegments", () => {
  it("link Markdown http/https con etichetta visibile", () => {
    expect(
      parseInlineSegments("Vedi [la guida](https://example.com/guida) ora"),
    ).toEqual([
      { type: "text", text: "Vedi " },
      { type: "link", text: "la guida", href: "https://example.com/guida", children: [{ type: "text", text: "la guida" }] },
      { type: "text", text: " ora" },
    ]);
    expect(visibleInlineText("Vedi [la guida](https://example.com/guida) ora")).toBe(
      "Vedi la guida (example.com) ora",
    );
  });

  it("link Markdown con parentesi bilanciate nell'URL", () => {
    expect(
      parseInlineSegments(
        "Vedi [wiki](https://example.com/wiki/Voce_(test)) fine",
      ),
    ).toEqual([
      { type: "text", text: "Vedi " },
      {
        type: "link",
        text: "wiki",
        href: "https://example.com/wiki/Voce_(test)",
        children: [{ type: "text", text: "wiki" }],
      },
      { type: "text", text: " fine" },
    ]);
  });

  it("URL nudo senza punteggiatura di frase finale", () => {
    expect(parseInlineSegments("Fonte: https://example.com/a?x=1.")).toEqual([
      { type: "text", text: "Fonte: " },
      {
        type: "link",
        text: "https://example.com/a?x=1",
        href: "https://example.com/a?x=1",
        children: [{ type: "text", text: "https://example.com/a?x=1" }],
      },
      { type: "text", text: "." },
    ]);
    // Parentesi bilanciata dentro l'URL resta; quella di frase esce.
    expect(
      parseInlineSegments("(vedi https://example.com/wiki/Voce_(test))"),
    ).toEqual([
      { type: "text", text: "(vedi " },
      {
        type: "link",
        text: "https://example.com/wiki/Voce_(test)",
        href: "https://example.com/wiki/Voce_(test)",
        children: [{ type: "text", text: "https://example.com/wiki/Voce_(test)" }],
      },
      { type: "text", text: ")" },
    ]);
  });

  it("schemi pericolosi, relativi e credenziali restano testo", () => {
    for (const raw of [
      "[clicca](javascript:alert(1))",
      "[file](file:///etc/passwd)",
      "[relativo](/providers)",
      "[dati](data:text/html,ciao)",
      "[inganno](https://example.com@altro.example/)",
      "![immagine](data:image/png;base64,AAAA)",
      "![immagine](/locale.png)",
      "![immagine](https://example.com@altro.example/a.png)",
      "https://utente:segreto@example.com/",
    ]) {
      expect(parseInlineSegments(raw)).toEqual([{ type: "text", text: raw }]);
    }
  });

  it("immagini http/https come segnaposto con descrizione e dominio", () => {
    expect(
      parseInlineSegments("Prima ![Grafico vuoto](https://example.com/a.png) dopo."),
    ).toEqual([
      { type: "text", text: "Prima " },
      { type: "image", alt: "Grafico vuoto", src: "https://example.com/a.png" },
      { type: "text", text: " dopo." },
    ]);
    // Alt vuoto ammesso: la descrizione assente è dichiarata a schermo.
    expect(parseInlineSegments("![](https://example.com/a.png)")).toEqual([
      { type: "image", alt: "", src: "https://example.com/a.png" },
    ]);
    expect(visibleInlineText("![Grafico](https://example.com/a.png)")).toBe(
      "Grafico (example.com)",
    );
    expect(visibleInlineText("![](https://example.com/a.png)")).toBe(
      "Immagine senza descrizione (example.com)",
    );
    // Sfuggita: resta testo letterale, nessuna immagine.
    expect(parseInlineSegments("\\![Grafico](https://example.com/a.png)")).toEqual([
      { type: "text", text: "![Grafico](https://example.com/a.png)" },
    ]);
  });

  it("fence con attributi, titoli C#, barra in codice tabella, link con titolo", () => {
    expect(parseMessageBlocks("```js title=x\nconst a = 1;\n```")).toEqual([
      { type: "code", language: "js", code: "const a = 1;" },
    ]);
    expect(parseMessageBlocks("```{python} linenums\nx = 1\n```")).toEqual([
      { type: "code", language: null, code: "x = 1" },
    ]);
    expect(parseMessageBlocks("# C#\n\n## F# ##")).toEqual([
      { type: "heading", level: 1, text: "C#" },
      { type: "heading", level: 2, text: "F#" },
    ]);
    expect(
      parseMessageBlocks("| A | B |\n|---|---|\n| `x|y` | z |"),
    ).toEqual([
      {
        type: "table",
        header: ["A", "B"],
        alignments: [null, null],
        rows: [["`x|y`", "z"]],
      },
    ]);
    expect(
      parseInlineSegments('[doc](https://example.com "Titolo") e ![alt](https://example.com/a.png \'T\')'),
    ).toEqual([
      {
        type: "link",
        text: "doc",
        href: "https://example.com/",
        children: [{ type: "text", text: "doc" }],
      },
      { type: "text", text: " e " },
      { type: "image", alt: "alt", src: "https://example.com/a.png" },
    ]);
  });

  it("dentro il codice inline nessun link viene riconosciuto", () => {
    expect(
      parseInlineSegments("Usa `[x](https://example.com)` e `https://example.com`"),
    ).toEqual([
      { type: "text", text: "Usa " },
      { type: "code", text: "[x](https://example.com)" },
      { type: "text", text: " e " },
      { type: "code", text: "https://example.com" },
    ]);
  });

  it("grassetto, corsivo e barrato con marcatori tolti dal visibile", () => {
    expect(
      parseInlineSegments("Un **grassetto**, un *corsivo*, un _altro_ e ~~barrato~~."),
    ).toEqual([
      { type: "text", text: "Un " },
      { type: "strong", children: [{ type: "text", text: "grassetto" }] },
      { type: "text", text: ", un " },
      { type: "emphasis", children: [{ type: "text", text: "corsivo" }] },
      { type: "text", text: ", un " },
      { type: "emphasis", children: [{ type: "text", text: "altro" }] },
      { type: "text", text: " e " },
      { type: "strike", children: [{ type: "text", text: "barrato" }] },
      { type: "text", text: "." },
    ]);
    expect(visibleInlineText("**stato vuoto** e ~~zeri~~")).toBe("stato vuoto e zeri");
  });

  it("enfasi annidata: corsivo nel grassetto e viceversa, tripla", () => {
    expect(parseInlineSegments("**grassetto con *corsivo***")).toEqual([
      {
        type: "strong",
        children: [
          { type: "text", text: "grassetto con " },
          { type: "emphasis", children: [{ type: "text", text: "corsivo" }] },
        ],
      },
    ]);
    expect(parseInlineSegments("*corsivo con **grassetto***")).toEqual([
      {
        type: "emphasis",
        children: [
          { type: "text", text: "corsivo con " },
          { type: "strong", children: [{ type: "text", text: "grassetto" }] },
        ],
      },
    ]);
    expect(parseInlineSegments("***entrambi***")).toEqual([
      {
        type: "strong",
        children: [
          { type: "emphasis", children: [{ type: "text", text: "entrambi" }] },
        ],
      },
    ]);
  });

  it("marcatori non chiusi o vuoti restano testo letterale (streaming)", () => {
    for (const raw of ["**aperto", "*aperto", "_aperto", "~~aperto", "****", "** **", "* *"]) {
      expect(parseInlineSegments(raw)).toEqual([{ type: "text", text: raw }]);
    }
    // Un marcatore aperto non impedisce l'enfasi valida dopo.
    expect(parseInlineSegments("**aperto e *corsivo* fine")).toEqual([
      { type: "text", text: "**aperto e " },
      { type: "emphasis", children: [{ type: "text", text: "corsivo" }] },
      { type: "text", text: " fine" },
    ]);
  });

  it("snake_case e moltiplicazioni non diventano enfasi", () => {
    for (const raw of [
      "apri file_name.py e my_var_name",
      "calcola 2 * 3 * 4",
      "calcola 2*3 e 2*3*4",
      "il _corsivo_poi continua",
    ]) {
      expect(parseInlineSegments(raw)).toEqual([{ type: "text", text: raw }]);
    }
  });

  it("niente enfasi dentro il codice inline, codice dentro enfasi sì", () => {
    expect(parseInlineSegments("Usa `**non grassetto**` ora")).toEqual([
      { type: "text", text: "Usa " },
      { type: "code", text: "**non grassetto**" },
      { type: "text", text: " ora" },
    ]);
    expect(parseInlineSegments("**esegui `pnpm verify`**")).toEqual([
      {
        type: "strong",
        children: [
          { type: "text", text: "esegui " },
          { type: "code", text: "pnpm verify" },
        ],
      },
    ]);
  });

  it("link dentro enfasi ed enfasi nell'etichetta link", () => {
    expect(parseInlineSegments("**[guida](https://example.com)**")).toEqual([
      {
        type: "strong",
        children: [
          {
            type: "link",
            text: "guida",
            href: "https://example.com/",
            children: [{ type: "text", text: "guida" }],
          },
        ],
      },
    ]);
    expect(parseInlineSegments("[**guida**](https://example.com)")).toEqual([
      {
        type: "link",
        text: "guida",
        href: "https://example.com/",
        children: [
          { type: "strong", children: [{ type: "text", text: "guida" }] },
        ],
      },
    ]);
    expect(visibleInlineText("[**guida**](https://example.com)")).toBe(
      "guida (example.com)",
    );
  });

  it("marcatori sfuggiti restano letterali senza barra", () => {
    expect(parseInlineSegments("asterisco \\* letterale")).toEqual([
      { type: "text", text: "asterisco * letterale" },
    ]);
  });

  it("visibleMessageText: enfasi in titolo, elenco, citazione e tabella", () => {
    const blocks = parseMessageBlocks(
      "## **Piano**\n\n- *uno*\n\n> ~~vecchio~~ nuovo\n\n| **A** |\n| --- |\n| *b* |",
    );
    expect(visibleMessageText(blocks)).toBe("Piano\nuno\nvecchio nuovo\nA\nb");
  });

  it("URL nudo radice senza dominio duplicato", () => {
    expect(visibleInlineText("Vedi https://example.com ora")).toBe(
      "Vedi https://example.com ora",
    );
  });

  it("molti marcatori non chiusi restano letterali", () => {
    const text = "*x ".repeat(2000).trim();
    expect(visibleInlineText(text)).toBe(text);
    const strong = "**x ".repeat(2000).trim();
    expect(visibleInlineText(strong)).toBe(strong);
  });

  it("visibleMessageText mostra etichette, non URL nascosti", () => {
    const blocks = parseMessageBlocks(
      "Fonte [guida](https://example.com/guida) e https://example.com/nudo",
    );
    expect(visibleMessageText(blocks)).toBe(
      "Fonte guida (example.com) e https://example.com/nudo",
    );
  });
  it("codice inline con doppio backtick contiene backtick singoli", () => {
    expect(parseInlineSegments("Usa ``a `b` c`` qui")).toEqual([
      { type: "text", text: "Usa " },
      { type: "code", text: "a `b` c" },
      { type: "text", text: " qui" },
    ]);
    expect(parseInlineSegments("``codice``")).toEqual([
      { type: "code", text: "codice" },
    ]);
    // Spazio iniziale/finale tolto (regola CommonMark), run diversi no.
    expect(parseInlineSegments("`` `x` ``")).toEqual([
      { type: "code", text: "`x`" },
    ]);
    // Run di apertura senza chiusura uguale: letterale, il singolo resta codice.
    expect(visibleInlineText("``a `b`")).toBe("`a b`");
  });

  it("escape di punteggiatura ed entità HTML nel testo, mai nel codice", () => {
    expect(visibleInlineText("\\# Non è un titolo, 1\\. primo")).toBe(
      "# Non è un titolo, 1. primo",
    );
    expect(visibleInlineText("Tom &amp; Jerry, usa &lt;div&gt;, l&#39;utente, caff&egrave;")).toBe(
      "Tom & Jerry, usa <div>, l'utente, caffè",
    );
    expect(visibleInlineText("&entitaignota; e &#xD800; restano")).toBe(
      "&entitaignota; e &#xD800; restano",
    );
    expect(parseInlineSegments("`&amp;`")).toEqual([
      { type: "code", text: "&amp;" },
    ]);
  });
});
