import { afterEach, beforeEach } from "vitest";
import { cleanup } from "@testing-library/react";

beforeEach(() => {
  window.history.replaceState(null, "", "/");
  document.title = "mYagent · Centro di orchestrazione";
});

afterEach(() => {
  cleanup();
});
