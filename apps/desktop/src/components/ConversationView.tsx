import { Fragment, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import type { FormEvent, KeyboardEvent, ReactNode } from "react";
import { ChevronDown, ChevronUp, Download, FileText, Image as ImageIcon, PanelRight, Pencil, Printer, Search, Terminal, X } from "lucide-react";
import {
  conversations,
  type ToolCallPreview,
} from "../preview/conversations";
import { useDataSource } from "../state/DataSourceProvider";
import {
  conversationDraftKey,
  readSessionText,
  writeSessionText,
} from "../state/sessionDraft";
import { readPromptHistory, recordPrompt, usePromptHistory } from "../state/promptHistory";
import { countOccurrences, splitByQuery } from "../state/findInConversation";
import {
  imageDescription,
  imageHostSuffix,
  linkHostSuffix,
  parseInlineSegments,
  parseMessageBlocks,
  visibleMessageText,
  type InlineSegment,
  type ListBlock,
  type MessageBlock,
} from "../state/messageBlocks";
import {
  activePromptIndex,
  promptMarkers,
  PROMPT_TIMELINE_MIN,
} from "../state/promptTimeline";
import { formatGrouped } from "./UsageSection";
import {
  conversationToMarkdown,
  exportFileName,
} from "../state/exportConversation";
import { speechChunks } from "../state/readAloud";
import { reducedMotionActive } from "../state/displayPrefs";
import { codeFileContent, codeFileName } from "../state/codeDownload";
import {
  loadResponseFeedback,
  parseResponseFeedback,
  RESPONSE_FEEDBACK_STORAGE_KEY,
  saveResponseFeedback,
  syncResponseFeedbackCache,
  toggleResponseFeedback,
  type ResponseRating,
} from "../state/responseFeedback";
import { shouldShowScrollToBottom } from "../state/threadScroll";
import {
  applyConversationTitles,
  CONVERSATION_TITLES_EVENT,
  CONVERSATION_TITLES_STORAGE_KEY,
  CONVERSATION_TITLE_MAX_LENGTH,
  loadConversationTitles,
  normalizeConversationTitle,
  parseConversationTitles,
  renameConversation,
  saveConversationTitles,
  syncConversationTitlesCache,
} from "../state/conversationTitles";
import { capTextUnits, graphemes } from "../state/truncate";
import {
  conversationSummaryLabel,
  countWords,
} from "../state/conversationSummary";
import { SlashCommandList, useSlashPalette } from "./SlashCommands";
import { attachTextFiles, TextAttachButton } from "./TextAttach";
import { PreparedViewState, ViewState, type ViewStatus } from "./ViewState";

const COMPOSER_MAX_HEIGHT = 160;
/** Stesso limite del composer Home: bozze coerenti e sessionStorage bounded. */
const COMPOSER_MAX_LENGTH = 4000;

const toolStatusLabels: Record<ToolCallPreview["status"], string> = {
  done: "Completato",
  failed: "Non riuscito",
};

const toolKindIcons = {
  file: FileText,
  shell: Terminal,
} as const;

function conversationIdFromHash(): string | null {
  const prefix = "#/conversations/";
  const { hash } = window.location;
  if (!hash.startsWith(prefix)) return null;
  const raw = hash.slice(prefix.length).split(/[/?#]/)[0];
  if (!raw) return null;
  try {
    return decodeURIComponent(raw);
  } catch {
    return raw;
  }
}

function resolveConversationId(id: string | null): string {
  return conversations.find((item) => item.id === id)?.id ?? conversations[0].id;
}

/**
 * Link di una risposta: solo http/https già verificati dal parser,
 * nuova scheda con rel protetto (nella webview desktop la navigazione
 * in posto porterebbe via l'app). L'etichetta diversa dall'URL mostra
 * il dominio a fianco: la destinazione si giudica prima del clic.
 */
function MessageLink({
  segment,
  children,
  hostSuffix,
}: {
  segment: Extract<InlineSegment, { type: "link" }>;
  children: ReactNode;
  /** Suffisso dominio già reso (evidenziato in Trova); default: testo. */
  hostSuffix?: ReactNode;
}) {
  const suffix = hostSuffix ?? linkHostSuffix(segment);
  return (
    <a
      className={`chat-msg__link${suffix ? " chat-msg__link--labelled" : ""}`}
      href={segment.href}
      target="_blank"
      rel="noopener noreferrer"
    >
      {children}
      {suffix ? <span className="chat-msg__link-host">{suffix}</span> : null}
      <span className="sr-only"> (si apre in una nuova scheda)</span>
    </a>
  );
}

/**
 * Immagine di una risposta (pattern Hermes/DeepSeek, riscritto da
 * zero): segnaposto con descrizione e dominio, la rete verso l'host
 * terzo parte solo al clic su «Mostra immagine» (niente caricamento
 * automatico, niente referrer). Nascondi smonta l'immagine; un errore
 * di caricamento è dichiarato con riprova e apertura dell'originale.
 */
function MessageImage({
  segment,
  description,
  hostSuffix,
}: {
  segment: Extract<InlineSegment, { type: "image" }>;
  /** Descrizione/dominio già resi (evidenziati in Trova); default: testo. */
  description?: ReactNode;
  hostSuffix?: ReactNode;
}) {
  const [shown, setShown] = useState(false);
  const [status, setStatus] = useState<"loading" | "loaded" | "error">("loading");
  const [attempt, setAttempt] = useState(0);
  const label = imageDescription(segment);
  const suffix = hostSuffix ?? imageHostSuffix(segment);
  return (
    <span className="chat-image">
      <span className="chat-image__head">
        <ImageIcon aria-hidden="true" size={16} />
        <span className="chat-image__desc">{description ?? label}</span>
        {suffix ? <span className="chat-image__host">{suffix}</span> : null}
      </span>
      <span className="chat-image__actions">
        <button
          type="button"
          className="chat-image__toggle"
          aria-expanded={shown}
          onClick={() => {
            if (!shown) setStatus("loading");
            setShown((value) => !value);
          }}
        >
          {shown ? "Nascondi immagine" : "Mostra immagine"}
        </button>
        {shown && status === "loading" ? (
          <span className="chat-image__status" role="status">Caricamento…</span>
        ) : null}
      </span>
      {shown && status === "error" ? (
        <span className="chat-image__error" role="status">
          Immagine non caricata.{" "}
          <button
            type="button"
            className="chat-image__retry"
            onClick={() => {
              setAttempt((value) => value + 1);
              setStatus("loading");
            }}
          >
            Riprova
          </button>{" "}
          <a
            className="chat-image__original"
            href={segment.src}
            target="_blank"
            rel="noopener noreferrer"
          >
            Apri originale
            <span className="sr-only"> (si apre in una nuova scheda)</span>
          </a>
        </span>
      ) : null}
      {shown && status !== "error" ? (
        <img
          key={attempt}
          className="chat-image__img"
          src={segment.src}
          alt={label}
          referrerPolicy="no-referrer"
          decoding="async"
          onLoad={() => setStatus("loaded")}
          onError={() => setStatus("error")}
        />
      ) : null}
    </span>
  );
}

function renderInlineSegments(
  segments: InlineSegment[],
  prefix = "inline",
): ReactNode[] {
  // Stesse chiavi del percorso con evidenziazione Trova: aprire o
  // chiudere la ricerca non deve rimontare MessageImage (stato
  // mostrata/errore perso) né altri componenti con stato.
  return segments.map((segment, index) => {
    const key = `${prefix}-${index}`;
    switch (segment.type) {
      case "code":
        return (
          <code className="chat-inline-code" key={key}>
            {segment.text}
          </code>
        );
      case "link":
        return (
          <MessageLink segment={segment} key={key}>
            {renderInlineSegments(segment.children, key)}
          </MessageLink>
        );
      case "image":
        return <MessageImage segment={segment} key={key} />;
      case "strong":
        return <strong key={key}>{renderInlineSegments(segment.children, key)}</strong>;
      case "emphasis":
        return <em key={key}>{renderInlineSegments(segment.children, key)}</em>;
      case "strike":
        return <s key={key}>{renderInlineSegments(segment.children, key)}</s>;
      default:
        return <Fragment key={key}>{segment.text}</Fragment>;
    }
  });
}

function renderInline(text: string): ReactNode[] {
  return renderInlineSegments(parseInlineSegments(text));
}

/**
 * Testo con le occorrenze della ricerca evidenziate. `counter` porta il
 * numero di occorrenze già viste (messaggi e blocchi precedenti), così
 * l'occorrenza attiva è unica in tutta la conversazione. Nel codice
 * `inline` è falso: gli apici inversi restano letterali.
 */
function renderMessageText(
  text: string,
  query: string,
  counter: { seen: number },
  activeMatch: number,
  inline = true,
): ReactNode[] {
  // Prima i segmenti inline (codice, link, testo), poi la ricerca dentro
  // ciascuna parte visibile: apici inversi e URL nascosti non si vedono,
  // quindi non entrano nel conteggio; etichetta e dominio del link sì.
  const parts: InlineSegment[] = inline
    ? parseInlineSegments(text)
    : [{ type: "text", text }];
  const highlight = (value: string, keyPrefix: string): ReactNode[] =>
    splitByQuery(value, query).map((segment, index): ReactNode => {
      if (!segment.match) return segment.text;
      const globalIndex = counter.seen;
      counter.seen += 1;
      return (
        <mark
          className={`chat-find-mark${globalIndex === activeMatch ? " chat-find-mark--active" : ""}`}
          key={`${keyPrefix}-${index}`}
        >
          {segment.text}
        </mark>
      );
    });
  // Ricorsione sulle foglie visibili: i marcatori di enfasi non si
  // vedono e non entrano nel conteggio, il testo in grassetto/corsivo/
  // barrato si evidenzia dentro il suo elemento.
  const renderParts = (segments: InlineSegment[], prefix: string): ReactNode[] =>
    segments.map((part, partIndex): ReactNode => {
      const key = `${prefix}-${partIndex}`;
      switch (part.type) {
        case "code":
          return (
            <code className="chat-inline-code" key={key}>
              {highlight(part.text, key)}
            </code>
          );
        case "link": {
          const suffix = linkHostSuffix(part);
          return (
            <MessageLink
              segment={part}
              key={key}
              hostSuffix={suffix ? highlight(suffix, `${key}-host`) : ""}
            >
              {renderParts(part.children, key)}
            </MessageLink>
          );
        }
        case "image": {
          const suffix = imageHostSuffix(part);
          return (
            <MessageImage
              segment={part}
              key={key}
              description={highlight(imageDescription(part), key)}
              hostSuffix={suffix ? highlight(suffix, `${key}-host`) : ""}
            />
          );
        }
        case "strong":
          return <strong key={key}>{renderParts(part.children, key)}</strong>;
        case "emphasis":
          return <em key={key}>{renderParts(part.children, key)}</em>;
        case "strike":
          return <s key={key}>{renderParts(part.children, key)}</s>;
        default:
          return <Fragment key={key}>{highlight(part.text, key)}</Fragment>;
      }
    });
  return renderParts(parts, "inline");
}

/**
 * Area codice: fermata da tastiera solo quando scorre davvero (come la
 * tabella Utilizzo), con ruolo region perché il nome accessibile su un
 * `pre` generico verrebbe ignorato dagli screen reader.
 */
function CodePre({ label, children }: { label: string; children: ReactNode }) {
  const ref = useRef<HTMLPreElement>(null);
  const [scrollable, setScrollable] = useState(true);
  useLayoutEffect(() => {
    const pre = ref.current;
    if (!pre) return;
    const update = () =>
      setScrollable(pre.scrollWidth > pre.clientWidth + 1 || pre.scrollHeight > pre.clientHeight + 1);
    update();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(update);
    observer.observe(pre);
    // Anche il contenuto: la scala testo allarga il codice senza
    // cambiare la larghezza del contenitore.
    if (pre.firstElementChild) observer.observe(pre.firstElementChild);
    return () => observer.disconnect();
  }, [children]);
  return (
    <pre
      ref={ref}
      className="chat-code__pre"
      role="region"
      tabIndex={scrollable ? 0 : -1}
      aria-label={label}
    >
      <code>{children}</code>
    </pre>
  );
}

/**
 * Tabella del messaggio (pattern risposte Hermes/DeepSeek): scorre nel
 * suo contenitore su schermi stretti, fermata da tastiera solo quando
 * scorre davvero. Intestazioni con scope, allineamento dichiarato dal
 * separatore Markdown, celle come testo (codice inline incluso).
 */
function MessageTable({
  block,
  contextLabel,
  renderText,
}: {
  block: Extract<MessageBlock, { type: "table" }>;
  contextLabel: string;
  renderText: (value: string) => ReactNode;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [scrollable, setScrollable] = useState(true);
  useLayoutEffect(() => {
    const wrap = ref.current;
    if (!wrap) return;
    const update = () => setScrollable(wrap.scrollWidth > wrap.clientWidth + 1);
    update();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(update);
    observer.observe(wrap);
    if (wrap.firstElementChild) observer.observe(wrap.firstElementChild);
    return () => observer.disconnect();
  }, [block]);
  const alignClass = (index: number) => {
    const alignment = block.alignments[index];
    return alignment ? `chat-table__cell--${alignment}` : undefined;
  };
  return (
    <div
      ref={ref}
      className="chat-table-wrap"
      role="region"
      tabIndex={scrollable ? 0 : -1}
      aria-label={`Tabella${contextLabel}`}
    >
      <table className="chat-table">
        <thead>
          <tr>
            {block.header.map((cell, index) => (
              <th key={index} scope="col" className={alignClass(index)}>
                {renderText(cell)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {block.rows.map((row, rowIndex) => (
            <tr key={rowIndex}>
              {row.map((cell, index) => (
                <td key={index} className={alignClass(index)}>
                  {renderText(cell)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/**
 * Occorrenze evidenziabili di «Trova»: conteggio coerente con
 * l'evidenziazione, che cerca dentro ciascun segmento renderizzato
 * (testo normale e codice inline separati, codice recintato intero).
 * Una frase a cavallo del codice inline non è evidenziabile e non
 * viene contata, invece di risultare «1 di 1» invisibile.
 */
function countFindMatches(text: string, query: string): number {
  let total = 0;
  for (const block of parseMessageBlocks(text)) {
    if (block.type === "code") {
      // Anche l'etichetta linguaggio visibile («python», «Codice»).
      total += countOccurrences(block.language ?? "Codice", query);
      total += countOccurrences(block.code, query);
      continue;
    }
    const listTexts = (list: ListBlock): string[] =>
      list.items.flatMap((item) => [
        item.text,
        ...(item.children ?? []).flatMap(listTexts),
      ]);
    const texts =
      block.type === "list"
        ? listTexts(block)
        : block.type === "quote"
          ? block.paragraphs
          : block.type === "rule"
            ? []
            : block.type === "table"
              ? [block.header, ...block.rows].flat()
              : [block.text];
    for (const value of texts) {
      // Stesse foglie dell'evidenziazione: marcatori di enfasi e URL
      // nascosti fuori, etichetta e dominio del link contati a parte.
      const countSegments = (segments: InlineSegment[]) => {
        for (const part of segments) {
          switch (part.type) {
            case "link":
              countSegments(part.children);
              total += countOccurrences(linkHostSuffix(part), query);
              break;
            case "image":
              total += countOccurrences(imageDescription(part), query);
              total += countOccurrences(imageHostSuffix(part), query);
              break;
            case "strong":
            case "emphasis":
            case "strike":
              countSegments(part.children);
              break;
            default:
              total += countOccurrences(part.text, query);
          }
        }
      };
      countSegments(parseInlineSegments(value));
    }
  }
  return total;
}

/**
 * Corpo del messaggio a blocchi (pattern risposte Hermes/DeepSeek):
 * paragrafi, titoli, elenchi e codice recintato con etichetta linguaggio
 * e copia locale. Solo il sottoinsieme sicuro di messageBlocks: niente
 * HTML, il resto resta testo.
 */
function MessageBody({
  text,
  messageId,
  contextLabel,
  findQuery,
  matchOffset,
  activeMatch,
  copyFeedback,
  onCopyCode,
  onDownloadCode,
}: {
  text: string;
  messageId: string;
  /** Posizione/anteprima del messaggio: distingue copie di codice uguali. */
  contextLabel: string;
  findQuery: string | null;
  matchOffset: number;
  activeMatch: number;
  copyFeedback: { id: string; ok: boolean; nonce: number; text?: string } | null;
  onCopyCode: (key: string, code: string) => void;
  onDownloadCode: (key: string, language: string | null, code: string) => void;
}) {
  const blocks = parseMessageBlocks(text);
  const counter = { seen: matchOffset };
  const renderText = (value: string, inline = true): ReactNode =>
    findQuery
      ? renderMessageText(value, findQuery, counter, activeMatch, inline)
      : inline
        ? renderInline(value)
        : value;

  // Elenco anche annidato: le sotto-voci stanno dentro la voce padre,
  // così ordine di lettura, Trova e screen reader seguono il DOM.
  const renderList = (block: ListBlock, key: number | string): ReactNode => {
    const Tag = block.ordered ? "ol" : "ul";
    return (
      <Tag
        className="chat-msg__list"
        key={key}
        {...(block.ordered && block.start !== undefined ? { start: block.start } : {})}
      >
        {block.items.map((item, itemIndex) => {
          const children = (item.children ?? []).map((child, childIndex) =>
            renderList(child, `${itemIndex}-${childIndex}`),
          );
          return item.checked === null ? (
            <li key={itemIndex}>
              {renderText(item.text)}
              {children}
            </li>
          ) : (
            // Lista di controllo di sola lettura: casella disegnata,
            // non un controllo finto; lo stato è testo sr-only.
            <li
              key={itemIndex}
              className={`chat-msg__task chat-msg__task--${item.checked ? "done" : "todo"}`}
            >
              <div className="chat-msg__task-row">
                <span className="chat-msg__task-box" aria-hidden="true">
                  {item.checked ? "✓" : ""}
                </span>
                <span className="sr-only">
                  {item.checked ? "Completata: " : "Da fare: "}
                </span>
                <span className="chat-msg__task-text">
                  {renderText(item.text)}
                </span>
              </div>
              {children}
            </li>
          );
        })}
      </Tag>
    );
  };

  const renderBlock = (block: MessageBlock, index: number): ReactNode => {
    switch (block.type) {
      case "heading": {
        const Tag = (`h${block.level + 2}`) as "h3" | "h4" | "h5";
        return (
          <Tag className="chat-msg__heading" key={index}>
            {renderText(block.text)}
          </Tag>
        );
      }
      case "list":
        return renderList(block, index);
      case "quote":
        return (
          <blockquote className="chat-msg__quote" key={index}>
            {block.paragraphs.map((paragraph, paragraphIndex) => (
              <p className="chat-msg__paragraph" key={paragraphIndex}>
                {renderText(paragraph)}
              </p>
            ))}
          </blockquote>
        );
      case "rule":
        return <hr className="chat-msg__rule" key={index} />;
      case "code": {
        const key = `${messageId}:code:${index}`;
        const label = block.language ?? "Codice";
        return (
          <div className="chat-code" key={index}>
            <div className="chat-code__head">
              <span className="chat-code__lang">{renderText(label, false)}</span>
              <span className="chat-code__feedback" role="status">
                <span key={copyFeedback?.nonce ?? 0}>
                {copyFeedback?.id === key
                  ? (copyFeedback.text ??
                    (copyFeedback.ok
                      ? "Codice copiato."
                      : "Copia non riuscita."))
                  : ""}
                </span>
              </span>
              <button
                type="button"
                className="chat-code__copy"
                aria-label={`Copia codice${block.language ? ` ${block.language}` : ""}${contextLabel}`}
                onClick={() => onCopyCode(key, block.code)}
              >
                Copia codice
              </button>
              <button
                type="button"
                className="chat-code__copy chat-code__download"
                aria-label={`Scarica codice${block.language ? ` ${block.language}` : ""} come file ${codeFileName(block.language)}${contextLabel}`}
                onClick={() => onDownloadCode(key, block.language, block.code)}
              >
                Scarica
              </button>
            </div>
            <CodePre
              label={`Blocco di codice${block.language ? ` ${block.language}` : ""}${contextLabel}`}
            >
              {renderText(block.code, false)}
            </CodePre>
          </div>
        );
      }
      case "table":
        return (
          <MessageTable
            key={index}
            block={block}
            contextLabel={contextLabel}
            renderText={(value) => renderText(value)}
          />
        );
      default:
        return (
          <p className="chat-msg__paragraph" key={index}>
            {renderText(block.text)}
          </p>
        );
    }
  };

  return <div className="chat-msg__text">{blocks.map(renderBlock)}</div>;
}

function ToolCallRow({
  call,
  onPreview,
}: {
  call: ToolCallPreview;
  onPreview: (call: ToolCallPreview, trigger: HTMLButtonElement) => void;
}) {
  const Icon = toolKindIcons[call.kind];
  return (
    <details className="chat-tool">
      <summary
        className="chat-tool__summary"
        aria-label={`${call.title}: ${toolStatusLabels[call.status]}`}
      >
        <Icon className="chat-tool__icon" size={15} strokeWidth={1.75} aria-hidden="true" />
        <span className="chat-tool__title">{call.title}</span>
        <span className={`chat-tool__status chat-tool__status--${call.status}`}>
          {toolStatusLabels[call.status]}
        </span>
        <ChevronDown
          className="chat-tool__chevron"
          size={14}
          strokeWidth={1.75}
          aria-hidden="true"
        />
      </summary>
      <div className="chat-tool__body">
        {call.command ? <code className="chat-tool__command">{call.command}</code> : null}
        {call.output ? <pre className="chat-tool__output">{call.output}</pre> : null}
        {call.command || call.output ? (
          <button
            type="button"
            className="chat-tool__preview"
            aria-label={`Anteprima di ${call.title}`}
            onClick={(event) => onPreview(call, event.currentTarget)}
          >
            <PanelRight size={14} strokeWidth={1.75} aria-hidden="true" />
            Anteprima
          </button>
        ) : null}
      </div>
    </details>
  );
}

/**
 * Timeline azioni collassata: un solo blocco «N azioni» con l'esito
 * complessivo, espandibile sulle singole righe (comando/output). Con i dati
 * veri dello streaming serviranno anche stato in corso e durata: vedi
 * dritte per il lead in AGENT_COORDINATION.md.
 */
function ToolTimeline({
  calls,
  onPreview,
}: {
  calls: ToolCallPreview[];
  onPreview: (call: ToolCallPreview, trigger: HTMLButtonElement) => void;
}) {
  const failed = calls.filter((call) => call.status === "failed").length;
  const summary =
    failed > 0
      ? `${failed} non riuscit${failed === 1 ? "a" : "e"}`
      : calls.length === 1
        ? "Completata"
        : "Completate";
  return (
    <details className="chat-tools-group">
      <summary
        className="chat-tools-group__summary"
        aria-label={`${calls.length} ${calls.length === 1 ? "azione" : "azioni"}: ${summary}`}
      >
        <span className="chat-tools-group__count">
          {calls.length} {calls.length === 1 ? "azione" : "azioni"}
        </span>
        <span
          className={`chat-tool__status chat-tool__status--${failed > 0 ? "failed" : "done"}`}
        >
          {summary}
        </span>
        <ChevronDown
          className="chat-tool__chevron"
          size={14}
          strokeWidth={1.75}
          aria-hidden="true"
        />
      </summary>
      <div className="chat-tools-group__body">
        {calls.map((call) => (
          <ToolCallRow call={call} key={call.id} onPreview={onPreview} />
        ))}
      </div>
    </details>
  );
}

export interface ConversationViewProps {
  status?: ViewStatus;
  onRetry?: () => void;
  /** Anteprima modale (<1100px) aperta/chiusa: la shell si rende inerte. */
  onPreviewModalChange?: (open: boolean) => void;
}

export function ConversationView({ status = "ready", onRetry, onPreviewModalChange }: ConversationViewProps = {}) {
  const { exampleMode, openExamples, source } = useDataSource();
  const [selectedId, setSelectedId] = useState(() =>
    resolveConversationId(conversationIdFromHash()),
  );
  // Titoli personalizzati su questo dispositivo (pattern cronologia
  // DeepSeek): applicati a intestazione, selettore ed export; sidebar,
  // palette e titolo documento si riallineano via evento/storage.
  const [conversationTitles, setConversationTitles] = useState(
    loadConversationTitles,
  );
  const titledConversations = applyConversationTitles(
    conversations,
    conversationTitles,
  );
  const originalConversation =
    conversations.find((item) => item.id === selectedId) ?? conversations[0];
  const conversation =
    titledConversations.find((item) => item.id === selectedId) ??
    originalConversation;
  // Riepilogo intestazione: solo messaggi caricati e testo visibile,
  // nessun totale inventato (pattern status Hermes).
  const summaryLabel = useMemo(
    () =>
      conversationSummaryLabel({
        messageCount: conversation.messages.length,
        wordCount: conversation.messages.reduce(
          (total, message) =>
            total +
            countWords(visibleMessageText(parseMessageBlocks(message.text))),
          0,
        ),
        actionCount: conversation.messages.reduce(
          (total, message) => total + (message.toolCalls?.length ?? 0),
          0,
        ),
        example: exampleMode,
      }),
    [conversation.messages, exampleMode],
  );
  const [renameOpen, setRenameOpen] = useState(false);
  const [renameDraft, setRenameDraft] = useState("");
  const [renameFeedback, setRenameFeedback] = useState<{
    text: string;
    nonce: number;
  } | null>(null);
  useEffect(() => {
    function refreshTitles() {
      setConversationTitles(loadConversationTitles());
    }
    function onStorage(event: StorageEvent) {
      if (event.key === CONVERSATION_TITLES_STORAGE_KEY || event.key === null) {
        syncConversationTitlesCache();
        setConversationTitles(parseConversationTitles(event.newValue));
      }
    }
    window.addEventListener(CONVERSATION_TITLES_EVENT, refreshTitles);
    window.addEventListener("storage", onStorage);
    return () => {
      window.removeEventListener(CONVERSATION_TITLES_EVENT, refreshTitles);
      window.removeEventListener("storage", onStorage);
    };
  }, []);
  useEffect(() => {
    if (!renameFeedback) return;
    const timer = window.setTimeout(() => setRenameFeedback(null), 4000);
    return () => window.clearTimeout(timer);
  }, [renameFeedback]);
  const [input, setInput] = useState(() =>
    capTextUnits(readSessionText(conversationDraftKey(selectedId)), COMPOSER_MAX_LENGTH),
  );
  const [composerNotice, setComposerNotice] = useState<string | null>(null);
  // Nonce: Invia ripetuto con lo stesso avviso deve riannunciarlo.
  const [composerNoticeNonce, setComposerNoticeNonce] = useState(0);
  // Ogni avviso nuovo (anche identico al precedente) va ri-annunciato:
  // il nonce rimonta il nodo della live region.
  function announceComposerNotice(text: string | null) {
    setComposerNotice(text);
    if (text) setComposerNoticeNonce((nonce) => nonce + 1);
  }
  const [dropping, setDropping] = useState(false);
  const [copyFeedback, setCopyFeedback] = useState<{
    id: string;
    ok: boolean;
    nonce: number;
    text?: string;
  } | null>(null);
  const [promptHistory, setPromptHistory] = useState<string[]>(() => readPromptHistory());
  const [findOpen, setFindOpen] = useState(false);
  const [findQuery, setFindQuery] = useState("");
  const [activeMatch, setActiveMatch] = useState(0);
  const [findScrollNonce, setFindScrollNonce] = useState(0);
  const [activePromptId, setActivePromptId] = useState<string | null>(null);
  const [exportFeedback, setExportFeedback] = useState<{
    text: string;
    nonce: number;
  } | null>(null);
  // Lettura ad alta voce locale: id della risposta in lettura e gettone
  // per ignorare le callback di una lettura già fermata o sostituita.
  const [speakingId, setSpeakingId] = useState<string | null>(null);
  const [speechFeedback, setSpeechFeedback] = useState<{
    id: string;
    text: string;
    nonce: number;
  } | null>(null);
  function announceSpeechFeedback(id: string, text: string) {
    setSpeechFeedback((prev) => ({ id, text, nonce: (prev?.nonce ?? 0) + 1 }));
  }
  // Feedback Utile/Non utile: salvato solo su questo dispositivo finché
  // manca l'endpoint; l'annuncio lo dichiara, niente invio finto.
  const [responseFeedback, setResponseFeedback] = useState(loadResponseFeedback);
  const [ratingFeedback, setRatingFeedback] = useState<{
    id: string;
    text: string;
    nonce: number;
  } | null>(null);
  useEffect(() => {
    function onStorage(event: StorageEvent) {
      if (event.key === RESPONSE_FEEDBACK_STORAGE_KEY || event.key === null) {
        const next = parseResponseFeedback(event.newValue);
        syncResponseFeedbackCache();
        setResponseFeedback(next);
      }
    }
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);
  useEffect(() => {
    if (!ratingFeedback) return;
    const timer = window.setTimeout(() => setRatingFeedback(null), 4000);
    return () => window.clearTimeout(timer);
  }, [ratingFeedback]);
  function rateResponse(id: string, rating: ResponseRating) {
    const removing = responseFeedback[id] === rating;
    const next = toggleResponseFeedback(responseFeedback, id, rating);
    setResponseFeedback(next);
    const persisted = saveResponseFeedback(next);
    setRatingFeedback((prev) => ({
      id,
      text: removing
        ? persisted
          ? "Voto rimosso."
          : "Voto rimosso solo in questa sessione: lo storage non è scrivibile."
        : `Segnata come ${rating === "utile" ? "utile" : "non utile"}. ${
            persisted
              ? "Salvato su questo dispositivo."
              : "Salvato solo in questa sessione: lo storage non è scrivibile."
          }`,
      nonce: (prev?.nonce ?? 0) + 1,
    }));
  }
  const speechTokenRef = useRef(0);
  const copyTokenRef = useRef(0);
  // Valori correnti per gli allegati asincroni: riletti dopo la lettura
  // del file, con rilevamento del cambio conversazione.
  const inputValueRef = useRef(input);
  inputValueRef.current = input;
  const [highlightedId, setHighlightedId] = useState<string | null>(null);
  // «Torna all'ultimo messaggio» (pattern Hermes/DeepSeek): visibile solo
  // quando si è scorsi indietro oltre la soglia dal fondo.
  const [showScrollBottom, setShowScrollBottom] = useState(false);
  const scrollBottomButtonRef = useRef<HTMLButtonElement>(null);
  // Fermata da tastiera sulla regione messaggi solo se scorre davvero,
  // come codice/tabella/anteprima.
  const [threadScrollable, setThreadScrollable] = useState(true);
  // Preview rail (pattern Hermes): pannello laterale con comando/output
  // dell'azione scelta; si apre solo con contenuto reale caricato.
  const [previewCall, setPreviewCall] = useState<ToolCallPreview | null>(null);
  const previewBodyRef = useRef<HTMLDivElement>(null);
  const [previewBodyScrollable, setPreviewBodyScrollable] = useState(true);
  useLayoutEffect(() => {
    const body = previewBodyRef.current;
    if (!body) return;
    const update = () =>
      setPreviewBodyScrollable(
        body.scrollWidth > body.clientWidth + 1 ||
          body.scrollHeight > body.clientHeight + 1,
      );
    update();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(update);
    observer.observe(body);
    for (const child of body.children) observer.observe(child);
    return () => observer.disconnect();
  }, [previewCall]);
  const [previewCopyFeedback, setPreviewCopyFeedback] = useState<{
    text: string;
    nonce: number;
  } | null>(null);
  // Sotto 1100px l'anteprima copre la chat: è un dialogo modale (focus
  // trap + sfondo inert). Da 1100px la chat cede spazio: rail non modale.
  const [previewOverlay, setPreviewOverlay] = useState(
    () => window.matchMedia?.("(max-width: 1099px)").matches ?? false,
  );
  useEffect(() => {
    const query = window.matchMedia?.("(max-width: 1099px)");
    if (!query) return;
    const update = () => setPreviewOverlay(query.matches);
    update();
    query.addEventListener?.("change", update);
    return () => query.removeEventListener?.("change", update);
  }, []);
  useEffect(() => {
    onPreviewModalChange?.(Boolean(previewCall && previewOverlay));
  }, [previewCall, previewOverlay, onPreviewModalChange]);
  useEffect(() => () => onPreviewModalChange?.(false), [onPreviewModalChange]);
  // Rail non modale aperta: la barra di stato cede spazio (app.css).
  useEffect(() => {
    const open = Boolean(previewCall && !previewOverlay);
    document.body.classList.toggle("preview-rail-open", open);
    return () => document.body.classList.remove("preview-rail-open");
  }, [previewCall, previewOverlay]);
  const previewTriggerRef = useRef<HTMLButtonElement | null>(null);
  const previewCloseRef = useRef<HTMLButtonElement>(null);
  const previewPanelRef = useRef<HTMLElement>(null);
  const selectedIdRef = useRef(selectedId);
  selectedIdRef.current = selectedId;
  // Allegato completato da un'istanza precedente (vista cambiata e
  // tornata durante la lettura): la bozza salvata vince sullo stato
  // rimontato, altrimenti la prima digitazione la sovrascriverebbe.
  useEffect(() => {
    function onStorage(event: StorageEvent) {
      if (event.key !== conversationDraftKey(selectedIdRef.current)) return;
      if (event.newValue === null) return;
      const capped = capTextUnits(event.newValue, COMPOSER_MAX_LENGTH);
      if (capped === inputValueRef.current) return;
      inputValueRef.current = capped;
      setInput(capped);
      announceComposerNotice("Bozza aggiornata con il contenuto allegato.");
    }
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
    // announceComposerNotice usa solo setState: stabile per costruzione.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const findInputRef = useRef<HTMLInputElement>(null);
  const findButtonRef = useRef<HTMLButtonElement>(null);
  const renameButtonRef = useRef<HTMLButtonElement>(null);
  const renameInputRef = useRef<HTMLInputElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const threadScrollRef = useRef<HTMLDivElement>(null);
  const messageRefs = useRef(new Map<string, HTMLElement>());
  const highlightTimerRef = useRef<number | null>(null);
  const jumpFocusTimerRef = useRef<number | null>(null);
  const scrollFrameRef = useRef<number | null>(null);

  // Timeline dei prompt (pattern Hermes): un marker per messaggio utente
  // caricato, solo nelle conversazioni con abbastanza richieste.
  const markers = promptMarkers(conversation.messages);
  const showTimeline = markers.length >= PROMPT_TIMELINE_MIN;

  function updateActivePrompt() {
    const scroller = threadScrollRef.current;
    if (!scroller || markers.length === 0) return;
    const scrollerTop = scroller.getBoundingClientRect().top;
    const offsets = markers.map((marker) => {
      const element = messageRefs.current.get(marker.id);
      if (!element) return Number.POSITIVE_INFINITY;
      return (
        element.getBoundingClientRect().top - scrollerTop + scroller.scrollTop
      );
    });
    const index = activePromptIndex(
      offsets,
      scroller.scrollTop,
      scroller.clientHeight,
    );
    const nextId = markers[index]?.id ?? null;
    setActivePromptId((current) => (current === nextId ? current : nextId));
  }

  function updateScrollBottom() {
    const scroller = threadScrollRef.current;
    if (!scroller) return;
    setThreadScrollable(
      scroller.scrollHeight > scroller.clientHeight + 1 ||
        scroller.scrollWidth > scroller.clientWidth + 1,
    );
    const next = shouldShowScrollToBottom(scroller);
    if (!next && document.activeElement === scrollBottomButtonRef.current) {
      // Il pulsante si smonta mentre è focalizzato (scroll fino in
      // fondo, resize): il focus va alla regione messaggi, non a body.
      scroller.focus({ preventScroll: true });
    }
    setShowScrollBottom((current) => (current === next ? current : next));
  }

  function handleThreadScroll() {
    if (scrollFrameRef.current !== null) return;
    scrollFrameRef.current = window.requestAnimationFrame(() => {
      scrollFrameRef.current = null;
      updateActivePrompt();
      updateScrollBottom();
    });
  }

  function scrollToBottom() {
    const scroller = threadScrollRef.current;
    if (!scroller) return;
    const reducedMotion = reducedMotionActive();
    scroller.scrollTo?.({
      top: scroller.scrollHeight,
      behavior: reducedMotion ? "auto" : "smooth",
    });
    if (!scroller.scrollTo) scroller.scrollTop = scroller.scrollHeight;
    setShowScrollBottom(false);
    // Il pulsante sparisce: il focus va alla regione messaggi, non sul body.
    scroller.focus({ preventScroll: true });
  }

  function jumpToPrompt(id: string) {
    const element = messageRefs.current.get(id);
    if (!element) return;
    const reducedMotion = reducedMotionActive();
    element.scrollIntoView?.({
      block: "start",
      behavior: reducedMotion ? "auto" : "smooth",
    });
    // Il focus segue il salto: chi usa la tastiera continua a leggere da
    // lì. Con lo scroll morbido va dato a scorrimento finito, altrimenti
    // il browser può interrompere l'animazione a metà strada.
    if (jumpFocusTimerRef.current !== null) {
      window.clearTimeout(jumpFocusTimerRef.current);
      jumpFocusTimerRef.current = null;
    }
    if (reducedMotion) {
      element.focus({ preventScroll: true });
    } else {
      const activeAtJump = document.activeElement;
      jumpFocusTimerRef.current = window.setTimeout(() => {
        jumpFocusTimerRef.current = null;
        // Se nel frattempo l'utente ha spostato il focus (Tab), non
        // riportarlo indietro sul messaggio.
        if (document.activeElement === activeAtJump) {
          element.focus({ preventScroll: true });
        }
      }, 400);
    }
    setActivePromptId(id);
    setHighlightedId(id);
    if (highlightTimerRef.current !== null) {
      window.clearTimeout(highlightTimerRef.current);
    }
    highlightTimerRef.current = window.setTimeout(
      () => setHighlightedId(null),
      1600,
    );
  }

  useEffect(
    () => () => {
      if (highlightTimerRef.current !== null) {
        window.clearTimeout(highlightTimerRef.current);
      }
      if (jumpFocusTimerRef.current !== null) {
        window.clearTimeout(jumpFocusTimerRef.current);
      }
      if (scrollFrameRef.current !== null) {
        window.cancelAnimationFrame(scrollFrameRef.current);
      }
    },
    [],
  );

  // Una conversazione si apre sull'ultimo messaggio, anche cambiando
  // thread: senza, il contenitore conserva lo scroll del thread precedente
  // o parte dai messaggi più vecchi.
  useLayoutEffect(() => {
    const scroller = threadScrollRef.current;
    if (scroller) scroller.scrollTop = scroller.scrollHeight;
    setHighlightedId(null);
    setShowScrollBottom(false);
    updateActivePrompt();
    // updateActivePrompt legge i marker correnti: va rieseguita a ogni
    // cambio thread, non a ogni render.
  }, [selectedId, exampleMode]);

  // Larghezza/altezza della vista cambiano la distanza dal fondo anche
  // senza scroll (resize finestra, anteprima aperta): ricalcola.
  useEffect(() => {
    function onResize() {
      updateScrollBottom();
      updateActivePrompt();
    }
    window.addEventListener("resize", onResize);
    const frame = window.requestAnimationFrame(() => {
      updateScrollBottom();
      updateActivePrompt();
    });
    // L'altezza del thread cambia anche senza scroll/resize: composer
    // che cresce (slash), barra Trova, sidebar compressa (wrapping),
    // azioni espanse. Osserva contenitore e contenuto.
    const scroller = threadScrollRef.current;
    const resizeObserver =
      scroller && "ResizeObserver" in window
        ? new ResizeObserver(() => {
            updateScrollBottom();
            updateActivePrompt();
          })
        : null;
    if (scroller && resizeObserver) resizeObserver.observe(scroller);
    const mutationObserver =
      scroller && "MutationObserver" in window
        ? new MutationObserver(() => {
            updateScrollBottom();
            updateActivePrompt();
          })
        : null;
    if (scroller && mutationObserver) {
      mutationObserver.observe(scroller, {
        attributes: true,
        attributeFilter: ["open"],
        childList: true,
        subtree: true,
      });
    }
    return () => {
      window.removeEventListener("resize", onResize);
      window.cancelAnimationFrame(frame);
      resizeObserver?.disconnect();
      mutationObserver?.disconnect();
    };
    // selectedId/markers.length: gli observer devono usare i marker
    // della conversazione corrente, non la closure della precedente
    // (il marker attivo spariva al cambio thread).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [previewCall, exampleMode, selectedId, markers.length]);

  // La selezione del thread segue l'hash (#/conversations/<id>): così sidebar,
  // link diretti e select restano coerenti.
  useEffect(() => {
    function handleHashChange() {
      const nextId = resolveConversationId(conversationIdFromHash());
      // Hashchange senza cambio thread (stesso id, evento stantio):
      // non toccare anteprima/ricerca aperte sul thread corrente.
      if (nextId === selectedIdRef.current) return;
      setSelectedId(nextId);
      setInput(capTextUnits(readSessionText(conversationDraftKey(nextId)), COMPOSER_MAX_LENGTH));
      setComposerNotice(null);
      closeFindForThreadChange();
      // L'anteprima appartiene al thread precedente: senza azzerarla
      // resta aperta con comando/output di un'altra conversazione e il
      // pulsante di ritorno non esiste più nel DOM.
      const focusInPreview =
        document.activeElement instanceof HTMLElement &&
        document.activeElement.closest(".chat-preview") !== null;
      // Indietro/Avanti tra thread: le azioni del messaggio focalizzato
      // si smontano e il focus cadrebbe su <body>. Qui il listener gira
      // prima di quello in App, l'elemento esiste ancora.
      const focusInThread =
        document.activeElement instanceof HTMLElement &&
        document.activeElement.closest(".chat-thread") !== null;
      setPreviewCall(null);
      setPreviewCopyFeedback(null);
      setCopyFeedback(null);
      setSpeechFeedback(null);
      setRatingFeedback(null);
      copyTokenRef.current += 1;
      if (focusInPreview) {
        window.requestAnimationFrame(() => findButtonRef.current?.focus());
      } else if (focusInThread) {
        window.requestAnimationFrame(() =>
          threadScrollRef.current?.focus({ preventScroll: true }),
        );
      }
      setExportFeedback(null);
    }
    window.addEventListener("hashchange", handleHashChange);
    return () => window.removeEventListener("hashchange", handleHashChange);
  }, []);

  // Attivare/spegnere gli esempi invalida l'avviso «Non inviato» precedente.
  // Spegnendoli, anteprima/Trova/lettura non devono restare attivi invisibili
  // né risorgere riaccendendo: si chiudono qui.
  useEffect(() => {
    setComposerNotice(null);
    setCopyFeedback(null);
    setSpeechFeedback(null);
    setRatingFeedback(null);
    copyTokenRef.current += 1;
    if (!exampleMode) {
      setPreviewCall(null);
      setPreviewCopyFeedback(null);
      setFindOpen(false);
      setFindQuery("");
      setActiveMatch(0);
      speechTokenRef.current += 1;
      if ("speechSynthesis" in window) window.speechSynthesis.cancel();
      setSpeakingId(null);
    }
  }, [exampleMode]);

  // Stampa: i blocchi azioni collassati si aprono solo per la stampa e
  // tornano com'erano dopo; a schermo niente cambia.
  useEffect(() => {
    let opened: HTMLDetailsElement[] = [];
    function beforePrint() {
      opened = [...document.querySelectorAll<HTMLDetailsElement>(".chat-thread details:not([open])")];
      for (const details of opened) details.open = true;
    }
    function afterPrint() {
      for (const details of opened) details.open = false;
      opened = [];
    }
    window.addEventListener("beforeprint", beforePrint);
    window.addEventListener("afterprint", afterPrint);
    return () => {
      window.removeEventListener("beforeprint", beforePrint);
      window.removeEventListener("afterprint", afterPrint);
    };
  }, []);

  // Il composer cresce con il testo fino a ~160px, poi scorre. L'altezza va
  // ricalcolata anche al resize: restringendo la finestra il testo va a capo
  // su più righe e senza ricalcolo resterebbe tagliato dentro la textarea.
  useLayoutEffect(() => {
    function fitComposer() {
      const textarea = textareaRef.current;
      if (!textarea) return;
      textarea.style.height = "auto";
      const nextHeight = Math.min(textarea.scrollHeight, COMPOSER_MAX_HEIGHT);
      textarea.style.height = nextHeight > 0 ? `${nextHeight}px` : "";
    }
    fitComposer();
    window.addEventListener("resize", fitComposer);
    // La larghezza cambia anche senza resize finestra (anteprima aperta,
    // sidebar compressa): osserva il campo e rimisura.
    const field = textareaRef.current?.parentElement;
    let lastWidth = field?.clientWidth ?? 0;
    const observer =
      field && "ResizeObserver" in window
        ? new ResizeObserver(() => {
            const width = field.clientWidth;
            if (width !== lastWidth) {
              lastWidth = width;
              fitComposer();
            }
          })
        : null;
    if (field && observer) observer.observe(field);
    return () => {
      window.removeEventListener("resize", fitComposer);
      observer?.disconnect();
    };
    // exampleMode: riaccendendo gli esempi la textarea rimonta con la bozza
    // già presente e va rimisurata anche se il testo non è cambiato.
  }, [input, exampleMode]);

  function selectConversation(id: string) {
    const nextId = resolveConversationId(id);
    setSelectedId(nextId);
    setInput(capTextUnits(readSessionText(conversationDraftKey(nextId)), COMPOSER_MAX_LENGTH));
    setComposerNotice(null);
    closeFindForThreadChange();
    setPreviewCall(null);
    setCopyFeedback(null);
    setSpeechFeedback(null);
    setRatingFeedback(null);
    copyTokenRef.current += 1;
    setExportFeedback(null);
    const nextHash = `#/conversations/${encodeURIComponent(nextId)}`;
    if (window.location.hash !== nextHash) {
      window.location.hash = nextHash;
    }
  }

  const slash = useSlashPalette(input, (command) => {
    setInput("");
    writeSessionText(conversationDraftKey(selectedId), "");
    setComposerNotice(null);
    // /conversazioni da un thread resta su questo thread, non salta al primo.
    const route =
      command.route === "#/conversations"
        ? `#/conversations/${encodeURIComponent(selectedId)}`
        : command.route;
    if (window.location.hash !== route) {
      window.location.hash = route;
    }
  });

  // Storico prompt: messaggi utente già nel thread, poi i prompt tentati in
  // questa sessione. Freccia su solo a composer vuoto (editing intatto).
  const historyEntries = [
    ...conversation.messages.filter((m) => m.role === "user").map((m) => m.text),
    ...promptHistory.filter(
      (entry) => !conversation.messages.some((m) => m.role === "user" && m.text === entry),
    ),
  ];
  const history = usePromptHistory(historyEntries, input, (value) => {
    // Un messaggio del thread può superare il limite composer: tronca
    // con avviso, come Riusa come bozza, mai in silenzio al ritorno.
    const truncated = value.length > COMPOSER_MAX_LENGTH;
    const capped = capTextUnits(value, COMPOSER_MAX_LENGTH);
    setInput(capped);
    writeSessionText(conversationDraftKey(selectedId), capped);
    announceComposerNotice(
      truncated
        ? "Messaggio più lungo di 4.000 caratteri: bozza troncata al limite."
        : null,
    );
  }, (text) => capTextUnits(text, COMPOSER_MAX_LENGTH));

  // Trova nella conversazione (pattern Hermes): ricerca locale nei
  // messaggi già caricati, Ctrl/Cmd+F o pulsante in intestazione.
  // Conteggi per messaggio una sola volta per render: gli offset sono
  // cumulativi, non ricontati per ogni messaggio (era quadratico).
  const findCounts = findOpen
    ? conversation.messages.map((message) =>
        countFindMatches(message.text, findQuery),
      )
    : [];
  const findOffsets: number[] = [];
  let findTotal = 0;
  for (const count of findCounts) {
    findOffsets.push(findTotal);
    findTotal += count;
  }

  function openFind() {
    setFindOpen(true);
    window.requestAnimationFrame(() => {
      findInputRef.current?.focus();
      findInputRef.current?.select();
    });
  }

  function closeFind() {
    // Focus restituito a Cerca solo se stava nella barra: Esc dal
    // composer o dal thread non deve rubare il cursore a chi scrive.
    const active = document.activeElement;
    const focusInFind =
      active instanceof HTMLElement && active.closest(".chat-find") !== null;
    setFindOpen(false);
    setFindQuery("");
    if (focusInFind) findButtonRef.current?.focus();
  }

  // Cambio thread con la ricerca aperta: la barra sparisce e senza
  // intervento il focus cadrebbe sul body. Lo si restituisce a Cerca
  // solo se stava dentro la barra (dal select resta sul select).
  function closeFindForThreadChange() {
    const active = document.activeElement;
    const focusInFind =
      active instanceof HTMLElement && active.closest(".chat-find") !== null;
    setFindOpen(false);
    setFindQuery("");
    if (focusInFind) {
      window.requestAnimationFrame(() => findButtonRef.current?.focus());
    }
  }

  function stepMatch(direction: 1 | -1) {
    if (findTotal === 0) return;
    setActiveMatch((current) => (current + direction + findTotal) % findTotal);
    // Anche con un solo risultato Successivo deve ri-portarlo in vista:
    // activeMatch non cambia, il nonce riesegue l'effetto di scroll.
    setFindScrollNonce((nonce) => nonce + 1);
  }

  useEffect(() => {
    if (!exampleMode) return;
    function onKeyDown(event: globalThis.KeyboardEvent) {
      // Con la palette aperta (shell inert) Ctrl+F non deve aprire la
      // barra Trova sotto l'overlay: si ritroverebbe aperta a sorpresa
      // alla chiusura della palette.
      if (
        event.target instanceof HTMLElement &&
        event.target.closest(".overlay--palette") !== null
      ) {
        return;
      }
      // Dietro l'anteprima modale Trova non si apre.
      if (previewCall && previewOverlay) return;
      if (
        (event.metaKey || event.ctrlKey) &&
        !event.shiftKey &&
        !event.altKey &&
        !event.isComposing &&
        event.key.toLowerCase() === "f"
      ) {
        event.preventDefault();
        openFind();
        return;
      }
      // Esc chiude Trova da ovunque nella vista (thread, sidebar), come
      // promesso nelle scorciatoie: ma non se un livello superiore
      // (palette: target nel suo overlay, sopra; anteprima aperta;
      // slash/barra/composer: hanno già preventDefault) l'ha consumato,
      // e mai durante la composizione IME.
      // Con l'anteprima rail non modale Esc chiude Trova, salvo quando
      // il focus è nel pannello: lì Esc chiude l'anteprima.
      const focusInPreview =
        event.target instanceof HTMLElement &&
        event.target.closest(".chat-preview") !== null;
      if (
        event.key === "Escape" &&
        findOpen &&
        !(previewCall && (previewOverlay || focusInPreview)) &&
        !event.isComposing &&
        !event.defaultPrevented
      ) {
        event.preventDefault();
        closeFind();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [exampleMode, previewCall, previewOverlay, findOpen]);

  // L'occorrenza attiva si porta in vista dentro il thread.
  useEffect(() => {
    if (!findOpen || findTotal === 0) return;
    threadScrollRef.current
      ?.querySelector(".chat-find-mark--active")
      ?.scrollIntoView({ block: "center" });
  }, [findOpen, findQuery, activeMatch, findTotal, findScrollNonce]);

  // Il feedback «Copiato.» è transitorio: sparisce da solo, non resta
  // appeso alla risposta per tutta la sessione.
  useEffect(() => {
    if (!copyFeedback) return;
    const timer = window.setTimeout(() => setCopyFeedback(null), 2500);
    return () => window.clearTimeout(timer);
  }, [copyFeedback]);

  // Il feedback di esportazione appartiene alla conversazione
  // esportata: cambiando thread non deve restare sull'intestazione
  // di un'altra conversazione.
  useEffect(() => {
    setExportFeedback(null);
    // Anche il modulo di rinomina appartiene al thread precedente.
    setRenameOpen(false);
    setRenameFeedback(null);
  }, [selectedId]);

  useEffect(() => {
    if (!exportFeedback) return;
    const timer = window.setTimeout(() => setExportFeedback(null), 4000);
    return () => window.clearTimeout(timer);
  }, [exportFeedback]);

  // Rinomina locale (pattern cronologia DeepSeek): il nuovo titolo vale
  // su questo dispositivo finché il backend non espone la modifica;
  // l'annuncio lo dichiara, niente salvataggio finto sul server.
  function announceRename(text: string) {
    setRenameFeedback((prev) => ({ text, nonce: (prev?.nonce ?? 0) + 1 }));
  }

  function openRename() {
    setRenameDraft(conversation.title);
    setRenameOpen(true);
    window.requestAnimationFrame(() => {
      renameInputRef.current?.focus();
      renameInputRef.current?.select();
    });
  }

  function closeRename() {
    setRenameOpen(false);
    window.requestAnimationFrame(() => renameButtonRef.current?.focus());
  }

  function applyRename(rawTitle: string) {
    const normalized = normalizeConversationTitle(rawTitle);
    if (!normalized) {
      announceRename("Il titolo non può essere vuoto.");
      renameInputRef.current?.focus();
      return;
    }
    const next = renameConversation(
      conversationTitles,
      conversation.id,
      normalized,
      originalConversation.title,
    );
    setConversationTitles(next);
    const persisted = saveConversationTitles(next);
    setRenameOpen(false);
    window.requestAnimationFrame(() => renameButtonRef.current?.focus());
    announceRename(
      (normalized === originalConversation.title
        ? "Titolo originale ripristinato."
        : `Titolo aggiornato: «${normalized}».`) +
        (persisted
          ? " Salvato su questo dispositivo."
          : " Salvato solo in questa sessione: lo storage non è scrivibile."),
    );
  }

  // Esportazione locale (pattern azioni DeepSeek / esporta Claw Code):
  // scarica un Markdown con i soli messaggi caricati; gli esempi restano
  // marcati come tali anche nel file.
  function exportConversation() {
    const markdown = conversationToMarkdown(conversation, {
      example: exampleMode,
    });
    const url = URL.createObjectURL(
      new Blob([markdown], { type: "text/markdown;charset=utf-8" }),
    );
    const link = document.createElement("a");
    link.href = url;
    link.download = exportFileName(conversation.title);
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    setExportFeedback((prev) => ({
      text: "File Markdown scaricato.",
      nonce: (prev?.nonce ?? 0) + 1,
    }));
  }

  // Lettura ad alta voce (pattern azioni DeepSeek): sintesi vocale del
  // sistema, locale e senza rete. Un secondo clic ferma; cambiare
  // conversazione o vista ferma la lettura (effetto sotto).
  function stopSpeaking() {
    speechTokenRef.current += 1;
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    setSpeakingId(null);
  }

  function toggleSpeaking(id: string, text: string) {
    if (speakingId === id) {
      stopSpeaking();
      return;
    }
    const chunks = speechChunks(text);
    if (!("speechSynthesis" in window) || chunks.length === 0) {
      announceSpeechFeedback(
        id,
        chunks.length === 0
          ? "Niente da leggere in questa risposta."
          : "Lettura non disponibile su questo dispositivo.",
      );
      return;
    }
    setSpeechFeedback(null);
    const token = speechTokenRef.current + 1;
    speechTokenRef.current = token;
    const synth = window.speechSynthesis;
    synth.cancel();
    const italianVoice = synth
      .getVoices()
      .find((voice) => voice.lang.toLowerCase().startsWith("it"));
    setSpeakingId(id);
    let index = 0;
    const speakNext = () => {
      if (speechTokenRef.current !== token) return;
      if (index >= chunks.length) {
        setSpeakingId(null);
        return;
      }
      const utterance = new SpeechSynthesisUtterance(chunks[index]);
      index += 1;
      utterance.lang = "it-IT";
      if (italianVoice) utterance.voice = italianVoice;
      utterance.onend = speakNext;
      utterance.onerror = (event) => {
        if (speechTokenRef.current !== token) return;
        // Interruzione dal sistema con gettone ancora corrente: la
        // catena è morta, lo stato «Ferma» non deve restare appeso.
        // (Ferma e nuova lettura incrementano il gettone prima.)
        if (event.error === "interrupted" || event.error === "canceled") {
          setSpeakingId(null);
          return;
        }
        setSpeakingId(null);
        announceSpeechFeedback(id, "Lettura interrotta.");
      };
      synth.speak(utterance);
    };
    speakNext();
  }

  // La lettura non sopravvive a cambio conversazione o smontaggio.
  useEffect(() => {
    setSpeakingId(null);
    return () => {
      speechTokenRef.current += 1;
      if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    };
  }, [selectedId]);

  useEffect(() => {
    if (!speechFeedback) return;
    const timer = window.setTimeout(() => setSpeechFeedback(null), 4000);
    return () => window.clearTimeout(timer);
  }, [speechFeedback]);

  async function copyMessage(id: string, text: string) {
    const token = ++copyTokenRef.current;
    try {
      await navigator.clipboard.writeText(text);
      if (copyTokenRef.current === token)
        setCopyFeedback((prev) => ({ id, ok: true, nonce: (prev?.nonce ?? 0) + 1 }));
    } catch {
      if (copyTokenRef.current === token)
        setCopyFeedback((prev) => ({ id, ok: false, nonce: (prev?.nonce ?? 0) + 1 }));
    }
  }

  // Scaricamento locale del blocco di codice (pattern azioni
  // Hermes/DeepSeek): file dal solo testo mostrato, estensione dal
  // linguaggio noto o .txt; nessun invio al server.
  function downloadCode(key: string, language: string | null, code: string) {
    try {
      const url = URL.createObjectURL(
        new Blob([codeFileContent(code)], {
          type: "text/plain;charset=utf-8",
        }),
      );
      const link = document.createElement("a");
      link.href = url;
      link.download = codeFileName(language);
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      setCopyFeedback((prev) => ({
        id: key,
        ok: true,
        text: "File scaricato.",
        nonce: (prev?.nonce ?? 0) + 1,
      }));
    } catch {
      setCopyFeedback((prev) => ({
        id: key,
        ok: false,
        text: "Scaricamento non riuscito.",
        nonce: (prev?.nonce ?? 0) + 1,
      }));
    }
  }

  // Riusa un proprio messaggio come bozza locale (pattern azioni
  // DeepSeek/Hermes): riempie il composer senza inviare e senza
  // modificare il messaggio originale. Una bozza già scritta non viene
  // mai sovrascritta in silenzio.
  function reuseAsDraft(text: string) {
    const truncated = text.length > COMPOSER_MAX_LENGTH;
    const value = capTextUnits(text, COMPOSER_MAX_LENGTH);
    if (input.trim() && input !== text && input !== value) {
      announceComposerNotice(
        "Bozza attuale conservata: svuotala prima di riusare un messaggio.",
      );
      textareaRef.current?.focus();
      return;
    }
    setInput(value);
    writeSessionText(conversationDraftKey(selectedId), value);
    announceComposerNotice(
      truncated
        ? "Messaggio più lungo di 4.000 caratteri: bozza troncata al limite."
        : null,
    );
    history.reset();
    window.requestAnimationFrame(() => {
      const textarea = textareaRef.current;
      if (!textarea) return;
      textarea.focus();
      textarea.setSelectionRange(value.length, value.length);
    });
  }

  const attachOriginId = selectedId;
  const attachHandlers = {
    getCurrent: () =>
      selectedIdRef.current === attachOriginId ? inputValueRef.current : null,
    getStaleBase: () =>
      capTextUnits(
        readSessionText(conversationDraftKey(attachOriginId)),
        COMPOSER_MAX_LENGTH,
      ),
    maxLength: COMPOSER_MAX_LENGTH,
    onInsert: (value: string, message: string) => {
      history.reset();
      // Ref subito aggiornato: il file successivo della sequenza deve
      // accodarsi a questo anche prima del nuovo render.
      inputValueRef.current = value;
      setInput(value);
      writeSessionText(conversationDraftKey(attachOriginId), value);
      // Se la vista è rimontata durante la lettura, questa istanza è
      // smontata: l'evento avvisa quella corrente (guardia sul valore
      // per non riannunciare a noi stessi).
      window.dispatchEvent(
        new StorageEvent("storage", {
          key: conversationDraftKey(attachOriginId),
          newValue: value,
        }),
      );
      announceComposerNotice(message);
      // Niente furto di focus: se nel frattempo l'utente è andato
      // altrove (es. campo Trova), i caratteri non devono finire
      // nella bozza. Solo da body o dentro il composer.
      window.requestAnimationFrame(() => {
        const active = document.activeElement;
        if (
          active === document.body ||
          active?.closest(".chat-composer")
        ) {
          textareaRef.current?.focus();
        }
      });
    },
    onStaleInsert: (value: string, message: string) => {
      // Conversazione cambiata durante la lettura: il file va nella
      // bozza d'origine, la vista corrente non viene toccata.
      writeSessionText(conversationDraftKey(attachOriginId), value);
      window.dispatchEvent(
        new StorageEvent("storage", {
          key: conversationDraftKey(attachOriginId),
          newValue: value,
        }),
      );
      announceComposerNotice(message);
    },
    onMessage: (message: string) => announceComposerNotice(message),
  };

  function openPreview(call: ToolCallPreview, trigger: HTMLButtonElement) {
    previewTriggerRef.current = trigger;
    setPreviewCopyFeedback(null);
    setPreviewCall(call);
  }

  function closePreview() {
    setPreviewCall(null);
    setPreviewCopyFeedback(null);
    // In modalità overlay lo sfondo è inert: il focus va restituito
    // dopo che React ha rimosso l'attributo. Se nel frattempo il
    // pulsante Anteprima è stato nascosto (gruppo azioni richiuso),
    // il focus cadrebbe su <body>: ripiego su Cerca.
    window.requestAnimationFrame(() => {
      const trigger = previewTriggerRef.current;
      const triggerHidden =
        !trigger ||
        !trigger.isConnected ||
        trigger.closest("details:not([open])") !== null;
      if (!triggerHidden) trigger.focus();
      else findButtonRef.current?.focus();
    });
  }

  async function copyPreview(text: string, label: string) {
    const token = ++copyTokenRef.current;
    try {
      await navigator.clipboard.writeText(text);
      if (copyTokenRef.current === token)
        setPreviewCopyFeedback((current) => ({
          text: `${label} copiato.`,
          nonce: (current?.nonce ?? 0) + 1,
        }));
    } catch {
      if (copyTokenRef.current === token)
        setPreviewCopyFeedback((current) => ({
          text: "Copia non riuscita.",
          nonce: (current?.nonce ?? 0) + 1,
        }));
    }
  }

  // Focus sul pulsante Chiudi all'apertura; Esc chiude da ovunque nel
  // pannello e restituisce il focus al pulsante Anteprima.
  const previewFocusedForRef = useRef<ToolCallPreview | null>(null);
  useEffect(() => {
    if (!previewCall) {
      previewFocusedForRef.current = null;
      return;
    }
    // All'apertura il focus va su Chiudi. Un resize che attraversa la
    // soglia overlay non lo ruba a chi legge il pannello, ma se il
    // focus era nella chat (ora inerte) o su body va recuperato.
    if (previewFocusedForRef.current !== previewCall) {
      previewFocusedForRef.current = previewCall;
      previewCloseRef.current?.focus();
    } else if (previewOverlay) {
      const active = document.activeElement;
      const panel = previewPanelRef.current;
      if (
        !(active instanceof HTMLElement) ||
        active === document.body ||
        (panel && !panel.contains(active))
      ) {
        previewCloseRef.current?.focus();
      }
    }
    function onKeyDown(event: globalThis.KeyboardEvent) {
      // Esc a livelli: se un livello superiore (palette, Trova, slash)
      // l'ha già consumato, l'anteprima resta aperta.
      if (event.key === "Escape" && !event.defaultPrevented && !event.isComposing) {
        // Rail non modale (>=1100px): Esc chiude solo dal pannello, non
        // ruba il focus a chi scrive nel composer o è in sidebar.
        const panel = previewPanelRef.current;
        const active = document.activeElement;
        if (!previewOverlay && !(panel && active && panel.contains(active))) {
          return;
        }
        event.preventDefault();
        closePreview();
        return;
      }
      // Quando il pannello copre la chat (<1100px) è modale: Tab resta
      // dentro. Da 1100px è una rail affiancata, Tab esce liberamente.
      if (event.key === "Tab" && previewOverlay) {
        const panel = previewPanelRef.current;
        if (!panel) return;
        const focusables = panel.querySelectorAll<HTMLElement>(
          "button, [tabIndex='0']",
        );
        if (focusables.length === 0) return;
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        const active = document.activeElement;
        if (event.shiftKey && (active === first || !panel.contains(active))) {
          event.preventDefault();
          last?.focus();
        } else if (!event.shiftKey && (active === last || !panel.contains(active))) {
          event.preventDefault();
          first?.focus();
        }
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [previewCall, previewOverlay]);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!input.trim()) return;
    setPromptHistory(recordPrompt(input));
    history.reset();
    announceComposerNotice("Non inviato: l'invio non è ancora collegato.");
  }

  function handleComposerKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (slash.handleKeyDown(event)) return;
    if (history.handleKeyDown(event)) return;
    if (event.nativeEvent.isComposing) return;
    // Esc dal composer chiude la barra Trova, come promesso nelle
    // scorciatoie (dopo la slash, che ha la precedenza sul suo livello).
    if (event.key === "Escape" && findOpen) {
      event.preventDefault();
      closeFind();
      return;
    }
    if (event.key === "Enter" && !event.shiftKey && !event.ctrlKey && !event.metaKey && !event.altKey) {
      event.preventDefault();
      event.currentTarget.form?.requestSubmit();
    }
  }

  if (status !== "ready") {
    return (
      <div className="chat-view">
        <header className="chat-head">
          <div className="chat-head__copy">
            <h1 className="chat-head__title">Conversazioni</h1>
          </div>
        </header>
        <PreparedViewState status={status} onRetry={onRetry} />
      </div>
    );
  }

  if (!exampleMode) {
    return (
      <div className="chat-view">
        <header className="chat-head">
          <div className="chat-head__copy">
            <h1 className="chat-head__title">Conversazioni</h1>
          </div>
        </header>
        <ViewState
          kind="empty"
          title="Nessuna conversazione ancora"
          cause={
            source === "live"
              ? "Il server è collegato, ma questa schermata non legge ancora le conversazioni dal server."
              : "mYagent non è ancora collegato a un server e non ci sono conversazioni salvate in locale."
          }
          action={
            <button
              type="button"
              className="button button--ghost"
              onClick={() => openExamples()}
            >
              Apri gli esempi
            </button>
          }
        />
      </div>
    );
  }

  return (
    <div className={`chat-view${previewCall ? " chat-view--preview" : ""}`}>
      <header className="chat-head" inert={Boolean(previewCall && previewOverlay)}>
        <div className="chat-head__copy">
          <h1 className="chat-head__title">{conversation.title}</h1>
          <p className="chat-head__meta">{summaryLabel}</p>
          {/* Solo in stampa: data reale e marcatore esempio, che a schermo
              stanno in sidebar/barra di stato (nascoste sul foglio). */}
          <p className="chat-print-meta">
            {exampleMode ? "Conversazione di esempio: dati inventati. " : ""}
            Stampata il{" "}
            {new Intl.DateTimeFormat("it-IT", { dateStyle: "long" }).format(new Date())}.
          </p>
        </div>
        <div className="chat-head__controls">
          <button
            type="button"
            ref={findButtonRef}
            className="chat-find-button"
            aria-label="Cerca nella conversazione"
            aria-expanded={findOpen}
            onClick={() => (findOpen ? closeFind() : openFind())}
          >
            <Search size={15} strokeWidth={1.75} aria-hidden="true" />
            <span className="chat-find-button__label">Cerca</span>
          </button>
          <button
            type="button"
            className="chat-find-button"
            aria-label="Esporta conversazione in Markdown"
            onClick={exportConversation}
          >
            <Download size={15} strokeWidth={1.75} aria-hidden="true" />
            <span className="chat-find-button__label">Esporta</span>
          </button>
          <button
            type="button"
            className="chat-find-button"
            aria-label="Stampa conversazione"
            onClick={() => window.print()}
          >
            <Printer size={15} strokeWidth={1.75} aria-hidden="true" />
            <span className="chat-find-button__label">Stampa</span>
          </button>
          <button
            type="button"
            ref={renameButtonRef}
            className="chat-find-button"
            aria-label="Rinomina conversazione"
            aria-expanded={renameOpen}
            onClick={() => (renameOpen ? closeRename() : openRename())}
          >
            <Pencil size={15} strokeWidth={1.75} aria-hidden="true" />
            <span className="chat-find-button__label">Rinomina</span>
          </button>
          {/* Live region sempre presente: montarla già piena rende
              l'annuncio inaffidabile. */}
          <span
            className={`chat-export-feedback${exportFeedback ? " chat-export-feedback--visible" : ""}`}
            role="status"
          >
            <span key={exportFeedback?.nonce ?? 0}>{exportFeedback?.text ?? ""}</span>
          </span>
          <span
            className={`chat-rename-feedback${renameFeedback ? " chat-rename-feedback--visible" : ""}`}
            role="status"
          >
            <span key={renameFeedback?.nonce ?? 0}>{renameFeedback?.text ?? ""}</span>
          </span>
          <label className="chat-select">
            <span className="chat-visually-hidden">Conversazione</span>
            <select
              value={selectedId}
              title={conversation.title}
              onChange={(event) => selectConversation(event.target.value)}
            >
              {titledConversations.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.title}
                </option>
              ))}
            </select>
            <ChevronDown size={14} strokeWidth={1.8} aria-hidden="true" />
          </label>
        </div>
      </header>

      {renameOpen ? (
        <form
          className="chat-rename"
          inert={Boolean(previewCall && previewOverlay)}
          onSubmit={(event) => {
            event.preventDefault();
            applyRename(renameDraft);
          }}
          onKeyDown={(event) => {
            if (event.key === "Escape" && !event.nativeEvent.isComposing) {
              event.preventDefault();
              closeRename();
            }
          }}
        >
          <label className="chat-rename__label" htmlFor="chat-rename-input">
            Titolo conversazione
          </label>
          <input
            id="chat-rename-input"
            ref={renameInputRef}
            className="chat-rename__input"
            type="text"
            value={renameDraft}
            maxLength={CONVERSATION_TITLE_MAX_LENGTH}
            autoComplete="off"
            aria-describedby="chat-rename-hint"
            onChange={(event) => setRenameDraft(event.target.value)}
          />
          <span className="chat-rename__hint" id="chat-rename-hint">
            Salvato solo su questo dispositivo.
          </span>
          <div className="chat-rename__actions">
            {conversation.title !== originalConversation.title ? (
              <button
                type="button"
                className="chat-find-button"
                onClick={() => applyRename(originalConversation.title)}
              >
                Ripristina titolo originale
              </button>
            ) : null}
            <button
              type="button"
              className="chat-find-button"
              onClick={closeRename}
            >
              Annulla
            </button>
            <button
              type="submit"
              className="button button--primary chat-rename__save"
            >
              Salva titolo
            </button>
          </div>
        </form>
      ) : null}

      {findOpen ? (
        <div
          className="chat-find"
          role="search"
          inert={Boolean(previewCall && previewOverlay)}
          onKeyDown={(event) => {
            // Esc chiude da qualunque controllo della barra, non solo
            // dal campo (come promesso nell'elenco scorciatoie).
            if (event.key === "Escape" && !event.nativeEvent.isComposing) {
              event.preventDefault();
              closeFind();
            }
          }}
        >
          <input
            ref={findInputRef}
            type="search"
            value={findQuery}
            onChange={(event) => {
              setFindQuery(event.target.value);
              setActiveMatch(0);
            }}
            onKeyDown={(event) => {
              if (
                event.key === "Enter" &&
                !event.nativeEvent.isComposing &&
                !event.ctrlKey &&
                !event.metaKey &&
                !event.altKey
              ) {
                event.preventDefault();
                stepMatch(event.shiftKey ? -1 : 1);
              } else if (event.key === "Escape" && !event.nativeEvent.isComposing) {
                event.preventDefault();
                closeFind();
              }
            }}
            placeholder="Cerca nei messaggi (azioni escluse)…"
            aria-label="Cerca nei messaggi della conversazione, azioni escluse"
          />
          <span className="chat-find__count" role="status">
            {findQuery.trim()
              ? findTotal === 0
                ? "Nessun risultato"
                : `${activeMatch + 1} di ${findTotal}`
              : ""}
          </span>
          <button
            type="button"
            className="chat-find__step"
            aria-label="Risultato precedente"
            disabled={findTotal === 0}
            onClick={() => stepMatch(-1)}
          >
            <ChevronUp size={16} strokeWidth={1.75} aria-hidden="true" />
          </button>
          <button
            type="button"
            className="chat-find__step"
            aria-label="Risultato successivo"
            disabled={findTotal === 0}
            onClick={() => stepMatch(1)}
          >
            <ChevronDown size={16} strokeWidth={1.75} aria-hidden="true" />
          </button>
          <button
            type="button"
            className="chat-find__step"
            aria-label="Chiudi ricerca"
            onClick={closeFind}
          >
            <X size={16} strokeWidth={1.75} aria-hidden="true" />
          </button>
        </div>
      ) : null}

      <section
        className={`chat-thread${showTimeline ? " chat-thread--with-rail" : ""}`}
        aria-label={`Conversazione: ${conversation.title}`}
        inert={Boolean(previewCall && previewOverlay)}
      >
        {showTimeline ? (
          <nav className="chat-prompt-rail" aria-label="Prompt nella conversazione">
            <ol className="chat-prompt-rail__list">
              {markers.map((marker) => (
                <li key={marker.id}>
                  <button
                    type="button"
                    className={`chat-prompt-rail__marker${
                      activePromptId === marker.id
                        ? " chat-prompt-rail__marker--active"
                        : ""
                    }`}
                    aria-label={`Vai al prompt ${marker.index} di ${markers.length}: ${marker.preview}`}
                    aria-current={activePromptId === marker.id ? "true" : undefined}
                    title={marker.preview}
                    onClick={() => jumpToPrompt(marker.id)}
                  >
                    <span className="chat-prompt-rail__tick" aria-hidden="true" />
                  </button>
                </li>
              ))}
            </ol>
          </nav>
        ) : null}
        <div
          className="chat-thread__scroll"
          ref={threadScrollRef}
          tabIndex={threadScrollable ? 0 : -1}
          role="region"
          aria-label={`Messaggi: ${conversation.title}`}
          onScroll={handleThreadScroll}
        >
          {conversation.messages.map((message, messageIndex) => {
            // Anteprima come si legge a schermo: niente Markdown
            // grezzo (asterischi, URL) nei nomi accessibili.
            const firstLine = visibleMessageText(
              parseMessageBlocks(message.text),
            )
              .split("\n")
              .map((line) => line.trim())
              .find((line) => line.length > 0);
            const parts = firstLine ? graphemes(firstLine) : [];
            const preview =
              parts.length > 40
                ? `${parts.slice(0, 40).join("")}…`
                : firstLine;
            const messageLabel = preview
              ? ` ${messageIndex + 1}: «${preview}»`
              : ` ${messageIndex + 1}`;
            const matchOffset = findOffsets[messageIndex] ?? 0;
            return (
            <article
              className={`chat-msg chat-msg--${message.role}${
                highlightedId === message.id ? " chat-msg--highlighted" : ""
              }`}
              key={message.id}
              ref={(element) => {
                if (element) messageRefs.current.set(message.id, element);
                else messageRefs.current.delete(message.id);
              }}
              tabIndex={message.role === "user" ? -1 : undefined}
            >
              <header className="chat-msg__byline">
                <span className="chat-msg__author">
                  {message.role === "user" ? "Tu" : "mYagent"}
                </span>
              </header>
              <MessageBody
                text={message.text}
                messageId={message.id}
                contextLabel={messageLabel}
                findQuery={findOpen && findQuery.trim() ? findQuery : null}
                matchOffset={matchOffset}
                activeMatch={activeMatch}
                copyFeedback={copyFeedback}
                onCopyCode={(key, code) => void copyMessage(key, code)}
                onDownloadCode={downloadCode}
              />
              {message.role === "user" ? (
                <div className="chat-msg__actions">
                  <button
                    type="button"
                    className="chat-msg__copy"
                    aria-label={`Copia messaggio${messageLabel}`}
                    onClick={() => void copyMessage(message.id, message.text)}
                  >
                    Copia
                  </button>
                  <button
                    type="button"
                    className="chat-msg__copy"
                    aria-label={`Riusa come bozza il messaggio${messageLabel}`}
                    onClick={() => reuseAsDraft(message.text)}
                  >
                    Riusa come bozza
                  </button>
                  <span className="chat-msg__copy-feedback" role="status">
                    <span key={copyFeedback?.nonce ?? 0}>
                    {copyFeedback?.id === message.id
                      ? copyFeedback.ok
                        ? "Copiato."
                        : "Copia non riuscita."
                      : ""}
                    </span>
                  </span>
                </div>
              ) : null}
              {message.role === "assistant" ? (
                <div className="chat-msg__actions">
                  <button
                    type="button"
                    className="chat-msg__copy"
                    aria-label={`Copia risposta${messageLabel}`}
                    onClick={() => void copyMessage(message.id, message.text)}
                  >
                    Copia
                  </button>
                  <button
                    type="button"
                    className="chat-msg__copy"
                    aria-pressed={speakingId === message.id}
                    aria-label={
                      speakingId === message.id
                        ? `Ferma lettura della risposta${messageLabel}`
                        : `Leggi risposta${messageLabel}`
                    }
                    onClick={() => toggleSpeaking(message.id, message.text)}
                  >
                    {speakingId === message.id ? "Ferma" : "Leggi"}
                  </button>
                  <button
                    type="button"
                    className="chat-msg__copy"
                    aria-pressed={responseFeedback[message.id] === "utile"}
                    aria-label={`Segna come utile la risposta${messageLabel}`}
                    onClick={() => rateResponse(message.id, "utile")}
                  >
                    Utile
                  </button>
                  <button
                    type="button"
                    className="chat-msg__copy"
                    aria-pressed={responseFeedback[message.id] === "non-utile"}
                    aria-label={`Segna come non utile la risposta${messageLabel}`}
                    onClick={() => rateResponse(message.id, "non-utile")}
                  >
                    Non utile
                  </button>
                  {/* Live region separate per tipo: con una sola, il voto
                      dato durante la lettura vocale scadeva senza mai
                      essere annunciato (priorità alla lettura). */}
                  <span className="chat-msg__copy-feedback" role="status">
                    <span key={copyFeedback?.nonce ?? 0}>
                      {copyFeedback?.id === message.id
                        ? copyFeedback.ok
                          ? "Copiato."
                          : "Copia non riuscita."
                        : ""}
                    </span>
                  </span>
                  <span className="chat-msg__copy-feedback" role="status">
                    <span key={speechFeedback?.nonce ?? 0}>
                      {speakingId === message.id
                        ? "Lettura in corso."
                        : speechFeedback?.id === message.id
                          ? speechFeedback.text
                          : ""}
                    </span>
                  </span>
                  <span className="chat-msg__copy-feedback" role="status">
                    <span key={ratingFeedback?.nonce ?? 0}>
                      {ratingFeedback?.id === message.id
                        ? ratingFeedback.text
                        : ""}
                    </span>
                  </span>
                </div>
              ) : null}
              {message.toolCalls?.length ? (
                <div className="chat-msg__tools">
                  <ToolTimeline calls={message.toolCalls} onPreview={openPreview} />
                </div>
              ) : null}
            </article>
            );
          })}
        </div>
        {showScrollBottom ? (
          <button
            type="button"
            ref={scrollBottomButtonRef}
            className="chat-scroll-bottom"
            aria-label="Torna all'ultimo messaggio"
            onClick={scrollToBottom}
          >
            <ChevronDown size={15} strokeWidth={1.75} aria-hidden="true" />
            Ultimo messaggio
          </button>
        ) : null}
      </section>

      <form
        className={`chat-composer${dropping ? " is-dropping" : ""}`}
        onSubmit={handleSubmit}
        inert={Boolean(previewCall && previewOverlay)}
        onDragOver={(event) => {
          if (event.dataTransfer.types.includes("Files")) {
            event.preventDefault();
            setDropping(true);
          }
        }}
        onDragLeave={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget as Node)) {
            setDropping(false);
          }
        }}
        onDrop={(event) => {
          // Solo i file si intercettano: il testo trascinato nel
          // composer deve inserirsi con il comportamento nativo.
          if (!event.dataTransfer.types.includes("Files")) return;
          event.preventDefault();
          setDropping(false);
          const files = Array.from(event.dataTransfer.files ?? []);
          if (files.length > 0) void attachTextFiles(files, attachHandlers);
        }}
      >
        <SlashCommandList palette={slash} />
        <div className="chat-composer__field">
          <textarea
            ref={textareaRef}
            value={input}
            onChange={(event) => {
              history.reset();
              const value = event.target.value;
              setInput(value);
              writeSessionText(conversationDraftKey(selectedId), value);
              setComposerNotice(null);
            }}
            onKeyDown={handleComposerKeyDown}
            onFocus={slash.onFocus}
            onBlur={slash.onBlur}
            rows={1}
            maxLength={COMPOSER_MAX_LENGTH}
            placeholder="Scrivi un messaggio…"
            aria-label="Scrivi un messaggio"
            aria-describedby="conv-composer-notice conv-composer-hint"
            role="combobox"
            aria-multiline="true"
            aria-expanded={slash.expanded}
            aria-controls={slash.expanded ? slash.listId : undefined}
            aria-activedescendant={slash.activeDescendant}
            aria-autocomplete="list"
          />
          <span id="conv-composer-hint" className="chat-visually-hidden">
            Invio per inviare (invio non ancora collegato: il testo resta in bozza), Maiusc+Invio per andare a capo. Digita / per i
            comandi rapidi. Freccia su a campo vuoto richiama i prompt
            precedenti. Puoi anche allegare o trascinare un file di testo: viene inserito nella bozza.
          </span>
        </div>
        <div className="chat-composer__actions">
          <TextAttachButton {...attachHandlers} />
          <button
            type="submit"
            className="button button--primary"
            disabled={!input.trim()}
            aria-describedby={!input.trim() ? "conv-send-hint" : undefined}
          >
            Invia
          </button>
          {!input.trim() ? (
            <span id="conv-send-hint" className="chat-visually-hidden">
              Scrivi prima un messaggio
            </span>
          ) : null}
        </div>
        {/* Come in Home: l'avviso preventivo è visibile prima di scrivere,
            non solo dopo aver premuto Invia. */}
        <p className="chat-composer__notice" id="conv-composer-notice">
          {/* Live region solo sull'avviso transitorio: la nota statica
              che ritorna mentre si scrive non va ri-annunciata. */}
          <span role="status">
            <span key={composerNoticeNonce}>{composerNotice ?? ""}</span>
          </span>
          {composerNotice ? null : "L'invio non è ancora collegato."}
          <span className="sr-only" role="status">
            {input.length >= COMPOSER_MAX_LENGTH
              ? "Limite di 4.000 caratteri raggiunto."
              : ""}
          </span>
          {input.length >= COMPOSER_MAX_LENGTH - 400 ? (
            // Nella riga avviso, non accanto a Invia: comparendo non
            // restringe il campo mentre si scrive. Solo visivo: con
            // role="status" verrebbe annunciato a ogni tasto.
            <span className="chat-composer__count" aria-hidden="true">
              {`${formatGrouped(input.length)} / ${formatGrouped(COMPOSER_MAX_LENGTH)} caratteri`}
            </span>
          ) : null}
        </p>
      </form>

      {previewCall ? (
        <aside
          ref={previewPanelRef}
          className="chat-preview"
          role={previewOverlay ? "dialog" : undefined}
          aria-modal={previewOverlay ? true : undefined}
          aria-label={`Anteprima: ${previewCall.title}`}
        >
          <header className="chat-preview__head">
            <div className="chat-preview__copy">
              <h2 className="chat-preview__title">{previewCall.title}</h2>
              <p className="chat-preview__meta">
                <span
                  className={`chat-tool__status chat-tool__status--${previewCall.status}`}
                >
                  {toolStatusLabels[previewCall.status]}
                </span>
                {exampleMode ? <span>Contenuto di esempio</span> : null}
              </p>
            </div>
            <button
              type="button"
              ref={previewCloseRef}
              className="chat-preview__close"
              aria-label="Chiudi anteprima"
              onClick={closePreview}
            >
              <X size={16} strokeWidth={1.75} aria-hidden="true" />
            </button>
          </header>
          <div
            className="chat-preview__body"
            ref={previewBodyRef}
            tabIndex={previewBodyScrollable ? 0 : -1}
            role="region"
            aria-label="Contenuto anteprima"
          >
            {previewCall.command ? (
              <section className="chat-preview__section">
                <div className="chat-preview__section-head">
                  <h3>Comando</h3>
                  <button
                    type="button"
                    className="chat-preview__copy-button"
                    onClick={() => void copyPreview(previewCall.command ?? "", "Comando")}
                  >
                    Copia comando
                  </button>
                </div>
                <code className="chat-preview__code">{previewCall.command}</code>
              </section>
            ) : null}
            {previewCall.output ? (
              <section className="chat-preview__section">
                <div className="chat-preview__section-head">
                  <h3>Output</h3>
                  <button
                    type="button"
                    className="chat-preview__copy-button"
                    onClick={() => void copyPreview(previewCall.output ?? "", "Output")}
                  >
                    Copia output
                  </button>
                </div>
                <pre className="chat-preview__code">{previewCall.output}</pre>
              </section>
            ) : null}
            <span className="chat-preview__feedback" role="status">
              <span key={previewCopyFeedback?.nonce ?? 0}>
                {previewCopyFeedback?.text ?? ""}
              </span>
            </span>
          </div>
        </aside>
      ) : null}
    </div>
  );
}
