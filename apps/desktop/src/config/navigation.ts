import type { LucideIcon } from "lucide-react";
import { KeyRound, MessagesSquare, Plus, Settings2 } from "lucide-react";

export type ViewId = "home" | "conversations" | "providers" | "settings";

export interface NavItem {
  id: Exclude<ViewId, "home" | "conversations">;
  label: string;
  icon: LucideIcon;
}

/**
 * Rotte reali dell'anteprima. Le voci pianificate non stanno in navigazione
 * finché non esistono: niente vicoli ciechi.
 */
export const routes = {
  home: "#/",
  conversations: "#/conversations/usage-client",
  conversation: (id: string) => `#/conversations/${encodeURIComponent(id)}`,
  providers: "#/providers",
  settings: "#/settings/usage",
} as const;

/** Voci secondarie della sidebar: solo schermate esistenti. */
export const secondaryNavItems: NavItem[] = [
  { id: "providers", label: "Provider e chiavi", icon: KeyRound },
  { id: "settings", label: "Impostazioni", icon: Settings2 },
];

export interface CommandItem {
  id: string;
  label: string;
  hint: string;
  icon: LucideIcon;
}

/** Comandi della palette (Ctrl K): le stesse destinazioni della navigazione. */
export const paletteCommands: CommandItem[] = [
  { id: "new-conversation", label: "Nuova conversazione", hint: "Apri", icon: Plus },
  { id: "conversations", label: "Conversazioni", hint: "Apri", icon: MessagesSquare },
  { id: "providers", label: "Provider e chiavi", hint: "Apri", icon: KeyRound },
  { id: "settings", label: "Impostazioni", hint: "Apri", icon: Settings2 },
];

export function routeForCommand(id: string): string {
  switch (id) {
    case "conversations":
      return routes.conversations;
    case "providers":
      return routes.providers;
    case "settings":
      return routes.settings;
    default:
      return routes.home;
  }
}
