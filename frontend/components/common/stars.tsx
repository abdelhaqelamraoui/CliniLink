import { cn } from "@/lib/utils";
import { StarIcon } from "../icons";

/** Rating out of five, drawn with filled stars. */
export function Stars({ value, className }: { value: number; className?: string }) {
  return (
    <span className={cn("inline-flex", className)} aria-hidden="true">
      {[1, 2, 3, 4, 5].map((n) => (
        <StarIcon key={n} className={cn("size-3.5", n <= Math.round(value) ? "fill-warning text-warning" : "fill-surface-3 text-surface-3")} />
      ))}
    </span>
  );
}
