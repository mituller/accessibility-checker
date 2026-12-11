// Real `structuredContent` answers from `get_criterion`, captured from the tool (tasks T015).
import type { LookupResponse } from "../types";
import found143 from "./found-1.4.3.json";
import found247 from "./found-2.4.7.json";
import multipleContrast from "./multiple-contrast.json";
import notFound999 from "./not-found-9.9.9.json";
import obsolete411 from "./obsolete-4.1.1.json";

export const fixtures = {
  "found-1.4.3": found143 as LookupResponse,
  "found-2.4.7": found247 as LookupResponse,
  "obsolete-4.1.1": obsolete411 as LookupResponse,
  "multiple-contrast": multipleContrast as LookupResponse,
  "not-found-9.9.9": notFound999 as LookupResponse,
} as const;

export type FixtureName = keyof typeof fixtures;
