import { Badge } from "@/components/ui/badge";

/** "Live" marker with a pulsing dot. */
export function LiveBadge({ label }: { label: string }) {
  return (
    <Badge variant="green">
      <span className="relative flex size-1.5">
        <span className="absolute inline-flex size-full animate-ping rounded-full bg-success opacity-60" />
        <span className="relative inline-flex size-1.5 rounded-full bg-success" />
      </span>
      {label}
    </Badge>
  );
}
