"use client";

import { useMemo, useState } from "react";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import type { QueueType } from "@/lib/api/types";
import { formatTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { EmptyState } from "../common/empty-state";
import { IconAction, RowActions } from "../common/row-actions";
import { Stat, StatGrid } from "../common/stat";
import { BuildingIcon, MonitorIcon, PlayIcon, PulseIcon, QueueIcon, SearchIcon, StethoscopeIcon, UsersIcon } from "../icons";

/** One queue of the day, as the board shows it (built on the server from a QueueSnapshot). */
export interface QueueRow {
  key: string;
  type: QueueType;
  name: string;
  /** Null until the queue is opened (first check-in of the day). */
  queueId: string | null;
  ownerId: string;
  waiting: number;
  serving: { name: string; time: string } | null;
  nextTime: string | null;
}

type Filter = "ALL" | QueueType;

/**
 * Every queue of the day in one table: counts on top, filter by type, search by name, keep only
 * queues with patients waiting. Busiest queues first.
 */
export function QueuesBoard({ rows, locale, t }: { rows: QueueRow[]; locale: Locale; t: Dictionary["admin"]["queues"] }) {
  const [filter, setFilter] = useState<Filter>("ALL");
  const [query, setQuery] = useState("");
  const [onlyWaiting, setOnlyWaiting] = useState(false);

  const counts = { ALL: rows.length, DOCTOR: rows.filter((r) => r.type === "DOCTOR").length, RESOURCE: rows.filter((r) => r.type === "RESOURCE").length };
  const maxWaiting = Math.max(1, ...rows.map((r) => r.waiting));
  const visible = useMemo(() => {
    const q = query.trim().toLocaleLowerCase(locale);
    return rows
      .filter((r) => filter === "ALL" || r.type === filter)
      .filter((r) => !onlyWaiting || r.waiting > 0)
      .filter((r) => !q || r.name.toLocaleLowerCase(locale).includes(q))
      .sort((a, b) => b.waiting - a.waiting || Number(!!b.serving) - Number(!!a.serving) || a.name.localeCompare(b.name, locale));
  }, [rows, filter, onlyWaiting, query, locale]);

  return (
    <div className="space-y-5">
      <StatGrid>
        <Stat icon={<QueueIcon />} label={t.stats.queues} value={rows.length} />
        <Stat icon={<PulseIcon />} label={t.stats.open} value={rows.filter((r) => r.queueId).length} />
        <Stat icon={<UsersIcon />} label={t.stats.waiting} value={rows.reduce((n, r) => n + r.waiting, 0)} />
        <Stat icon={<StethoscopeIcon />} label={t.stats.serving} value={rows.filter((r) => r.serving).length} />
      </StatGrid>

      <div className="flex flex-wrap items-center gap-3">
        <Tabs value={filter} onValueChange={(v) => setFilter(v as Filter)}>
          <TabsList>
            {(["ALL", "DOCTOR", "RESOURCE"] as const).map((f) => (
              <TabsTrigger key={f} value={f} className="gap-2 px-3">
                {f === "DOCTOR" ? <StethoscopeIcon /> : f === "RESOURCE" ? <BuildingIcon /> : <QueueIcon />}
                {f === "ALL" ? t.all : f === "DOCTOR" ? t.doctorQueues : t.resourceQueues}
                <span className="rounded-full bg-surface-3 px-1.5 text-2xs font-semibold tabular-nums text-fg-2">{counts[f]}</span>
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>
        <label className="flex items-center gap-2 text-ui text-fg-2">
          <Checkbox checked={onlyWaiting} onCheckedChange={(v) => setOnlyWaiting(v === true)} />
          {t.onlyWaiting}
        </label>
        <label className="relative ms-auto min-w-56 max-sm:w-full">
          <span className="sr-only">{t.searchPlaceholder}</span>
          <SearchIcon className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-fg-4" />
          <Input type="search" className="ps-9" placeholder={t.searchPlaceholder} value={query} onChange={(e) => setQuery(e.target.value)} />
        </label>
      </div>

      <Card className="overflow-hidden">
        {visible.length === 0 ? (
          <EmptyState icon={<QueueIcon />} title={rows.length === 0 ? t.empty : t.noMatch} />
        ) : (
          <Table className="min-w-[48rem]">
            <TableHeader>
              <TableRow>
                <TableHead>{t.queue}</TableHead>
                <TableHead>{t.state}</TableHead>
                <TableHead>{t.nowServing}</TableHead>
                <TableHead>{t.waitingCol}</TableHead>
                <TableHead>{t.next}</TableHead>
                <TableHead className="text-end">{t.manage}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {visible.map((r) => {
                const Icon = r.type === "DOCTOR" ? StethoscopeIcon : BuildingIcon;
                const load = r.waiting / maxWaiting;
                return (
                  <TableRow key={r.key}>
                    <TableCell>
                      <span className="flex items-center gap-3">
                        <span className={cn("grid size-9 shrink-0 place-items-center rounded-lg",
                          r.type === "DOCTOR" ? "bg-[color-mix(in_srgb,var(--primary)_10%,transparent)] text-primary" : "bg-[color-mix(in_srgb,var(--violet)_10%,transparent)] text-violet")}>
                          <Icon className="size-[18px]" />
                        </span>
                        <span className="min-w-0">
                          <span className="block truncate font-medium">{r.name}</span>
                          <span className="block text-xs text-fg-3">{r.type === "DOCTOR" ? t.doctorQueues : t.resourceQueues}</span>
                        </span>
                      </span>
                    </TableCell>
                    <TableCell>
                      {r.queueId
                        ? <Badge variant="green"><span className="size-1.5 rounded-full bg-success" />{t.open}</Badge>
                        : <Badge variant="outline">{t.notOpened}</Badge>}
                    </TableCell>
                    <TableCell>
                      {r.serving
                        ? <span><span className="font-medium">{r.serving.name}</span> <span className="text-fg-3 tabular-nums" dir="ltr">· {formatTime(r.serving.time)}</span></span>
                        : <span className="text-fg-4">{t.nobody}</span>}
                    </TableCell>
                    <TableCell>
                      <span className="flex items-center gap-2.5">
                        <span className={cn("w-6 text-end font-semibold tabular-nums", r.waiting === 0 ? "text-fg-4" : r.waiting > 2 ? "text-warning" : "text-foreground")}>{r.waiting}</span>
                        <span className="h-1.5 w-20 overflow-hidden rounded-full bg-surface-3" aria-hidden="true">
                          <span className={cn("block h-full rounded-full", r.waiting > 2 ? "bg-warning" : "bg-primary")} style={{ width: `${load * 100}%` }} />
                        </span>
                      </span>
                    </TableCell>
                    <TableCell className="tabular-nums text-fg-2" dir="ltr">{r.nextTime ? formatTime(r.nextTime) : <span className="text-fg-4">—</span>}</TableCell>
                    <TableCell>
                      <RowActions>
                        <IconAction label={t.manageAction} icon={<PlayIcon />} tone="primary" disabled={!r.queueId}
                          href={r.queueId ? `/${locale}/admin/queues/${r.queueId}` : undefined} />
                        <IconAction label={t.screenAction} icon={<MonitorIcon />} external
                          href={`/${locale}/screen/${r.type === "DOCTOR" ? "doctors" : "resources"}/${r.ownerId}`} />
                      </RowActions>
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        )}
      </Card>
    </div>
  );
}
