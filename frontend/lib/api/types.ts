/**
 * Data shapes returned by the API Gateway. Field names follow the services' contracts
 * (e.g. queue-resource-service/contracts/openapi.yaml for the queue types).
 */

export type Role = "PATIENT" | "DOCTOR" | "STAFF" | "ADMIN" | "SUPER_ADMIN";

export interface User {
  id: string;
  role: Role;
  firstName: string;
  lastName: string;
  email: string;
  phone?: string;
}

// ---------- Doctor & Facility Service ----------

export type SpecialtyCode =
  | "general"
  | "cardiology"
  | "dermatology"
  | "pediatrics"
  | "orthopedics"
  | "ophthalmology"
  | "gynecology"
  | "neurology";

export interface Doctor {
  id: string;
  firstName: string;
  lastName: string;
  specialty: SpecialtyCode;
  facilityId: string;
  facilityName: string;
  city: string;
  address: string;
  /** Consultation price, in euros. */
  price: number;
  rating: number;
  ratingCount: number;
  languages: string[];
  bio: string;
  /** ISO date-time of the first free slot, if any. */
  nextAvailable: string | null;
  active: boolean;
}

export type FacilityType = "CLINIC" | "HOSPITAL" | "LAB";

export interface Facility {
  id: string;
  name: string;
  type: FacilityType;
  city: string;
  address: string;
}

export type ResourceType = "ROOM" | "EQUIPMENT" | "LAB";
export type ResourceStatus = "AVAILABLE" | "IN_USE" | "MAINTENANCE";

export interface Resource {
  id: string;
  facilityId: string;
  name: string;
  type: ResourceType;
  status: ResourceStatus;
}

export interface DoctorSearch {
  query?: string;
  specialty?: SpecialtyCode;
  city?: string;
  maxPrice?: number;
  minRating?: number;
}

// ---------- Availability (Doctor & Availability Service) ----------

export interface Slot {
  start: string; // ISO date-time
  end: string;
  available: boolean;
}

export interface WorkingDay {
  /** 1 = Monday ... 7 = Sunday (ISO). */
  weekday: number;
  enabled: boolean;
  start: string; // "09:00"
  end: string; // "17:00"
}

export interface Absence {
  id: string;
  from: string; // ISO date
  to: string;
  reason: string;
}

// ---------- Appointment Management Service ----------

export type AppointmentStatus =
  | "CONFIRMED" | "CHECKED_IN" | "COMPLETED" | "CANCELLED"
  | "AUTO_CANCELLED_LATE" | "CANCELLED_DOCTOR_ABSENT" | "NO_SHOW" | "EXPIRED";

export interface Appointment {
  id: string;
  patientId: string;
  patientName: string;
  doctorId: string;
  doctorName: string;
  specialty: SpecialtyCode;
  facilityId?: string;
  facilityName: string;
  start: string; // ISO date-time, clinic-local with offset ("2026-12-14T09:30:00+01:00")
  end: string;
  status: AppointmentStatus;
  price: number;
  currency?: string;
  reason?: string | null;
  cancellationReason?: string | null;
  version?: number;
  /** Patient already rated this (completed) visit. */
  rated?: boolean;
  /** Doctor already wrote the report. */
  hasReport?: boolean;
}

export interface BookingRequest {
  doctorId: string;
  start: string;
  reason?: string;
}

// ---------- Queue & Resource Management Service ----------

export type QueueType = "DOCTOR" | "RESOURCE";
export type EntryStatus = "WAITING" | "CALLED" | "IN_CONSULTATION" | "DONE" | "REMOVED";

export interface EntryView {
  entry_id: string;
  /** 0 = being served (CALLED / IN_CONSULTATION), 1 = next, ... */
  position: number;
  status: EntryStatus;
  scheduled_start: string; // "09:30:00"
  scheduled_end?: string | null;
  estimated_time: string; // ISO date-time
  checked_in: boolean;
  /** Only for the queue's doctor and staff. */
  appointment_id?: string;
  patient_id?: string;
  /** Only for patients: marks their own entry. */
  is_mine?: boolean;
  /** Not in the queue API: filled in by the frontend from the appointment, for staff screens. */
  patient_name?: string;
}

export interface QueueSnapshot {
  queue_id: string | null;
  type: QueueType;
  doctor_id?: string | null;
  resource_id?: string | null;
  facility_id?: string | null;
  date: string;
  waiting_count: number;
  current: EntryView[];
  waiting: EntryView[];
  updated_at: string;
}

export interface MyQueueEntry {
  queue_id: string;
  type: QueueType;
  doctor_id?: string | null;
  resource_id?: string | null;
  date: string;
  entry: EntryView;
}

// ---------- Medical Records Service ----------

export interface MedicalReport {
  id: string;
  appointmentId: string;
  patientId?: string;
  patientName: string;
  doctorId?: string;
  doctorName: string;
  specialty: SpecialtyCode;
  facilityName?: string;
  date: string; // visit date, YYYY-MM-DD
  createdAt?: string;
  diagnosis: string;
  prescription: string;
  notes: string;
}

export interface ReportDraft {
  appointmentId: string;
  diagnosis: string;
  prescription: string;
  notes: string;
}

// ---------- Feedback & Ratings Service ----------

export interface RatingInput {
  appointmentId: string;
  stars: number; // 1..5
  comment?: string;
}

export interface Rating {
  id: string;
  appointmentId: string;
  doctorId: string;
  stars: number;
  comment: string | null;
  visitDate: string;
  createdAt: string;
}

// ---------- Back-office ----------

export interface StaffMember {
  id: string;
  firstName: string;
  lastName: string;
  email: string;
  role: Role;
  facilityName: string;
  active: boolean;
}

export interface AdminOverview {
  appointmentsToday: number;
  patientsWaiting: number;
  activeDoctors: number;
  cancellationsToday: number;
  averageWaitMinutes: number;
}
