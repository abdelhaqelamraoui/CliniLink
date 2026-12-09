"use client";

import { useEffect, useMemo, useState } from "react";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { listAllDoctors, listFacilities } from "@/lib/api/doctors";
import { getStaffAssignments, replaceStaffAssignments } from "@/lib/api/users";
import type { AssignmentKind, AssignmentTarget, Doctor, Facility, StaffAssignments, UserAccount } from "@/lib/api/types";
import { errorMessage } from "@/lib/errors";
import { fill } from "@/lib/format";
import type { Session } from "@/lib/session";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Modal } from "../common/modal";
import { Notice } from "../common/notice";
import { SearchIcon } from "../icons";

export type AssignmentsText = {
  assignments: Dictionary["admin"]["assignments"];
  common: Dictionary["common"];
};

const key = (t: AssignmentTarget) => `${t.kind}:${t.id}`;

/**
 * The doctors and facilities a STAFF member works for (user-auth-service
 * /admin/staff/{id}/assignments). The choices come from doctor-availability-service (sample data
 * until it exists); ids it does not know are kept and shown as such. Saving sends the complete
 * set with the version last read.
 */
export function StaffAssignmentsModal({ account, session, t, onClose }: {
  account: UserAccount;
  session: Session;
  t: AssignmentsText;
  onClose: () => void;
}) {
  const [current, setCurrent] = useState<StaffAssignments | null>(null);
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const [doctors, setDoctors] = useState<Doctor[]>([]);
  const [facilities, setFacilities] = useState<Facility[]>([]);
  const [filter, setFilter] = useState("");
  const [loadError, setLoadError] = useState<unknown>(null);
  const [status, setStatus] = useState<{ tone: "success" | "destructive"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const a = t.assignments;
  const [stableSession] = useState(session);

  useEffect(() => {
    let cancelled = false;
    Promise.all([getStaffAssignments(stableSession, account.id), listAllDoctors(), listFacilities()])
      .then(([assigned, allDoctors, allFacilities]) => {
        if (cancelled) return;
        setCurrent(assigned);
        setChosen(new Set(assigned.targets.map(key)));
        setDoctors(allDoctors);
        setFacilities(allFacilities);
      })
      .catch((e) => { if (!cancelled) setLoadError(e ?? new Error("load failed")); });
    return () => { cancelled = true; };
  }, [stableSession, account.id]);

  /** Assigned ids that the lists do not contain (deleted, or from another environment). */
  const unknown = useMemo(() => {
    const known = new Set([...doctors.map((d) => `DOCTOR:${d.id}`), ...facilities.map((f) => `FACILITY:${f.id}`)]);
    return (current?.targets ?? []).filter((target) => !known.has(key(target)));
  }, [current, doctors, facilities]);

  function toggle(kind: AssignmentKind, id: string) {
    setStatus(null);
    setChosen((prev) => {
      const next = new Set(prev);
      const k = `${kind}:${id}`;
      if (next.has(k)) next.delete(k); else next.add(k);
      return next;
    });
  }

  async function save() {
    if (!current) return;
    setBusy(true);
    setStatus(null);
    try {
      const targets = [...chosen].map((k) => {
        const [kind, id] = k.split(":") as [AssignmentKind, string];
        return { kind, id };
      });
      const saved = await replaceStaffAssignments(stableSession, account.id, targets, current.version);
      setCurrent(saved);
      setChosen(new Set(saved.targets.map(key)));
      setStatus({ tone: "success", text: a.saved });
    } catch (e) {
      setStatus({ tone: "destructive", text: errorMessage(e, t.common.errors) });
    } finally {
      setBusy(false);
    }
  }

  const needle = filter.trim().toLowerCase();
  const shownFacilities = facilities.filter((f) => !needle || `${f.name} ${f.city}`.toLowerCase().includes(needle));
  const shownDoctors = doctors.filter((d) => !needle || `${d.firstName} ${d.lastName} ${d.facilityName}`.toLowerCase().includes(needle));
  const editable = account.status === "ACTIVE" && account.role === "STAFF";

  const option = (kind: AssignmentKind, id: string, label: string, detail: string) => (
    <label key={`${kind}:${id}`} className="flex cursor-pointer items-center gap-2.5 rounded-md px-2 py-1.5 transition-colors hover:bg-surface-2 has-disabled:cursor-default">
      <Checkbox disabled={!editable} checked={chosen.has(`${kind}:${id}`)} onCheckedChange={() => toggle(kind, id)} />
      <span className="min-w-0">
        <span className="block truncate font-medium">{label}</span>
        <span className="block truncate text-xs text-fg-3">{detail}</span>
      </span>
    </label>
  );

  return (
    <Modal open size="lg" onClose={onClose} closeLabel={t.common.close}
      title={`${a.title} · ${account.firstName} ${account.lastName}`} description={a.subtitle}
      footer={
        <>
          {current && <span className="me-auto text-ui text-fg-3">{fill(a.selected, { n: chosen.size })}</span>}
          <Button variant="outline" onClick={onClose}>{t.common.close}</Button>
          {editable && <Button onClick={save} disabled={busy || !current}>{busy ? t.common.saving : t.common.save}</Button>}
        </>
      }>
      {loadError != null && <Notice tone="destructive">{errorMessage(loadError, t.common.errors)}</Notice>}
      {!current && loadError == null && <p className="text-fg-3">{t.common.loading}</p>}
      {current && (
        <div className="flex flex-col gap-3.5">
          {!editable && <Notice tone="warning">{a.notEditable}</Notice>}
          <div className="relative">
            <SearchIcon className="pointer-events-none absolute start-2.5 top-1/2 size-3.5 -translate-y-1/2 text-fg-3" />
            <Input type="search" className="ps-8" placeholder={a.filter} aria-label={a.filter} value={filter} onChange={(e) => setFilter(e.target.value)} />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <section>
              <h3 className="px-2 text-2xs font-semibold tracking-[0.06em] text-fg-3 uppercase">{a.facilities}</h3>
              <div className="mt-1 max-h-72 overflow-y-auto rounded-md border p-1">
                {shownFacilities.map((f) => option("FACILITY", f.id, f.name, f.city))}
              </div>
            </section>
            <section>
              <h3 className="px-2 text-2xs font-semibold tracking-[0.06em] text-fg-3 uppercase">{a.doctors}</h3>
              <div className="mt-1 max-h-72 overflow-y-auto rounded-md border p-1">
                {shownDoctors.map((d) => option("DOCTOR", d.id, `Dr. ${d.firstName} ${d.lastName}`, d.facilityName))}
              </div>
            </section>
          </div>
          {unknown.length > 0 && (
            <section>
              <h3 className="px-2 text-2xs font-semibold tracking-[0.06em] text-fg-3 uppercase">{a.unknown}</h3>
              <div className="mt-1">
                {unknown.map((target) => option(target.kind, target.id, target.kind === "DOCTOR" ? a.unknownDoctor : a.unknownFacility, target.id))}
              </div>
            </section>
          )}
          {status && <Notice tone={status.tone}>{status.text}</Notice>}
        </div>
      )}
    </Modal>
  );
}
