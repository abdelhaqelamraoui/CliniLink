"use client";

import { Button } from "@/components/ui/button";
import { PrintIcon } from "../icons";

export function PrintButton({ label }: { label: string }) {
  return <Button size="sm" variant="outline" className="print:hidden" onClick={() => window.print()}><PrintIcon />{label}</Button>;
}
