import { cn } from "@/lib/utils";

export function SectionHeading({ eyebrow, title, subtitle, inverted = false }: { eyebrow: string; title: string; subtitle?: string; inverted?: boolean }) {
  return (
    <div className="mx-auto max-w-2xl text-center">
      <p className={cn(
        "inline-flex items-center gap-2 rounded-full px-3 py-1 text-xs font-semibold",
        inverted ? "bg-white/10 text-mint" : "bg-[color-mix(in_srgb,var(--primary)_9%,transparent)] text-primary",
      )}>
        <span className={cn("size-1.5 rounded-full", inverted ? "bg-mint" : "bg-primary")} />
        {eyebrow}
      </p>
      <h2 className={cn("mt-4 text-3xl font-bold tracking-[-0.03em] text-balance sm:text-4xl sm:leading-tight", inverted ? "text-white" : "text-navy")}>{title}</h2>
      {subtitle && <p className={cn("mt-4 text-base leading-relaxed", inverted ? "text-white/70" : "text-fg-2")}>{subtitle}</p>}
    </div>
  );
}
