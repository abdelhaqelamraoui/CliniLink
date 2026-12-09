"use client";

import { useState } from "react";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { createResource, deleteResource, updateResource } from "@/lib/api/doctors";
import type { Facility, Resource, ResourceStatus, ResourceType, Role } from "@/lib/api/types";
import { canManageUsers } from "@/lib/api/users";
import { errorMessage } from "@/lib/errors";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ConfirmDialog } from "../common/confirm-dialog";
import { EmptyState } from "../common/empty-state";
import { Field } from "../common/field";
import { Modal } from "../common/modal";
import { Notice } from "../common/notice";
import { IconAction, RowActions } from "../common/row-actions";
import { resourceTone } from "../common/status";
import { BuildingIcon, EditIcon, MonitorIcon, PlusIcon, TrashIcon, WrenchIcon } from "../icons";

type Text = {
  facilities: Dictionary["admin"]["facilities"];
  resourceType: Dictionary["resourceType"];
  resourceStatus: Dictionary["resourceStatus"];
  common: Dictionary["common"];
};

type Draft = Omit<Resource, "id">;
/** What the open modal does: add a resource, edit one (administrators), or change its status (staff). */
type Editing = { mode: "add" } | { mode: "edit" | "status"; resource: Resource };

/**
 * The resources (rooms, equipment, labs) with their own queue. Administrators add, edit and delete
 * them; staff change their status only.
 */
export function ResourcesTable({ initial, facilities, role, locale, t }: {
  initial: Resource[];
  facilities: Facility[];
  role: Role;
  locale: Locale;
  t: Text;
}) {
  const [items, setItems] = useState(initial);
  const [status, setStatus] = useState<{ tone: "success" | "destructive"; text: string } | null>(null);
  const [editing, setEditing] = useState<Editing | null>(null);
  const [deleting, setDeleting] = useState<Resource | null>(null);
  const [busy, setBusy] = useState(false);
  const [dialogError, setDialogError] = useState<string | null>(null);
  const f = t.facilities;
  const canEdit = canManageUsers(role); // ADMIN and SUPER_ADMIN
  const facilityName = (id: string) => facilities.find((x) => x.id === id)?.name ?? "";

  const close = () => { setEditing(null); setDeleting(null); setDialogError(null); };

  async function save(draft: Draft) {
    if (!editing) return;
    setBusy(true);
    setDialogError(null);
    try {
      if (editing.mode === "add") {
        const created = await createResource({ name: draft.name, type: draft.type, facilityId: draft.facilityId });
        setItems((prev) => [...prev, created]);
        setStatus({ tone: "success", text: f.created });
      } else {
        const changes = editing.mode === "status" ? { status: draft.status } : draft;
        const updated = await updateResource(editing.resource, changes);
        setItems((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
        setStatus({ tone: "success", text: f.updated });
      }
      close();
    } catch (e) {
      setDialogError(errorMessage(e, t.common.errors));
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!deleting) return;
    setBusy(true);
    setDialogError(null);
    try {
      await deleteResource(deleting.id);
      setItems((prev) => prev.filter((x) => x.id !== deleting.id));
      setStatus({ tone: "success", text: f.deleted });
      close();
    } catch (e) {
      setDialogError(errorMessage(e, t.common.errors));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card className="overflow-hidden">
      <CardHeader>
        <CardTitle>{f.resources}</CardTitle>
        {canEdit && (
          <CardAction>
            <Button size="sm" onClick={() => { setStatus(null); setEditing({ mode: "add" }); }}><PlusIcon />{f.addResource}</Button>
          </CardAction>
        )}
      </CardHeader>
      {status && <div className="px-4 pt-4"><Notice tone={status.tone}>{status.text}</Notice></div>}
      {items.length === 0 ? (
        <EmptyState icon={<BuildingIcon />} title={f.empty} />
      ) : (
        <Table className="min-w-[40rem]">
          <TableHeader>
            <TableRow>
              <TableHead>{f.name}</TableHead><TableHead>{f.type}</TableHead><TableHead>{f.facility}</TableHead>
              <TableHead>{f.status}</TableHead><TableHead className="text-end">{t.common.actions}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {items.map((r) => (
              <TableRow key={r.id}>
                <TableCell className="font-medium" lang="en">{r.name}</TableCell>
                <TableCell className="text-fg-2">{t.resourceType[r.type]}</TableCell>
                <TableCell className="text-fg-2">{facilityName(r.facilityId)}</TableCell>
                <TableCell><Badge variant={resourceTone[r.status]}>{t.resourceStatus[r.status]}</Badge></TableCell>
                <TableCell>
                  <RowActions>
                    <IconAction label={f.screen} icon={<MonitorIcon />} href={`/${locale}/screen/resources/${r.id}`} external />
                    {canEdit ? (
                      <IconAction label={f.edit} icon={<EditIcon />} tone="primary" onClick={() => setEditing({ mode: "edit", resource: r })} />
                    ) : (
                      <IconAction label={f.changeStatus} icon={<WrenchIcon />} tone="warning" onClick={() => setEditing({ mode: "status", resource: r })} />
                    )}
                    {canEdit && <IconAction label={f.delete} icon={<TrashIcon />} tone="danger" onClick={() => setDeleting(r)} />}
                  </RowActions>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}

      {editing && (
        <ResourceModal editing={editing} facilities={facilities} busy={busy} error={dialogError} t={t} onSave={save} onClose={close} />
      )}
      {deleting && (
        <ConfirmDialog title={f.deleteTitle} text={<><strong className="text-foreground" lang="en">{deleting.name}</strong> · {f.deleteText}</>}
          confirmLabel={t.common.delete} cancelLabel={t.common.cancel} closeLabel={t.common.close}
          busy={busy} error={dialogError} onConfirm={remove} onClose={close} />
      )}
    </Card>
  );
}

const FORM_ID = "resource-form";

/** Add or edit a resource; in "status" mode (staff), only its status. */
function ResourceModal({ editing, facilities, busy, error, t, onSave, onClose }: {
  editing: Editing;
  facilities: Facility[];
  busy: boolean;
  error: string | null;
  t: Text;
  onSave: (draft: Draft) => void;
  onClose: () => void;
}) {
  const f = t.facilities;
  const current = editing.mode === "add" ? null : editing.resource;
  const [draft, setDraft] = useState<Draft>({
    name: current?.name ?? "",
    type: current?.type ?? "ROOM",
    facilityId: current?.facilityId ?? facilities[0]?.id ?? "",
    status: current?.status ?? "AVAILABLE",
  });
  const title = editing.mode === "add" ? f.addTitle : editing.mode === "edit" ? f.editTitle : f.statusTitle;

  return (
    <Modal open onClose={onClose} title={title} description={editing.mode === "add" ? f.addSubtitle : current?.name} closeLabel={t.common.close}
      footer={
        <>
          <Button variant="outline" onClick={onClose} disabled={busy}>{t.common.cancel}</Button>
          <Button type="submit" form={FORM_ID} disabled={busy}>
            {busy ? t.common.saving : editing.mode === "add" ? <><PlusIcon />{f.addResource}</> : t.common.save}
          </Button>
        </>
      }>
      <form id={FORM_ID} className="grid gap-4 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); onSave(draft); }}>
        {editing.mode !== "status" && (
          <>
            <div className="sm:col-span-2">
              <Field label={f.resourceName}>
                <Input required autoFocus maxLength={80} value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} />
              </Field>
            </div>
            <Field label={f.type}>
              <NativeSelect wrapperClassName="w-full" value={draft.type} onChange={(e) => setDraft({ ...draft, type: e.target.value as ResourceType })}>
                {(Object.keys(t.resourceType) as ResourceType[]).map((x) => <NativeSelectOption key={x} value={x}>{t.resourceType[x]}</NativeSelectOption>)}
              </NativeSelect>
            </Field>
            <Field label={f.facility}>
              <NativeSelect wrapperClassName="w-full" value={draft.facilityId} onChange={(e) => setDraft({ ...draft, facilityId: e.target.value })}>
                {facilities.map((x) => <NativeSelectOption key={x.id} value={x.id}>{x.name}</NativeSelectOption>)}
              </NativeSelect>
            </Field>
          </>
        )}
        {editing.mode !== "add" && (
          <div className="sm:col-span-2">
            <Field label={f.status}>
              <NativeSelect wrapperClassName="w-full" value={draft.status} onChange={(e) => setDraft({ ...draft, status: e.target.value as ResourceStatus })}>
                {(Object.keys(t.resourceStatus) as ResourceStatus[]).map((s) => <NativeSelectOption key={s} value={s}>{t.resourceStatus[s]}</NativeSelectOption>)}
              </NativeSelect>
            </Field>
          </div>
        )}
        {error && <div className="sm:col-span-2"><Notice tone="destructive">{error}</Notice></div>}
      </form>
    </Modal>
  );
}
