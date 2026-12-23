import { useRef } from "react";
import { Paperclip } from "lucide-react";
import {
  decodeTextAttachment,
  isTextAttachment,
  mergeTextAttachment,
  TEXT_ATTACHMENT_MAX_BYTES,
} from "../state/textAttachment";

export interface TextAttachHandlers {
  /**
   * Bozza corrente al momento dell'inserimento (dopo la lettura del
   * file): chi scrive durante la lettura non perde caratteri. `null`
   * se il contesto è cambiato (altra conversazione): si usa la base
   * salvata d'origine, senza toccare la vista corrente.
   */
  getCurrent: () => string | null;
  getStaleBase?: () => string;
  maxLength: number;
  onInsert: (next: string, message: string) => void;
  onStaleInsert?: (next: string, message: string) => void;
  onMessage: (message: string) => void;
}

interface AttachOutcome {
  inserted: boolean;
  truncated?: boolean;
  /** Nuova bozza d'origine, anche se il contesto è cambiato. */
  next?: string;
  /** Inserito nella bozza d'origine perché il contesto è cambiato. */
  stale?: boolean;
  message: string;
}

/** Legge un file di testo sul dispositivo e lo inserisce nella bozza. */
export async function attachTextFile(
  file: File,
  handlers: TextAttachHandlers,
  currentOverride?: string | (() => string | undefined),
): Promise<AttachOutcome> {
  const { maxLength, onInsert, onMessage } = handlers;
  const fail = (message: string): AttachOutcome => {
    onMessage(message);
    return { inserted: false, message };
  };
  if (!isTextAttachment(file.name, file.type)) {
    return fail(
      `«${file.name}» non inserito: solo file di testo (txt, md, csv, json, log, codice).`,
    );
  }
  if (file.size > TEXT_ATTACHMENT_MAX_BYTES) {
    return fail(`«${file.name}» non inserito: supera 256 KB.`);
  }
  let bytes: Uint8Array;
  try {
    bytes = new Uint8Array(await file.arrayBuffer());
  } catch {
    return fail(`Lettura di «${file.name}» non riuscita.`);
  }
  let content: string;
  try {
    content = decodeTextAttachment(bytes);
  } catch {
    return fail(
      `«${file.name}» non inserito: codifica non riconosciuta (serve UTF-8, oppure UTF-16 con BOM). Convertilo e riprova.`,
    );
  }
  if (content.includes("\0")) {
    // UTF-16 senza BOM o binario rinominato: dichiararlo come codifica,
    // non come contenuto vuoto.
    return fail(
      `«${file.name}» non inserito: sembra UTF-16 senza BOM o un file binario. Salvalo in UTF-8 e riprova.`,
    );
  }
  // L'override può essere una funzione riletta dopo la lettura: così il
  // testo digitato mentre un file successivo si legge non viene perso.
  const override =
    typeof currentOverride === "function" ? currentOverride() : currentOverride;
  const current = override ?? handlers.getCurrent();
  const stale = current === null;
  const base = stale ? (handlers.getStaleBase?.() ?? "") : current;
  const merged = mergeTextAttachment(base, file.name, content, maxLength);
  if (!merged) {
    // Cause distinte: vuoto (NUL/codifica già dichiarati sopra) vs
    // spazio insufficiente per intestazione + contenuto.
    if (content.trim() === "") {
      return fail(`«${file.name}» non inserito: contenuto vuoto.`);
    }
    return fail(
      base.length >= maxLength
        ? "Bozza piena: libera spazio prima di allegare un file."
        : `«${file.name}» non inserito: spazio insufficiente nella bozza (limite 4.000 caratteri). Libera spazio e riprova.`,
    );
  }
  const message = merged.truncated
    ? `«${file.name}» inserito nella bozza, troncato al limite di 4.000 caratteri.`
    : `«${file.name}» inserito nella bozza. Resta sul dispositivo finché l'invio non è collegato.`;
  if (stale) {
    if (handlers.onStaleInsert) {
      handlers.onStaleInsert(
        merged.text,
        merged.truncated
          ? `«${file.name}» inserito nella bozza della conversazione precedente, troncato al limite di 4.000 caratteri.`
          : `«${file.name}» inserito nella bozza della conversazione precedente.`,
      );
      return {
        inserted: true,
        truncated: merged.truncated,
        next: merged.text,
        stale: true,
        message,
      };
    }
    return fail(
      `«${file.name}» non inserito: la conversazione è cambiata durante la lettura.`,
    );
  }
  onInsert(merged.text, message);
  return { inserted: true, truncated: merged.truncated, next: merged.text, message };
}

/**
 * Più file in sequenza: ognuno si accoda al precedente, i rifiuti sono
 * dichiarati nel riepilogo finale, mai ignorati in silenzio.
 */
/** Tetto file per selezione/trascinamento: oltre, rifiuto dichiarato. */
export const TEXT_ATTACH_MAX_FILES = 10;

// Sequenze concorrenti (seconda selezione/drop mentre la prima legge)
// si accodano: partire dalla bozza vecchia cancellerebbe il file
// appena inserito dalla sequenza precedente.
let attachQueue: Promise<void> = Promise.resolve();

export function attachTextFiles(
  files: File[],
  handlers: TextAttachHandlers,
): Promise<void> {
  const run = attachQueue.then(() => attachTextFilesSequential(files, handlers));
  attachQueue = run.catch(() => {});
  return run;
}

async function attachTextFilesSequential(
  files: File[],
  handlers: TextAttachHandlers,
): Promise<void> {
  if (files.length === 0) return;
  if (files.length === 1) {
    await attachTextFile(files[0] as File, handlers);
    return;
  }
  const excess = files.length - TEXT_ATTACH_MAX_FILES;
  const queue = excess > 0 ? files.slice(0, TEXT_ATTACH_MAX_FILES) : files;
  let lastNext: string | undefined;
  let inserted = 0;
  let truncated = false;
  const failures: string[] = [];
  // Conteggio numerico dei file rifiutati: le voci aggregate
  // (eccesso, bozza piena) valgono più di un file ciascuna.
  let rejected = 0;
  for (let index = 0; index < queue.length; index += 1) {
    const file = queue[index] as File;
    // Bozza già piena: gli altri file non si leggono nemmeno.
    const currentLength = (lastNext ?? handlers.getCurrent() ?? "").length;
    if (currentLength >= handlers.maxLength) {
      rejected += queue.length - index;
      failures.push(
        `${queue.length - index} file non inseriti: bozza piena (limite 4.000 caratteri).`,
      );
      break;
    }
    const outcome = await attachTextFile(
      file,
      {
        ...handlers,
        onMessage: () => {},
        // Contesto cambiato: la base è l'ultimo inserimento di questa
        // sequenza, non la bozza d'origine riletta (che potrebbe non
        // essere stata salvata): il secondo file non sovrascrive il primo.
        getStaleBase: () => {
          const stored = handlers.getStaleBase?.() ?? "";
          return lastNext !== undefined && !stored.includes(lastNext)
            ? lastNext
            : stored;
        },
      },
      // Bozza viva se il contesto è lo stesso (include quanto digitato
      // durante la lettura); se è cambiato getCurrent è null e
      // l'inserimento va nella bozza d'origine, mai nella vista nuova.
      // Se la bozza viva non riflette ancora l'inserimento precedente
      // (stato non aggiornato), vale lo snapshot della sequenza.
      () => {
        const live = handlers.getCurrent();
        if (live === null) return undefined;
        return lastNext !== undefined && !live.includes(lastNext)
          ? lastNext
          : live;
      },
    );
    if (outcome.inserted) {
      inserted += 1;
      if (outcome.truncated) truncated = true;
      if (outcome.next !== undefined) lastNext = outcome.next;
    } else {
      // Causa per file dal messaggio singolo: un riepilogo generico
      // attribuirebbe a tutti la stessa causa, anche falsa.
      rejected += 1;
      failures.push(outcome.message);
    }
  }
  const parts: string[] = [];
  if (inserted > 0) {
    // Dove sono finiti i file si giudica dal contesto finale: se
    // ora siamo altrove, la bozza che li contiene è quella
    // d'origine anche se qualche file era entrato prima del cambio.
    const where =
      handlers.getCurrent() === null
        ? "nella bozza della conversazione precedente"
        : "nella bozza";
    parts.push(
      inserted === 1
        ? `1 file inserito ${where}.`
        : `${inserted} file inseriti ${where}.`,
    );
  }
  if (truncated) {
    parts.push(
      "Uno o più file sono stati troncati al limite di 4.000 caratteri.",
    );
  }
  if (excess > 0) {
    rejected += excess;
    failures.push(
      `${excess} file non inseriti: al massimo ${TEXT_ATTACH_MAX_FILES} file alla volta.`,
    );
  }
  if (failures.length > 0) {
    parts.push(
      rejected === 1
        ? `1 file non inserito. ${failures.join(" ")}`
        : `File non inseriti: ${rejected}. ${failures.join(" ")}`,
    );
  }
  handlers.onMessage(parts.join(" "));
}

/**
 * Pulsante «Allega testo»: scelta file reale, lettura locale, inserimento
 * in bozza. Il trascinamento sullo stesso composer usa attachTextFiles.
 */
export function TextAttachButton(handlers: TextAttachHandlers) {
  const inputRef = useRef<HTMLInputElement>(null);
  return (
    <>
      <button
        type="button"
        className="button button--ghost text-attach"
        title="Allega file di testo: vengono letti sul dispositivo e inseriti nella bozza"
        onClick={() => inputRef.current?.click()}
      >
        <Paperclip size={15} strokeWidth={1.75} aria-hidden="true" />
        Allega testo
      </button>
      <input
        ref={inputRef}
        type="file"
        multiple
        className="text-attach-input"
        tabIndex={-1}
        aria-hidden="true"
        // Niente accept: nomi senza estensione noti (README, LICENSE,
        // Makefile, Dockerfile) devono essere selezionabili come nel
        // trascinamento; decide isTextAttachment con rifiuto dichiarato.
        onChange={(event) => {
          const files = Array.from(event.target.files ?? []);
          event.target.value = "";
          if (files.length > 0) void attachTextFiles(files, handlers);
        }}
      />
    </>
  );
}
