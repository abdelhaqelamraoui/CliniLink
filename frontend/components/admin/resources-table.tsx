"use client";

import { useState } from "react";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { createResource, setResourceStatus } from "@/lib/api/doctors";
import type { Facility, Resource, ResourceStatus, ResourceType } from "@/lib/api/types";
import { errorMessage } from "@/lib/errors";
import { Badge, Button, Card, CardHeader, Field, Input, Notice, Select, Table, td, th, type Tone } from "../ui";
import { PlusIcon } from "../icons";

type Text = {
  facilities: Dictionary["admin"]["facilities"];
  resourceType: Dictionary["resourceType"];
  resourceStatus: Dictionary["resourceStatus"];
  common: Dictionary["common"];
};

const statusTone: Record<ResourceStatus, Tone> = { AVAILABLE: "emerald", IN_USE: "sky", MAINTENANCE: "amber" };

export function ResourcesTable({ initial, facilities, canCreate, t }: { initial: Resource[]; facilities: Facility[]; canCreate: boolean; t: Text }) {
  const [items, setItems] = useState(initial);
  const [status, setStatus] = useState<{ tone: "emerald" | "rose"; text: string } | null>(null);
  const [name, setName] = useState("");
  const [type, setType] = useState<ResourceType>("ROOM");
  const [facilityId, setFacilityId] = useState(facilities[0]?.id ?? "");
  const f = t.facilities;
  const facilityName = (id: string) => facilities.find((x) => x.id === id)?.name ?? "";

  async function changeStatus(r: Resource, next: ResourceStatus) {
    try {
      const updated = await setResourceStatus(r.id, next);
      setItems((prev) => prev.map((x) => (x.id === r.id ? updated : x)));
    } catch (e) {
      setStatus({ tone: "rose", text: errorMessage(e, t.common.errors) });
    }
  }

  async function add(e: React.FormEvent) {
    e.preventDefault();
    try {
      const created = await createResource({ name, type, facilityId });
      setItems((prev) => [...prev, created]);
      setName("");
      setStatus({ tone: "emerald", text: f.created });
    } catch (err) {
      setStatus({ tone: "rose", text: errorMessage(err, t.common.errors) });
    }
  }

  return (
    <Card>
      <CardHeader title={f.resources} />
      <Table>
        <thead className="border-b border-slate-100 bg-slate-50/60">
          <tr><th className={th}>{f.name}</th><th className={th}>{f.type}</th><th className={th}>{f.facility}</th><th className={th}>{f.status}</th></tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {items.map((r) => (
            <tr key={r.id}>
              <td className={`${td} font-medium text-slate-900`} lang="en">{r.name}</td>
              <td className={td}>{t.resourceType[r.type]}</td>
              <td className={td}>{facilityName(r.facilityId)}</td>
              <td className={td}>
                <span className="flex items-center gap-2">
                  <Badge tone={statusTone[r.status]}>{t.resourceStatus[r.status]}</Badge>
                  <Select value={r.status} onChange={(e) => changeStatus(r, e.target.value as ResourceStatus)} aria-label={`${f.status}: ${r.name}`} className="w-auto py-1 text-xs">
                    {(Object.keys(t.resourceStatus) as ResourceStatus[]).map((s) => <option key={s} value={s}>{t.resourceStatus[s]}</option>)}
                  </Select>
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </Table>
      {status && !canCreate && <div className="border-t border-slate-100 p-5"><Notice tone={status.tone}>{status.text}</Notice></div>}
      {canCreate && <form onSubmit={add} className="grid gap-3 border-t border-slate-100 p-5 sm:grid-cols-4 sm:items-end">
        <Field label={f.resourceName}><Input required value={name} onChange={(e) => setName(e.target.value)} maxLength={80} /></Field>
        <Field label={f.type}>
          <Select value={type} onChange={(e) => setType(e.target.value as ResourceType)}>
            {(Object.keys(t.resourceType) as ResourceType[]).map((x) => <option key={x} value={x}>{t.resourceType[x]}</option>)}
          </Select>
        </Field>
        <Field label={f.facility}>
          <Select value={facilityId} onChange={(e) => setFacilityId(e.target.value)}>
            {facilities.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
          </Select>
        </Field>
        <Button type="submit" variant="secondary"><PlusIcon className="size-4" />{f.addResource}</Button>
        {status && <div className="sm:col-span-4"><Notice tone={status.tone}>{status.text}</Notice></div>}
      </form>}
    </Card>
  );
}
