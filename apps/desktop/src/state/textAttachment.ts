/**
 * Allegati di testo locali (pattern Hermes/DeepSeek, riscritto): finché il
 * backend non accetta upload, un file di testo scelto o trascinato viene
 * letto sul dispositivo e inserito nella bozza, con nome dichiarato e
 * troncamento mai silenzioso. Nessun invio, nessuna rete.
 */
import { graphemes } from "./truncate";

export const TEXT_ATTACHMENT_MAX_BYTES = 256 * 1024;

const TEXT_EXTENSIONS = new Set([
  "txt", "md", "markdown", "csv", "tsv", "json", "log", "xml", "yaml", "yml",
  "toml", "ini", "ts", "tsx", "js", "jsx", "mjs", "css", "html", "py", "rs",
  "go", "java", "c", "h", "cpp", "sh", "sql",
]);

/** File di testo comuni senza estensione (MIME spesso vuoto). */
const TEXT_FILENAMES = new Set([
  "readme", "license", "licence", "makefile", "dockerfile",
  ".gitignore", ".gitattributes", ".editorconfig",
]);

export function isTextAttachment(name: string, type: string): boolean {
  if (type.startsWith("text/") || type === "application/json") return true;
  // Nome noto senza estensione: il contenuto resta controllato
  // (decodifica rigorosa + NUL) prima dell'inserimento in bozza.
  if (TEXT_FILENAMES.has(name.trim().toLowerCase())) return true;
  const ext = name.split(".").pop()?.toLowerCase() ?? "";
  // Estensione nota sufficiente anche con MIME applicativo dichiarato
  // dal sistema (.xml, .yaml, .sh, .sql…): il controllo sul contenuto
  // (NUL) resta a guardia dei binari rinominati.
  return TEXT_EXTENSIONS.has(ext);
}

/**
 * Decodifica con riconoscimento BOM: UTF-16 LE/BE (Blocco note Windows)
 * e UTF-8; senza BOM si assume UTF-8. Il contenuto binario resta
 * rifiutato dal controllo NUL in mergeTextAttachment.
 */
export function decodeTextAttachment(bytes: Uint8Array): string {
  // Decodifica rigorosa: un file Latin-1/Windows-1252 (accenti italiani
  // comuni) non deve entrare in bozza con caratteri di sostituzione
  // silenziosi; l'errore viene dichiarato da chi chiama.
  if (bytes[0] === 0xff && bytes[1] === 0xfe) {
    return new TextDecoder("utf-16le", { fatal: true }).decode(bytes);
  }
  if (bytes[0] === 0xfe && bytes[1] === 0xff) {
    return new TextDecoder("utf-16be", { fatal: true }).decode(bytes);
  }
  return new TextDecoder("utf-8", { fatal: true }).decode(bytes);
}

export interface MergedAttachment {
  text: string;
  /** Caratteri di contenuto effettivamente inseriti. */
  inserted: number;
  truncated: boolean;
}

/** Inserisce il contenuto in coda alla bozza rispettando il limite. */
export function mergeTextAttachment(
  current: string,
  name: string,
  content: string,
  maxLength: number,
): MergedAttachment | null {
  const body = content.replace(/\r\n?/g, "\n").trimEnd();
  if (!body || body.includes("\0")) return null;
  const separator = current === "" ? "" : current.endsWith("\n") ? "\n" : "\n\n";
  const header = `${separator}[File: ${name}]\n`;
  const room = maxLength - current.length - header.length;
  if (room <= 0) return null;
  // Taglio su confine di grafema: slice per unità UTF-16 può lasciare
  // metà coppia surrogata (emoji) o spezzare sequenze ZWJ/bandiere.
  let insertedBody = "";
  for (const part of graphemes(body)) {
    if (insertedBody.length + part.length > room) break;
    insertedBody += part;
  }
  // Nemmeno il primo grafema ci sta: niente intestazione vuota.
  if (insertedBody === "") return null;
  return {
    text: current + header + insertedBody,
    inserted: insertedBody.length,
    truncated: insertedBody.length < body.length,
  };
}
