import type { ReactNode } from "react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { AlertIcon, CheckIcon, InfoIcon, XIcon } from "../icons";

export type NoticeTone = "info" | "success" | "warning" | "destructive";
const icons = { info: InfoIcon, success: CheckIcon, warning: AlertIcon, destructive: XIcon } as const;

/** Message box for results and errors (role="status" so screen readers announce it). */
export function Notice({ tone = "info", title, children, className }: { tone?: NoticeTone; title?: string; children?: ReactNode; className?: string }) {
  const Icon = icons[tone];
  return (
    <Alert role="status" variant={tone} className={className}>
      <Icon />
      {title && <AlertTitle>{title}</AlertTitle>}
      {children && <AlertDescription>{children}</AlertDescription>}
    </Alert>
  );
}
