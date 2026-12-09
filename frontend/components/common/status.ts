import type { badgeVariants } from "@/components/ui/badge";
import type { VariantProps } from "class-variance-authority";
import type { AccountStatus, AppointmentStatus, ResourceStatus } from "@/lib/api/types";

export type BadgeVariant = NonNullable<VariantProps<typeof badgeVariants>["variant"]>;

export const appointmentTone: Record<AppointmentStatus, BadgeVariant> = {
  CONFIRMED: "accent",
  CHECKED_IN: "blue",
  COMPLETED: "green",
  CANCELLED: "red",
  AUTO_CANCELLED_LATE: "red",
  CANCELLED_DOCTOR_ABSENT: "red",
  NO_SHOW: "amber",
  EXPIRED: "default",
};

export const accountTone: Record<AccountStatus, BadgeVariant> = { ACTIVE: "green", PENDING: "amber", DEACTIVATED: "default" };

export const resourceTone: Record<ResourceStatus, BadgeVariant> = { AVAILABLE: "green", IN_USE: "blue", MAINTENANCE: "amber" };
