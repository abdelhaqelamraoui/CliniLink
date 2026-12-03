import { ReportIcon } from "@/components/icons";
import { Badge, Card, EmptyState, PageHeader } from "@/components/ui";
import { PrintButton } from "@/components/ui/print-button";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { listMyReports } from "@/lib/api/reports";
import { fill, formatDate } from "@/lib/format";
import { requireSession } from "@/lib/session";

export default async function ReportsPage() {
  const [locale, t, session] = await Promise.all([getLocale(), getDictionary(), requireSession("/patient")]);
  const reports = await listMyReports(session);
  const r = t.patient.reports;

  return (
    <>
      <PageHeader title={r.title} subtitle={r.subtitle} />
      {reports.length === 0 ? (
        <Card><EmptyState icon={<ReportIcon className="size-6" />} title={r.empty} /></Card>
      ) : (
        <div className="space-y-4">
          {reports.map((rep) => (
            <Card key={rep.id} id={rep.id} className="scroll-mt-24 p-6">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="text-sm text-slate-500">{formatDate(locale, rep.date, "long")}</p>
                  <h2 className="mt-1 text-lg font-semibold text-slate-900">{fill(r.by, { doctor: rep.doctorName })}</h2>
                  <Badge tone="blue" className="mt-2">{t.specialties[rep.specialty]}</Badge>
                </div>
                <PrintButton label={r.print} />
              </div>
              {/* The report text is written by the doctor, in their language. */}
              <dl className="mt-5 grid gap-4 md:grid-cols-3" lang="en">
                {([["diagnosis", rep.diagnosis], ["prescription", rep.prescription], ["notes", rep.notes]] as const).map(([key, value]) => (
                  <div key={key} className="rounded-xl bg-slate-50 p-4">
                    <dt className="text-xs font-semibold uppercase tracking-wide text-slate-500" lang={locale}>{r[key]}</dt>
                    <dd className="mt-1.5 text-sm text-slate-800">{value}</dd>
                  </div>
                ))}
              </dl>
            </Card>
          ))}
        </div>
      )}
    </>
  );
}
