import type { ReactNode } from "react";

/** The template's page header (.ph): 23px title, a muted line under it, actions at the end. */
export function PageHeader({ title, subtitle, actions }: { title: ReactNode; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-start gap-3">
      <div className="min-w-0">
        <h1 className="text-xl font-semibold tracking-[-0.022em] text-balance sm:text-2xl">{title}</h1>
        {subtitle && <p className="mt-1 text-fg-2">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-1.5 max-sm:w-full sm:ms-auto">{actions}</div>}
    </div>
  );
}

/** A section title inside a page (the template's h2.sec). */
export function SectionTitle({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex items-center gap-3">
      <h2 className="text-base font-semibold tracking-[-0.01em]">{children}</h2>
      {action && <div className="ms-auto">{action}</div>}
    </div>
  );
}
