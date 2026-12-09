import type { ReactNode } from "react";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";

/** A form field: label above its control (the label wraps it), optional hint below. */
export function Field({ label, hint, children, className }: { label: string; hint?: string; children: ReactNode; className?: string }) {
  return (
    <Label className={cn("flex-col items-stretch gap-1.5 leading-normal select-auto", className)}>
      <span>{label}</span>
      {children}
      {hint && <span className="text-xs font-normal text-fg-3">{hint}</span>}
    </Label>
  );
}
