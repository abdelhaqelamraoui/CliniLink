/**
 * Demo data used while the frontend is not connected to the API Gateway.
 * Delete this file once every function in lib/api/ calls apiFetch().
 *
 * Times are clinic wall-clock times ("2026-12-03T10:30:00", no offset), see lib/format.ts.
 * Dates are relative to today, so the demo always shows "today's" queues.
 */
import type {
  Absence,
  AdminOverview,
  Appointment,
  Doctor,
  EntryStatus,
  Facility,
  MedicalReport,
  Resource,
  StaffMember,
  User,
  WorkingDay,
} from "./types";

// ---------- dates ----------

/** Today in the clinic's time zone, as YYYY-MM-DD. */
export function todayIso(): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Paris" }).format(new Date());
}

export function addDays(isoDate: string, days: number): string {
  const d = new Date(`${isoDate}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

/** Wall-clock date-time `days` from today at `time` ("HH:MM"). */
export function at(days: number, time: string): string {
  return `${addDays(todayIso(), days)}T${time}:00`;
}

export function plusMinutes(dateTime: string, minutes: number): string {
  const d = new Date(`${dateTime}Z`);
  d.setUTCMinutes(d.getUTCMinutes() + minutes);
  return d.toISOString().slice(0, 19);
}

// ---------- people and places ----------

export const users = {
  patient: { id: "00000000-0000-4000-8000-000000000001", role: "PATIENT", firstName: "Amine", lastName: "Rahmani", email: "amine.rahmani@example.com", phone: "+33 6 12 34 56 78" },
  doctor: { id: "00000000-0000-4000-8000-000000000002", role: "DOCTOR", firstName: "Sara", lastName: "Haddad", email: "sara.haddad@example.com" },
  staff: { id: "00000000-0000-4000-8000-000000000003", role: "STAFF", firstName: "Hugo", lastName: "Bernard", email: "hugo.bernard@example.com" },
  admin: { id: "00000000-0000-4000-8000-000000000004", role: "ADMIN", firstName: "Inès", lastName: "Fabre", email: "ines.fabre@example.com" },
} satisfies Record<string, User>;

export const facilities: Facility[] = [
  { id: "00000000-0000-4000-8000-004000000001", name: "Clinique Pau Centre", type: "CLINIC", city: "Pau", address: "12 rue Serviez, Pau" },
  { id: "00000000-0000-4000-8000-004000000002", name: "Hôpital de Bayonne", type: "HOSPITAL", city: "Bayonne", address: "13 avenue Interne Jacques Loëb, Bayonne" },
  { id: "00000000-0000-4000-8000-004000000003", name: "Centre Médical Tarbes", type: "CLINIC", city: "Tarbes", address: "4 place de Verdun, Tarbes" },
  { id: "00000000-0000-4000-8000-004000000004", name: "Laboratoire Pyrénées", type: "LAB", city: "Pau", address: "28 boulevard des Pyrénées, Pau" },
];

const facilityName = (id: string) => facilities.find((f) => f.id === id)?.name ?? "";

export const resources: Resource[] = [
  { id: "00000000-0000-4000-8000-003000000001", facilityId: "00000000-0000-4000-8000-004000000001", name: "Radiology room 1", type: "ROOM", status: "IN_USE" },
  { id: "00000000-0000-4000-8000-003000000002", facilityId: "00000000-0000-4000-8000-004000000001", name: "Ultrasound scanner", type: "EQUIPMENT", status: "MAINTENANCE" },
  { id: "00000000-0000-4000-8000-003000000003", facilityId: "00000000-0000-4000-8000-004000000002", name: "MRI scanner", type: "EQUIPMENT", status: "IN_USE" },
  { id: "00000000-0000-4000-8000-003000000004", facilityId: "00000000-0000-4000-8000-004000000004", name: "Blood test lab", type: "LAB", status: "AVAILABLE" },
  { id: "00000000-0000-4000-8000-003000000005", facilityId: "00000000-0000-4000-8000-004000000003", name: "Consultation room 3", type: "ROOM", status: "AVAILABLE" },
];

type DoctorSeed = Omit<Doctor, "facilityName" | "city" | "nextAvailable">;
const doctorSeeds: DoctorSeed[] = [
  { id: "00000000-0000-4000-8000-000000000002", firstName: "Sara", lastName: "Haddad", specialty: "cardiology", facilityId: "00000000-0000-4000-8000-004000000001", address: "12 rue Serviez, Pau", price: 50, rating: 4.8, ratingCount: 126, languages: ["fr", "en", "ar"], bio: "Cardiologist with 12 years of experience in heart rhythm disorders and prevention.", active: true },
  { id: "00000000-0000-4000-8000-002000000002", firstName: "Karim", lastName: "Benali", specialty: "general", facilityId: "00000000-0000-4000-8000-004000000001", address: "12 rue Serviez, Pau", price: 25, rating: 4.6, ratingCount: 210, languages: ["fr", "ar"], bio: "General practitioner for adults and families. Check-ups, vaccinations and chronic care.", active: true },
  { id: "00000000-0000-4000-8000-002000000003", firstName: "Claire", lastName: "Martin", specialty: "dermatology", facilityId: "00000000-0000-4000-8000-004000000002", address: "13 avenue Interne Jacques Loëb, Bayonne", price: 45, rating: 4.7, ratingCount: 88, languages: ["fr", "en"], bio: "Dermatologist: skin checks, acne, eczema and mole screening.", active: true },
  { id: "00000000-0000-4000-8000-002000000004", firstName: "Youssef", lastName: "El Idrissi", specialty: "pediatrics", facilityId: "00000000-0000-4000-8000-004000000001", address: "12 rue Serviez, Pau", price: 35, rating: 4.9, ratingCount: 154, languages: ["fr", "ar", "en"], bio: "Pediatrician for newborns to teenagers. Growth follow-up and vaccinations.", active: true },
  { id: "00000000-0000-4000-8000-002000000005", firstName: "Julien", lastName: "Moreau", specialty: "orthopedics", facilityId: "00000000-0000-4000-8000-004000000002", address: "13 avenue Interne Jacques Loëb, Bayonne", price: 55, rating: 4.4, ratingCount: 61, languages: ["fr"], bio: "Orthopedic surgeon specialised in knee and shoulder injuries.", active: true },
  { id: "00000000-0000-4000-8000-002000000006", firstName: "Leila", lastName: "Mansouri", specialty: "ophthalmology", facilityId: "00000000-0000-4000-8000-004000000003", address: "4 place de Verdun, Tarbes", price: 40, rating: 4.5, ratingCount: 73, languages: ["fr", "ar"], bio: "Ophthalmologist: vision tests, glasses prescriptions and glaucoma follow-up.", active: true },
  { id: "00000000-0000-4000-8000-002000000007", firstName: "Thomas", lastName: "Laurent", specialty: "neurology", facilityId: "00000000-0000-4000-8000-004000000001", address: "12 rue Serviez, Pau", price: 60, rating: 4.3, ratingCount: 39, languages: ["fr", "en"], bio: "Neurologist: headaches, sleep disorders and epilepsy.", active: true },
  { id: "00000000-0000-4000-8000-002000000008", firstName: "Nadia", lastName: "Cherkaoui", specialty: "gynecology", facilityId: "00000000-0000-4000-8000-004000000002", address: "13 avenue Interne Jacques Loëb, Bayonne", price: 45, rating: 4.8, ratingCount: 97, languages: ["fr", "ar", "en"], bio: "Gynecologist: pregnancy follow-up and women's health.", active: false },
];

export function doctors(): Doctor[] {
  return doctorSeeds.map((d, i) => ({
    ...d,
    facilityName: facilityName(d.facilityId),
    city: facilities.find((f) => f.id === d.facilityId)?.city ?? "",
    nextAvailable: d.active ? at(i % 3, ["14:00", "15:30", "09:00"][i % 3]) : null,
  }));
}

export const doctorName = (id: string) => {
  const d = doctorSeeds.find((x) => x.id === id);
  return d ? `Dr. ${d.firstName} ${d.lastName}` : "";
};

// ---------- availability ----------

export const workingHours: WorkingDay[] = [
  { weekday: 1, enabled: true, start: "09:00", end: "17:00" },
  { weekday: 2, enabled: true, start: "09:00", end: "17:00" },
  { weekday: 3, enabled: true, start: "09:00", end: "12:00" },
  { weekday: 4, enabled: true, start: "09:00", end: "17:00" },
  { weekday: 5, enabled: true, start: "09:00", end: "16:00" },
  { weekday: 6, enabled: false, start: "09:00", end: "12:00" },
  { weekday: 7, enabled: false, start: "09:00", end: "12:00" },
];

export const absences: Absence[] = [
  { id: "abs-1", from: addDays(todayIso(), 14), to: addDays(todayIso(), 18), reason: "Medical conference" },
];

/** Demo rules for booking outcomes (see appointments.bookAppointment). */
export const DEMO_TAKEN_TIME = "11:30"; // someone else books it first -> 409 SLOT_TAKEN
export const DEMO_TIMEOUT_TIME = "16:30"; // no answer -> outcome unknown, then found CONFIRMED

const SLOT_TIMES = ["09:00", "09:30", "10:00", "10:30", "11:00", "11:30", "14:00", "14:30", "15:00", "15:30", "16:00", "16:30"];

/** Free and booked slots of a doctor for the next `days` days (closed on Sundays). */
export function slotsFor(doctorId: string, days: number) {
  const seed = [...doctorId].reduce((n, c) => n + c.charCodeAt(0), 0);
  const result = [];
  for (let day = 1; day <= days; day++) {
    const date = addDays(todayIso(), day);
    if (new Date(`${date}T00:00:00Z`).getUTCDay() === 0) continue;
    for (const [i, time] of SLOT_TIMES.entries()) {
      const start = `${date}T${time}:00`;
      const booked = (seed + day * 7 + i * 3) % 5 === 0;
      const demo = time === DEMO_TAKEN_TIME || time === DEMO_TIMEOUT_TIME;
      result.push({ start, end: plusMinutes(start, 30), available: demo || !booked });
    }
  }
  return result;
}

// ---------- appointments ----------

const patientName = `${users.patient.firstName} ${users.patient.lastName}`;

export const appointments: Appointment[] = [
  { id: "a-0001", patientId: users.patient.id, patientName, doctorId: "00000000-0000-4000-8000-000000000002", doctorName: doctorName("00000000-0000-4000-8000-000000000002"), specialty: "cardiology", facilityName: "Clinique Pau Centre", start: at(0, "10:30"), end: at(0, "11:00"), status: "CONFIRMED", price: 50, reason: "Follow-up after ECG" },
  { id: "a-0002", patientId: users.patient.id, patientName, doctorId: "00000000-0000-4000-8000-002000000006", doctorName: doctorName("00000000-0000-4000-8000-002000000006"), specialty: "ophthalmology", facilityName: "Centre Médical Tarbes", start: at(3, "14:00"), end: at(3, "14:30"), status: "CONFIRMED", price: 40, reason: "Vision test" },
  { id: "a-0003", patientId: users.patient.id, patientName, doctorId: "00000000-0000-4000-8000-002000000002", doctorName: doctorName("00000000-0000-4000-8000-002000000002"), specialty: "general", facilityName: "Clinique Pau Centre", start: at(-10, "09:30"), end: at(-10, "10:00"), status: "COMPLETED", price: 25, rated: false, hasReport: true },
  { id: "a-0004", patientId: users.patient.id, patientName, doctorId: "00000000-0000-4000-8000-002000000003", doctorName: doctorName("00000000-0000-4000-8000-002000000003"), specialty: "dermatology", facilityName: "Hôpital de Bayonne", start: at(-32, "15:00"), end: at(-32, "15:30"), status: "COMPLETED", price: 45, rated: true, hasReport: true },
  { id: "a-0005", patientId: users.patient.id, patientName, doctorId: "00000000-0000-4000-8000-002000000004", doctorName: doctorName("00000000-0000-4000-8000-002000000004"), specialty: "pediatrics", facilityName: "Clinique Pau Centre", start: at(-5, "11:00"), end: at(-5, "11:30"), status: "CANCELLED", price: 35 },
];

/** Dr. Haddad's day (doctor portal). The same people appear in her queue below. */
const agendaSeed: [string, string, Appointment["status"], string][] = [
  ["09:00", "Lucas Petit", "COMPLETED", "Chest pain check"],
  ["09:30", "Fatima Zahra Alaoui", "CHECKED_IN", "Blood pressure follow-up"],
  ["10:00", "Emma Dubois", "CHECKED_IN", "ECG results"],
  ["10:15", "Mehdi Saidi", "CONFIRMED", "Palpitations"],
  ["10:30", patientName, "CONFIRMED", "Follow-up after ECG"],
  ["11:00", "Chloé Garcia", "CONFIRMED", "First consultation"],
  ["11:30", "Omar Touil", "CONFIRMED", "Holter results"],
  ["14:00", "Manon Leroy", "CONFIRMED", "Pre-surgery assessment"],
  ["14:30", "Rachid Amrani", "CANCELLED", "Follow-up"],
];

export const doctorAgenda: Appointment[] = agendaSeed.map(([time, name, status, reason], i) => ({
  id: name === patientName ? "a-0001" : `a-1${String(i).padStart(3, "0")}`,
  patientId: name === patientName ? users.patient.id : `p-1${String(i).padStart(3, "0")}`,
  patientName: name,
  doctorId: "00000000-0000-4000-8000-000000000002",
  doctorName: doctorName("00000000-0000-4000-8000-000000000002"),
  specialty: "cardiology",
  facilityName: "Clinique Pau Centre",
  start: at(0, time),
  end: plusMinutes(at(0, time), time.endsWith("15") ? 15 : 30),
  status,
  price: 50,
  reason,
  hasReport: status === "COMPLETED",
}));

// ---------- queues (same rules as queue-resource-service) ----------

export interface MockEntry {
  id: string;
  appointmentId: string;
  patientId: string;
  patientName: string;
  start: string; // "HH:MM"
  end: string | null;
  status: EntryStatus;
  checkedIn: boolean;
}

export interface MockQueue {
  id: string;
  type: "DOCTOR" | "RESOURCE";
  ownerId: string;
  facilityId: string;
  date: string;
  entries: MockEntry[];
}

const entry = (n: number, patientId: string, patientName: string, start: string, status: EntryStatus, checkedIn: boolean): MockEntry => ({
  id: `e-${n}`, appointmentId: `a-q${n}`, patientId, patientName, start, end: null, status, checkedIn,
});

/** Mutable on purpose: callNext / changeEntryStatus update it, like the database would. */
export const queues: MockQueue[] = [
  {
    id: "q-0001", type: "DOCTOR", ownerId: "00000000-0000-4000-8000-000000000002", facilityId: "00000000-0000-4000-8000-004000000001", date: todayIso(),
    entries: doctorAgenda
      .filter((a) => a.status !== "CANCELLED")
      .map((a, i) => ({
        id: `e-1${i}`, appointmentId: a.id, patientId: a.patientId, patientName: a.patientName,
        start: a.start.slice(11, 16), end: a.end.slice(11, 16),
        status: a.status === "COMPLETED" ? "DONE" : i === 1 ? "IN_CONSULTATION" : "WAITING",
        checkedIn: a.status === "CHECKED_IN" || a.status === "COMPLETED",
      })),
  },
  {
    id: "q-0002", type: "DOCTOR", ownerId: "00000000-0000-4000-8000-002000000002", facilityId: "00000000-0000-4000-8000-004000000001", date: todayIso(),
    entries: [
      entry(21, "00000000-0000-4000-8000-001000002001", "Nicolas Roux", "09:00", "CALLED", true),
      entry(22, "00000000-0000-4000-8000-001000002002", "Salma Bennani", "09:20", "WAITING", true),
      entry(23, "00000000-0000-4000-8000-001000002003", "Paul Fournier", "09:40", "WAITING", false),
    ],
  },
  {
    id: "q-0003", type: "DOCTOR", ownerId: "00000000-0000-4000-8000-002000000004", facilityId: "00000000-0000-4000-8000-004000000001", date: todayIso(),
    entries: [
      entry(31, "00000000-0000-4000-8000-001000003001", "Adam Chraibi", "10:00", "IN_CONSULTATION", true),
      entry(32, "00000000-0000-4000-8000-001000003002", "Léa Girard", "10:30", "WAITING", true),
    ],
  },
  {
    id: "q-0004", type: "RESOURCE", ownerId: "00000000-0000-4000-8000-003000000001", facilityId: "00000000-0000-4000-8000-004000000001", date: todayIso(),
    entries: [
      entry(41, "00000000-0000-4000-8000-001000004001", "Hamza Ouali", "09:30", "IN_CONSULTATION", true),
      entry(42, "00000000-0000-4000-8000-001000004002", "Camille Simon", "10:00", "WAITING", true),
      entry(43, "00000000-0000-4000-8000-001000004003", "Yasmine Kadiri", "10:30", "WAITING", false),
      entry(44, "00000000-0000-4000-8000-001000004004", "Louis Michel", "11:00", "WAITING", false),
    ],
  },
  {
    id: "q-0005", type: "RESOURCE", ownerId: "00000000-0000-4000-8000-003000000004", facilityId: "00000000-0000-4000-8000-004000000004", date: todayIso(),
    entries: [entry(51, "00000000-0000-4000-8000-001000005001", "Zineb Lahlou", "08:30", "WAITING", true)],
  },
];

// ---------- medical records ----------

export const reports: MedicalReport[] = [
  { id: "rep-0001", appointmentId: "a-0003", patientName, doctorName: doctorName("00000000-0000-4000-8000-002000000002"), specialty: "general", date: at(-10, "09:30"), diagnosis: "Seasonal flu, no complications.", prescription: "Paracetamol 1 g, up to 3 times a day for 5 days. Rest and fluids.", notes: "Come back if the fever lasts more than 4 days." },
  { id: "rep-0002", appointmentId: "a-0004", patientName, doctorName: doctorName("00000000-0000-4000-8000-002000000003"), specialty: "dermatology", date: at(-32, "15:00"), diagnosis: "Mild atopic eczema on both forearms.", prescription: "Emollient cream twice a day. Hydrocortisone 1% for flare-ups, 7 days maximum.", notes: "Avoid hot showers and scented soaps." },
  { id: "rep-0003", appointmentId: "a-1000", patientName: "Lucas Petit", doctorName: doctorName("00000000-0000-4000-8000-000000000002"), specialty: "cardiology", date: at(0, "09:00"), diagnosis: "Non-cardiac chest pain, normal ECG.", prescription: "None.", notes: "Musculoskeletal origin likely. Follow-up with the GP." },
];

// ---------- back-office ----------

export const staff: StaffMember[] = [
  { id: "00000000-0000-4000-8000-000000000003", firstName: "Hugo", lastName: "Bernard", email: "hugo.bernard@example.com", role: "STAFF", facilityName: "Clinique Pau Centre", active: true },
  { id: "00000000-0000-4000-8000-000000000004", firstName: "Inès", lastName: "Fabre", email: "ines.fabre@example.com", role: "ADMIN", facilityName: "Clinique Pau Centre", active: true },
  { id: "00000000-0000-4000-8000-004000000003", firstName: "Mounir", lastName: "Ziani", email: "mounir.ziani@example.com", role: "STAFF", facilityName: "Hôpital de Bayonne", active: true },
  { id: "00000000-0000-4000-8000-004000000004", firstName: "Sophie", lastName: "Lambert", email: "sophie.lambert@example.com", role: "STAFF", facilityName: "Centre Médical Tarbes", active: false },
  { id: "00000000-0000-4000-8000-004000000005", firstName: "Admin", lastName: "CliniLink", email: "root@example.com", role: "SUPER_ADMIN", facilityName: "—", active: true },
];

export const overview: AdminOverview = {
  appointmentsToday: 86,
  patientsWaiting: 14,
  activeDoctors: 7,
  cancellationsToday: 5,
  averageWaitMinutes: 18,
};
