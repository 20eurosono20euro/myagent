/**
 * Client API desktop mYagent (B1): contratto OpenAPI generato + trasporto,
 * auth/pairing/step-up in memoria e stato di connessione reale.
 *
 * Token policy (ADR-0022 §4): access/refresh vivono solo in memoria; nessun
 * localStorage/sessionStorage/file/log. Persistenza keyring e refresh
 * all'avvio sono rimandati a C4.
 */
export * from "./problem";
export * from "./client";
export * from "./auth";
export * from "./connection";
export * from "./stack";
export type { components, operations, paths } from "./schema";
