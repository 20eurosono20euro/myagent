/**
 * Scaricamento locale di un blocco di codice (pattern azioni sulle
 * risposte Hermes/DeepSeek, riscritto da zero): il file nasce sul
 * dispositivo dal solo testo già mostrato, senza rete né backend.
 * L'estensione viene dal linguaggio dichiarato nella recinzione solo
 * se è un linguaggio noto: un'etichetta inventata o ostile non deve
 * poter scegliere estensioni eseguibili o percorsi, quindi il resto
 * diventa `.txt`.
 */

const EXTENSIONS: Record<string, string> = {
  bash: "sh",
  c: "c",
  cpp: "cpp",
  "c++": "cpp",
  csharp: "cs",
  "c#": "cs",
  css: "css",
  diff: "diff",
  go: "go",
  html: "html",
  java: "java",
  javascript: "js",
  js: "js",
  json: "json",
  jsx: "jsx",
  kotlin: "kt",
  markdown: "md",
  md: "md",
  php: "php",
  python: "py",
  py: "py",
  ruby: "rb",
  rust: "rs",
  rs: "rs",
  sh: "sh",
  shell: "sh",
  sql: "sql",
  swift: "swift",
  text: "txt",
  toml: "toml",
  ts: "ts",
  tsx: "tsx",
  typescript: "ts",
  xml: "xml",
  yaml: "yaml",
  yml: "yml",
  zsh: "sh",
};

/** Nome file sicuro per il blocco: sempre `codice.<estensione nota>`. */
export function codeFileName(language: string | null): string {
  const key = language?.toLowerCase() ?? "";
  // hasOwn: «constructor»/«__proto__» non sono linguaggi noti.
  const extension = Object.hasOwn(EXTENSIONS, key) ? EXTENSIONS[key] : "txt";
  return `codice.${extension}`;
}

/** Contenuto del file: codice esatto, con a-capo finale se manca. */
export function codeFileContent(code: string): string {
  return code.endsWith("\n") || code === "" ? code : `${code}\n`;
}
