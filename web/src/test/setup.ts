import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

afterEach(() => {
  cleanup();
  // The page pushes `/?q=…` on each search (US3); start every test at `/`.
  window.history.replaceState(null, "", "/");
  document.title = "";
});
