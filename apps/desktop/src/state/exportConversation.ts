/**
 * Esportazione locale della conversazione in Markdown (pattern azioni
 * DeepSeek / comando esporta Claw Code, riscritto da zero). Esporta solo i
 * messaggi già caricati in questa schermata: niente messaggi non paginati,
 * niente metadati inventati (modello/costi solo quando arriveranno dal
 * server, vedi dritte per il lead in AGENT_COORDINATION.md).
 */

export interface ExportToolCall {
  title: string;
  status: "done" | "failed";
  command?: string;
  output?: string;
}

export interface ExportMessage {
  role: "user" | "assistant";
  text: string;
  toolCalls?: ExportToolCall[];
}

export interface ExportConversation {
  title: string;
  messages: ExportMessage[];
}

const toolStatusLabels: Record<ExportToolCall["status"], string> = {
  done: "Completato",
  failed: "Non riuscito",
};

/** Nome file sicuro dal titolo: minuscole, senza accenti, trattini. */
export function exportFileName(title: string): string {
  const slug = title
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 60)
    .replace(/-+$/g, "");
  return `${slug || "conversazione"}.md`;
}

function fence(text: string): string {
  // La recinzione deve essere più lunga di qualsiasi sequenza di backtick
  // nel contenuto, altrimenti l'output chiuderebbe il blocco in anticipo.
  const longest = Math.max(
    0,
    ...(text.match(/`+/g) ?? []).map((run) => run.length),
  );
  const ticks = "`".repeat(Math.max(3, longest + 1));
  return `${ticks}\n${text}\n${ticks}`;
}

/** Titoli su una riga: un a capo nel titolo non inietta Markdown. */
function singleLine(text: string): string {
  return text.replace(/\s+/g, " ").trim();
}

export function conversationToMarkdown(
  conversation: ExportConversation,
  options: { example?: boolean } = {},
): string {
  const lines: string[] = [`# ${singleLine(conversation.title) || "Conversazione"}`, ""];
  if (options.example) {
    lines.push(
      "> Conversazione di esempio: contenuti inventati, nessun server interpellato.",
      "",
    );
  }
  for (const message of conversation.messages) {
    lines.push(message.role === "user" ? "## Tu" : "## mYagent", "");
    // Solo righe vuote di bordo: indentazione e spazi del testo
    // (codice indentato in testa) restano fedeli all'originale.
    lines.push(message.text.replace(/^\n+|\n+$/g, ""), "");
    if (message.toolCalls?.length) {
      lines.push("### Azioni", "");
      for (const call of message.toolCalls) {
        lines.push(`- ${singleLine(call.title)} — ${toolStatusLabels[call.status]}`);
        if (call.command) lines.push("", fence(call.command), "");
        if (call.output) lines.push(fence(call.output), "");
      }
      lines.push("");
    }
  }
  return `${lines.join("\n").trimEnd()}\n`;
}
