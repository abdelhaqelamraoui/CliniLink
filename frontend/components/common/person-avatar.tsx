import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { cn } from "@/lib/utils";

const sizes = { sm: "size-7 text-2xs", md: "size-8 text-xs", lg: "size-10 text-sm", xl: "size-14 text-lg" } as const;

/** Initials on a soft accent tint (the template's .av). */
export function PersonAvatar({ initials, size = "md", className }: { initials: string; size?: keyof typeof sizes; className?: string }) {
  return (
    <Avatar aria-hidden="true" className={cn(sizes[size], className)}>
      <AvatarFallback dir="ltr"
        className="bg-[color-mix(in_srgb,var(--primary)_14%,var(--card))] font-semibold tracking-[0.01em] text-[color-mix(in_srgb,var(--primary)_60%,var(--foreground))]">
        {initials}
      </AvatarFallback>
    </Avatar>
  );
}
