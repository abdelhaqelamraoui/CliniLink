"use client";

import { Button } from ".";

export function PrintButton({ label }: { label: string }) {
  return <Button size="sm" variant="secondary" className="print:hidden" onClick={() => window.print()}>{label}</Button>;
}
