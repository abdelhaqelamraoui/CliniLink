import { cn } from "@/lib/utils";

type LogoProps = {
  /** Unique per page: names the mark's gradient, so two logos on one page don't share it. */
  id: string;
  className?: string;
  withText?: boolean;
  size?: "sm" | "md" | "lg";
  /** On dark backgrounds: white wordmark. */
  inverted?: boolean;
};

/**
 * CliniLink's mark (same drawing as app/icon.svg): a "C" around a medical cross, its opening
 * joined to a mint dot, the link between patients and care, on a teal tile.
 */
export function LogoMark({ id = "mark", className }: { id?: string; className?: string }) {
  const gradient = `cl-logo-${id}`;
  return (
    <svg viewBox="0 0 48 48" fill="none" aria-hidden="true" className={className}>
      <defs>
        <linearGradient id={gradient} x1="4" y1="2" x2="44" y2="46" gradientUnits="userSpaceOnUse">
          <stop stopColor="#17A89F" />
          <stop offset="1" stopColor="#0A5E78" />
        </linearGradient>
      </defs>
      <rect width="48" height="48" rx="13" fill={`url(#${gradient})`} />
      <path d="M32.5 32.5A12 12 0 1 1 32.5 15.5" stroke="#fff" strokeWidth="5" strokeLinecap="round" />
      <rect x="22" y="18.5" width="4" height="11" rx="1.6" fill="#fff" />
      <rect x="18.5" y="22" width="11" height="4" rx="1.6" fill="#fff" />
      <circle cx="38.5" cy="24" r="3" fill="#8BEBDD" />
    </svg>
  );
}

const sizes = {
  sm: { mark: "size-7", text: "text-base", gap: "gap-2" },
  md: { mark: "size-9", text: "text-lg", gap: "gap-2.5" },
  lg: { mark: "size-11", text: "text-xl", gap: "gap-3" },
} as const;

export function Logo({ id, className, withText = true, size = "md", inverted = false }: LogoProps) {
  const s = sizes[size];
  return (
    <span className={cn("inline-flex items-center", s.gap, className)}>
      <LogoMark id={id} className={cn(s.mark, "shrink-0 drop-shadow-[0_1px_1px_rgba(10,94,120,0.25)]")} />
      {withText && (
        <span
          className={cn(s.text, "font-sans font-bold tracking-[-0.02em]", inverted ? "text-white" : "text-navy")}
          dir="ltr"
        >
          Clini<span className={inverted ? "text-mint" : "text-primary"}>Link</span>
        </span>
      )}
    </span>
  );
}
