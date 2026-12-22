import { afterEach, beforeEach } from "vitest";
import { cleanup } from "@testing-library/react";

beforeEach(() => {
  window.history.replaceState(null, "", "/");
  window.sessionStorage.clear();
  document.title = "mYagent";
});

afterEach(() => {
  cleanup();
});
