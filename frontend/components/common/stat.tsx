import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

/** The template's .stats: one bordered strip, cells split by hairlines. */
export function StatGrid({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div className={cn("grid overflow-hidden rounded-lg border bg-card sm:grid-flow-col sm:auto-cols-fr", className)}>
      {children}
    </div>
  );
}

/** One cell of a StatGrid: label (with icon), big tabular value, optional note. */
export function Stat({ label, value, icon, note }: { label: string; value: ReactNode; icon?: ReactNode; note?: ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5 px-4 py-3.5 transition-colors not-first:border-t hover:bg-surface-2 sm:not-first:border-t-0 sm:not-first:border-s">
      <p className="flex items-center gap-1.5 text-ui text-fg-2 [&_svg]:size-3.5 [&_svg]:text-fg-3">{icon}{label}</p>
      <p className="text-[22px] leading-[1.1] font-semibold tracking-[-0.02em] tabular-nums">{value}</p>
      {note && <p className="text-xs text-fg-3">{note}</p>}
    </div>
  );
}
