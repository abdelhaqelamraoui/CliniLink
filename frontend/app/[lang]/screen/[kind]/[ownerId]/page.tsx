import { notFound } from "next/navigation";
import { connection } from "next/server";
import { WaitingRoomScreen } from "@/components/queue/waiting-room-screen";
import { getDictionary } from "@/i18n/get-dictionary";
import { todayIso } from "@/lib/api/mock-data";
import { queueOwnerNames } from "@/lib/names";

export const dynamicParams = true;

/** /screen/doctors/{doctorId} and /screen/resources/{resourceId}: no sign-in, like the WebSocket. */
export default async function ScreenPage({ params }: PageProps<"/[lang]/screen/[kind]/[ownerId]">) {
  await connection();
  const { kind, ownerId } = await params;
  if (kind !== "doctors" && kind !== "resources") notFound();
  const t = await getDictionary();
  const type = kind === "doctors" ? "DOCTOR" : "RESOURCE";
  const owner = type === "DOCTOR" ? { doctor_id: ownerId } : { resource_id: ownerId };
  const name = (await queueOwnerNames([owner]))(owner);
  if (!name) notFound();

  return (
    <WaitingRoomScreen type={type} ownerId={ownerId} date={todayIso()} title={name}
      subtitle={type === "DOCTOR" ? t.screen.doctor : t.screen.resource} t={t.screen} />
  );
}
