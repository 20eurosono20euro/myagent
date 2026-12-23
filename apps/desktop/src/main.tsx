import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/inter";
import "@fontsource-variable/jetbrains-mono";
import "./styles/tokens.css";
import "./styles/app.css";
import "./styles/settings.css";
import "./styles/conversation.css";
import "./styles/calm.css";
import "./styles/providers.css";
import "./styles/redesign.css";
import "./styles/redesign2.css";
import "./styles/frutiger.css";
import "./styles/a11y.css";
import "./styles/print.css";
import { App } from "./App";
import { applyDisplayPrefs, loadDisplayPrefs } from "./state/displayPrefs";

// Aspetto salvato applicato prima del primo render: niente salto di scala.
applyDisplayPrefs(loadDisplayPrefs());

const root = document.getElementById("root");
if (!root) throw new Error("mYagent: #root non trovato");

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
