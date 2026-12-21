import type { LucideIcon } from "lucide-react";
import { House, KeyRound, MessagesSquare, Settings2 } from "lucide-react";

export interface NavItem {
  id: string;
  label: string;
  icon: LucideIcon;
}

/**
 * Schermate realmente disponibili nell'anteprima. Le voci pianificate non
 * stanno in navigazione finché non esistono: niente vicoli ciechi.
 */
export const navItems: NavItem[] = [
  { id: "dashboard", label: "Home", icon: House },
  { id: "conversations", label: "Conversazioni", icon: MessagesSquare },
  { id: "providers", label: "Provider & chiavi", icon: KeyRound },
  { id: "settings", label: "Impostazioni", icon: Settings2 },
];
