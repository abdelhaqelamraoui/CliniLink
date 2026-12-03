import type { Dictionary } from "@/i18n/dictionaries/en";
import { ApiError } from "./api/client";

/** Translated message for an API error code, falling back to a generic one. */
export function errorMessage(error: unknown, t: Dictionary["common"]["errors"]): string {
  if (error instanceof ApiError && error.code in t) return t[error.code as keyof typeof t];
  return t.generic;
}

export const errorCode = (error: unknown) => (error instanceof ApiError ? error.code : "UNKNOWN");
