import type { LucideIcon } from "lucide-react";
import {
  BrainCircuit,
  KeyRound,
  LayoutDashboard,
  ListChecks,
  MessagesSquare,
  Puzzle,
  ScrollText,
  Settings2,
  UsersRound,
  Workflow,
} from "lucide-react";

export interface NavItem {
  id: string;
  label: string;
  group: "Opera" | "Estendi" | "Sistema";
  icon: LucideIcon;
  available: boolean;
}

/**
 * Screens implemented in this preview: Panoramica, Conversazioni,
 * Provider & chiavi and Impostazioni > Usage.
 * Other entries are visible so the information architecture can be reviewed;
 * selecting one explains that the screen is planned (see App.onNavigate).
 */
export const navItems: NavItem[] = [
  { id: "dashboard", label: "Panoramica", group: "Opera", icon: LayoutDashboard, available: true },
  { id: "conversations", label: "Conversazioni", group: "Opera", icon: MessagesSquare, available: true },
  { id: "agents", label: "Agenti & team", group: "Opera", icon: UsersRound, available: false },
  { id: "workflows", label: "Workflow", group: "Opera", icon: Workflow, available: false },
  { id: "runs", label: "Attività", group: "Opera", icon: ListChecks, available: false },
  { id: "providers", label: "Provider & chiavi", group: "Estendi", icon: KeyRound, available: true },
  { id: "plugins", label: "Plugin & skill", group: "Estendi", icon: Puzzle, available: false },
  { id: "memory", label: "Memoria", group: "Estendi", icon: BrainCircuit, available: false },
  { id: "audit", label: "Log & audit", group: "Sistema", icon: ScrollText, available: false },
  { id: "settings", label: "Impostazioni", group: "Sistema", icon: Settings2, available: true },
];

export const navGroups = ["Opera", "Estendi", "Sistema"] as const;
