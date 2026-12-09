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
  /** Page size (1-200, the service's default is 100) and how many results to skip. */
  limit?: number;
  offset?: number;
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

// ---------- User & Authentication Service (user-auth-service) ----------

export type AccountStatus = "ACTIVE" | "DEACTIVATED" | "PENDING";

/** A user account as user-auth-service stores it (its UserProfileResponse). */
export interface UserAccount {
  id: string;
  email: string;
  firstName: string;
  lastName: string;
  phone: string | null;
  /** ISO date, "1990-05-17". */
  dateOfBirth: string | null;
  role: Role;
  status: AccountStatus;
  /** Optimistic lock: send it back with a change, a stale value gives 409 VERSION_CONFLICT. */
  version: number;
  createdAt: string;
  updatedAt: string;
}

export interface UserPage {
  items: UserAccount[];
  page: number;
  limit: number;
  total: number;
  totalPages: number;
}

export interface UserSearch {
  /** Matches email, first name or last name. */
  q?: string;
  role?: Role;
  status?: AccountStatus;
  page?: number;
  limit?: number;
}

/** The fields a user may change on their own profile (the email cannot change). */
export interface ProfileInput {
  firstName: string;
  lastName: string;
  phone: string | null;
  dateOfBirth: string | null;
}

/** An account an administrator creates; the person gets an email to set their password. */
export interface NewAccount {
  email: string;
  firstName: string;
  lastName: string;
  role: Role;
  phone: string | null;
  dateOfBirth: string | null;
}

export type AssignmentKind = "DOCTOR" | "FACILITY";

/** A doctor or facility (ids owned by doctor-availability-service) a staff member works for. */
export interface AssignmentTarget {
  kind: AssignmentKind;
  id: string;
}

export interface StaffAssignments {
  staffUserId: string;
  targets: AssignmentTarget[];
  /** 0 = never assigned. */
  version: number;
}

export interface AdminOverview {
  appointmentsToday: number;
  patientsWaiting: number;
  activeDoctors: number;
  cancellationsToday: number;
  averageWaitMinutes: number;
}
