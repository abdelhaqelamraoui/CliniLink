import { ReportIcon } from "@/components/icons";
import { EmptyState } from "@/components/common/empty-state";
import { PageHeader } from "@/components/common/page-header";
import { PrintButton } from "@/components/common/print-button";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { getDictionary, getLocale } from "@/i18n/get-dictionary";
import { listMyReports } from "@/lib/api/reports";
import { fill, formatDate } from "@/lib/format";
import { getSession } from "@/lib/auth/session";

export default async function ReportsPage() {
  const [locale, t, session] = await Promise.all([getLocale(), getDictionary(), getSession("patient")]);
  const reports = await listMyReports(session);
  const r = t.patient.reports;

  return (
    <>
      <PageHeader title={r.title} subtitle={r.subtitle} />
      {reports.length === 0 ? (
        <Card><EmptyState icon={<ReportIcon />} title={r.empty} /></Card>
      ) : (
        <div className="space-y-3">
          {reports.map((rep) => (
            <Card key={rep.id} id={rep.id} className="scroll-mt-24 p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="text-xs text-fg-3">{formatDate(locale, rep.date, "long")}</p>
                  <h2 className="mt-0.5 text-base font-semibold">{fill(r.by, { doctor: rep.doctorName })}</h2>
                  <Badge variant="blue" className="mt-2">{t.specialties[rep.specialty]}</Badge>
                </div>
                <PrintButton label={r.print} />
              </div>
              {/* The report text is written by the doctor, in their language. */}
              <dl className="mt-4 grid gap-3 md:grid-cols-3" lang="en">
                {([["diagnosis", rep.diagnosis], ["prescription", rep.prescription], ["notes", rep.notes]] as const).map(([key, value]) => (
                  <div key={key} className="rounded-md border bg-sunken p-3">
                    <dt className="text-2xs font-semibold tracking-[0.06em] text-fg-3 uppercase" lang={locale}>{r[key]}</dt>
                    <dd className="mt-1.5">{value}</dd>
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
