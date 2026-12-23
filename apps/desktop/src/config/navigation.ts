import type { LucideIcon } from "lucide-react";
import {
  KeyRound,
  MessagesSquare,
  Plus,
  Settings2,
  Stethoscope,
} from "lucide-react";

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
  conversations: "#/conversations",
  conversation: (id: string) => `#/conversations/${encodeURIComponent(id)}`,
  providers: "#/providers",
  settings: "#/settings/usage",
  settingsStatus: "#/settings/stato",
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
  { id: "new-conversation", label: "Nuova conversazione", hint: "Inizia da zero", icon: Plus },
  { id: "conversations", label: "Conversazioni", hint: "Riprendi una conversazione", icon: MessagesSquare },
  { id: "providers", label: "Provider e chiavi", hint: "Chiavi e spesa", icon: KeyRound },
  { id: "settings", label: "Impostazioni", hint: "Utilizzo e costi", icon: Settings2 },
  { id: "settings-status", label: "Stato e diagnostica", hint: "Impostazioni", icon: Stethoscope },
];

export function routeForCommand(id: string): string {
  // Voci conversazione della palette: `conversation:<id>` apre quel thread.
  if (id.startsWith("conversation:")) {
    return routes.conversation(id.slice("conversation:".length));
  }
  switch (id) {
    case "conversations":
      return routes.conversations;
    case "providers":
      return routes.providers;
    case "settings":
      return routes.settings;
    case "settings-status":
      return routes.settingsStatus;
    default:
      return routes.home;
  }
}
