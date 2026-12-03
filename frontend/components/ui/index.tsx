/** Small building blocks shared by every area. Server-safe (no hooks). */
import Link from "next/link";
import type { ComponentProps, ReactNode } from "react";

const cx = (...classes: (string | false | null | undefined)[]) => classes.filter(Boolean).join(" ");

// ---------- buttons ----------

const buttonStyles = {
  primary: "bg-teal-600 text-white shadow-sm hover:bg-teal-700 focus-visible:outline-teal-600",
  dark: "bg-slate-900 text-white shadow-sm hover:bg-slate-800 focus-visible:outline-slate-900",
  secondary: "border border-slate-300 bg-white text-slate-800 hover:bg-slate-50 focus-visible:outline-slate-400",
  ghost: "text-slate-700 hover:bg-slate-100 focus-visible:outline-slate-400",
  danger: "border border-rose-200 bg-white text-rose-700 hover:bg-rose-50 focus-visible:outline-rose-500",
} as const;
const buttonSizes = { sm: "px-3 py-1.5 text-sm", md: "px-4 py-2 text-sm", lg: "px-5 py-2.5 text-base" } as const;

type ButtonLook = { variant?: keyof typeof buttonStyles; size?: keyof typeof buttonSizes };

export function buttonClass({ variant = "primary", size = "md" }: ButtonLook = {}, extra?: string) {
  return cx(
    "inline-flex items-center justify-center gap-2 rounded-full font-semibold transition focus-visible:outline-2 focus-visible:outline-offset-2 disabled:cursor-not-allowed disabled:opacity-50",
    buttonStyles[variant],
    buttonSizes[size],
    extra,
  );
}

export function Button({ variant, size, className, type = "button", ...props }: ComponentProps<"button"> & ButtonLook) {
  return <button type={type} className={buttonClass({ variant, size }, className)} {...props} />;
}

export function ButtonLink({ variant, size, className, ...props }: ComponentProps<typeof Link> & ButtonLook) {
  return <Link className={buttonClass({ variant, size }, className)} {...props} />;
}

// ---------- layout ----------

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900 sm:text-3xl">{title}</h1>
        {subtitle && <p className="mt-1 text-slate-600">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function Card({ className, ...props }: ComponentProps<"div">) {
  return <div className={cx("rounded-2xl border border-slate-200 bg-white", className)} {...props} />;
}

export function CardHeader({ title, action, icon }: { title: string; action?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex items-center gap-3 border-b border-slate-100 px-5 py-4">
      {icon && <span className="text-teal-600">{icon}</span>}
      <h2 className="font-semibold text-slate-900">{title}</h2>
      {action && <div className="ms-auto">{action}</div>}
    </div>
  );
}

export function EmptyState({ icon, title, action }: { icon?: ReactNode; title: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-3 px-6 py-12 text-center">
      {icon && <span className="grid size-12 place-items-center rounded-2xl bg-slate-100 text-slate-500">{icon}</span>}
      <p className="text-slate-600">{title}</p>
      {action}
    </div>
  );
}

export function Stat({ label, value, icon, tone = "teal" }: { label: string; value: ReactNode; icon?: ReactNode; tone?: Tone }) {
  return (
    <Card className="flex items-center gap-4 p-5">
      {icon && <span className={cx("grid size-11 shrink-0 place-items-center rounded-xl ring-1", toneStyles[tone])}>{icon}</span>}
      <div className="min-w-0">
        <p className="text-sm text-slate-500">{label}</p>
        <p className="mt-0.5 text-2xl font-bold tabular-nums text-slate-900">{value}</p>
      </div>
    </Card>
  );
}

// ---------- badges ----------

export type Tone = "teal" | "sky" | "amber" | "rose" | "slate" | "emerald" | "blue";
const toneStyles: Record<Tone, string> = {
  teal: "bg-teal-50 text-teal-700 ring-teal-100",
  sky: "bg-sky-50 text-sky-700 ring-sky-100",
  amber: "bg-amber-50 text-amber-800 ring-amber-100",
  rose: "bg-rose-50 text-rose-700 ring-rose-100",
  slate: "bg-slate-100 text-slate-700 ring-slate-200",
  emerald: "bg-emerald-50 text-emerald-700 ring-emerald-100",
  blue: "bg-blue-50 text-blue-700 ring-blue-100",
};

export function Badge({ tone = "slate", children, className }: { tone?: Tone; children: ReactNode; className?: string }) {
  return (
    <span className={cx("inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1", toneStyles[tone], className)}>
      {children}
    </span>
  );
}

export function LiveDot({ label }: { label: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700">
      <span className="relative flex size-2">
        <span className="absolute inline-flex size-full animate-ping rounded-full bg-emerald-400 opacity-75" />
        <span className="relative inline-flex size-2 rounded-full bg-emerald-500" />
      </span>
      {label}
    </span>
  );
}

export function Avatar({ initials, className }: { initials: string; className?: string }) {
  return (
    <span aria-hidden="true" className={cx("grid shrink-0 place-items-center rounded-full bg-gradient-to-br from-teal-100 to-sky-100 font-semibold text-teal-800", className ?? "size-10 text-sm")} dir="ltr">
      {initials}
    </span>
  );
}

// ---------- forms ----------

const fieldClass =
  "w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm placeholder:text-slate-400 focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20 disabled:bg-slate-50";

export function Field({ label, hint, children, className }: { label: string; hint?: string; children: ReactNode; className?: string }) {
  return (
    <label className={cx("block", className)}>
      <span className="mb-1.5 block text-sm font-medium text-slate-700">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-slate-500">{hint}</span>}
    </label>
  );
}

export function Input({ className, ...props }: ComponentProps<"input">) {
  return <input className={cx(fieldClass, className)} {...props} />;
}

export function Select({ className, ...props }: ComponentProps<"select">) {
  return <select className={cx(fieldClass, "pe-8", className)} {...props} />;
}

export function Textarea({ className, ...props }: ComponentProps<"textarea">) {
  return <textarea className={cx(fieldClass, "min-h-24", className)} {...props} />;
}

/** Message box for results and errors (role="status" so screen readers announce it). */
export function Notice({ tone = "sky", title, children }: { tone?: "sky" | "emerald" | "amber" | "rose"; title?: string; children?: ReactNode }) {
  const styles = {
    sky: "border-sky-200 bg-sky-50 text-sky-900",
    emerald: "border-emerald-200 bg-emerald-50 text-emerald-900",
    amber: "border-amber-200 bg-amber-50 text-amber-900",
    rose: "border-rose-200 bg-rose-50 text-rose-900",
  };
  return (
    <div role="status" className={cx("rounded-xl border px-4 py-3 text-sm", styles[tone])}>
      {title && <p className="font-semibold">{title}</p>}
      {children && <div className={title ? "mt-1" : undefined}>{children}</div>}
    </div>
  );
}

export function Stars({ value, className }: { value: number; className?: string }) {
  return (
    <span className={cx("inline-flex", className)} aria-hidden="true">
      {[1, 2, 3, 4, 5].map((n) => (
        <svg key={n} viewBox="0 0 20 20" className={cx("size-4", n <= Math.round(value) ? "fill-amber-400" : "fill-slate-200")}>
          <path d="m10 1.8 2.5 5.2 5.7.8-4.1 4 1 5.6L10 14.7l-5.1 2.7 1-5.6-4.1-4 5.7-.8z" />
        </svg>
      ))}
    </span>
  );
}

export function Table({ children }: { children: ReactNode }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[40rem] text-start text-sm">{children}</table>
    </div>
  );
}

export const th = "px-5 py-3 text-start text-xs font-semibold uppercase tracking-wide text-slate-500";
export const td = "px-5 py-3.5 align-middle text-slate-700";
