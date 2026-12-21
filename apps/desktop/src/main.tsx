import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/inter";
import "@fontsource-variable/newsreader";
import "@fontsource-variable/jetbrains-mono";
import "./styles/tokens.css";
import "./styles/app.css";
import "./styles/settings.css";
import "./styles/conversation.css";
import "./styles/calm.css";
import "./styles/providers.css";
import "./styles/a11y.css";
import { App } from "./App";

const root = document.getElementById("root");
if (!root) throw new Error("mYagent: #root non trovato");

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
