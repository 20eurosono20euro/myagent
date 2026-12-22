/**
 * Layer live del desktop (B2): sessione, stream SSE, API conversazione e
 * provider React. Vedi `src/live/README.md` per il contratto di iniezione.
 */
export * from "./session";
export * from "./LiveProvider";
export * from "./sse";
export * from "./conversations";
export { LiveConversation, type LiveConversationProps } from "./LiveConversation";
