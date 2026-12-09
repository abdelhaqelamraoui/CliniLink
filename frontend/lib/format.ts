import type { Locale } from "@/i18n/config";

/**
 * Dates and times are clinic wall-clock values ("2026-12-03T10:30:00", "10:30:00"), shown as they
 * are, whatever the viewer's time zone. They are parsed as UTC and formatted in UTC for that reason.
 * TODO(api): if the API returns offsets (…+01:00), format with timeZone "Europe/Paris" instead.
 */
const tag = (locale: Locale) => (locale === "ar" ? "ar-u-nu-latn" : "en-GB");

function parse(value: string): Date {
  if (value.length === 10) return new Date(`${value}T00:00:00Z`);
  // Clinic-local wall-clock time: an offset ("+01:00") is dropped, like formatTime does.
  return new Date(`${value.slice(0, 19)}Z`);
}

export function formatDate(locale: Locale, value: string, style: "short" | "long" = "short"): string {
  return new Intl.DateTimeFormat(tag(locale), {
    timeZone: "UTC",
    weekday: style === "long" ? "long" : "short",
    day: "numeric",
    month: style === "long" ? "long" : "short",
    ...(style === "long" ? { year: "numeric" } : {}),
  }).format(parse(value));
}

/** "10:30" from "10:30:00" or from a date-time. */
export function formatTime(value: string): string {
  return value.length <= 8 ? value.slice(0, 5) : value.slice(11, 16);
}

export function formatPrice(locale: Locale, euros: number): string {
  return new Intl.NumberFormat(tag(locale), { style: "currency", currency: "EUR", maximumFractionDigits: 0 }).format(euros);
}

export function formatRating(locale: Locale, rating: number): string {
  return new Intl.NumberFormat(tag(locale), { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(rating);
}

/** Replaces {name} placeholders: fill("Hello, {name}", { name: "Amine" }). */
export function fill(template: string, values: Record<string, string | number>): string {
  return template.replace(/\{(\w+)\}/g, (_, key: string) => String(values[key] ?? `{${key}}`));
}

export const initials = (name: string) =>
  name.replace(/^Dr\.?\s+/, "").split(/\s+/).slice(0, 2).map((p) => p[0]?.toUpperCase() ?? "").join("");
