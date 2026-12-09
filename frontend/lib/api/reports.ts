/**
 * Medical Records Service (medical-records-service), through the API gateway. Only the patient,
 * the author and staff can read a report; only the visit's doctor writes it, once it is completed.
 */
import { ApiError, apiFetch } from "./client";
import type { MedicalReport, ReportDraft } from "./types";
import type { Session } from "../session";

export async function listMyReports(session: Session): Promise<MedicalReport[]> {
  return apiFetch<MedicalReport[]>("/reports/me", { token: session.accessToken });
}

/** Not under /doctors/: the gateway sends those to doctor-availability-service. */
export async function listDoctorReports(session: Session, doctorId: string): Promise<MedicalReport[]> {
  return apiFetch<MedicalReport[]>(`/reports?doctorId=${doctorId}`, { token: session.accessToken });
}

export async function getReport(session: Session, id: string): Promise<MedicalReport | null> {
  try {
    return await apiFetch<MedicalReport>(`/reports/${id}`, { token: session.accessToken });
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return null;
    throw e;
  }
}

/** 409 REPORT_EXISTS (already written) or NOT_COMPLETED (complete the visit first). */
export async function createReport(session: Session, draft: ReportDraft): Promise<MedicalReport> {
  return apiFetch<MedicalReport>("/reports", { method: "POST", body: draft, token: session.accessToken });
}
