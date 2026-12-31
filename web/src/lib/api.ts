// Thin client for the FastAPI backend. Every call goes through `request` so
// errors carry the server's message and the UI can say what went wrong.

export const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8010').replace(/\/$/, '')
export const WS_BASE = API_BASE.replace(/^http/, 'ws')

export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(API_BASE + path, init)
  } catch {
    throw new ApiError('offline', 0)
  }
  if (!res.ok) {
    let detail = res.statusText
    try {
      const body = await res.json()
      detail = typeof body.detail === 'string' ? body.detail : detail
    } catch {
      /* not JSON */
    }
    throw new ApiError(detail, res.status)
  }
  return res.json() as Promise<T>
}

const json = (body: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

const q = (params: Record<string, string | number | undefined>) => {
  const s = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== '') s.set(k, String(v))
  return s.toString()
}

// ---------- types (as the backend returns them) ----------

export interface Condition {
  name: string
  description?: string
  icd10_code?: string
}

export interface Patient {
  id: string
  name: string
  age: number
  gender: string
  emergency_contact?: string
  care_circle?: string[]
  created_at?: string
  conditions?: Condition[]
  timezone?: string
  usual_times?: string[]
}

export interface Medication {
  name: string
  dosage?: string
  frequency?: string
  purpose?: string
  generic_name?: string
  route?: string
  time_schedule?: string[]
  start_date?: string
  prescribing_doctor?: string
  /** "Dolo 650 (paracetamol)" and "every day at 08:00", written by the backend */
  label?: string
  schedule_text?: string
  brand?: string
  ingredient?: string
  list_code?: string
  repeat?: 'daily' | 'weekdays' | 'as_needed'
  weekdays?: number[]
  end_date?: string
  food?: 'before' | 'after' | 'with' | ''
  confirm?: 'yes' | 'pending' | 'disputed' | 'change_pending' | 'change_disputed'
  confirm_note?: string
  pending?: string
}

export type MedicationInput = Omit<Partial<Medication>, 'label' | 'schedule_text' | 'confirm' | 'confirm_note' | 'pending'> & {
  strength?: string
  logged_by?: string
}

export interface ContactPerson {
  name: string
  is_patient: boolean
  state: 'none' | 'invited' | 'pending' | 'active' | 'stopped' | 'blocked'
  updates: 'summary' | 'hour' | 'none'
  off: boolean
}

export interface ContactsInfo {
  enabled: boolean
  reminders_to: string
  people: ContactPerson[]
}

export interface ListedMedicine {
  code: string
  brand: string
  ingredient: string
  strength: string
  form: string
}

export type DoseStatus = 'waiting' | 'taken' | 'not_sure' | 'skipped' | 'no_reply' | 'not_asked'
export type DoseAnswer = 'taken' | 'skipped' | 'not_sure' | 'waiting'

/** One scheduled dose on one day, and what a person has said about it. */
export interface DoseRecord {
  id: string
  medicine: string
  label: string
  dosage?: string
  date: string
  time: string
  due: string
  status: DoseStatus
  by?: string
  answered_at?: string
}

export interface SymptomData {
  name: string
  severity?: string
  duration?: string
  description?: string
  context?: string
  logged_by?: string
  timestamp: string
}

export interface EventData {
  type: string
  description?: string
  alert_level?: string
  logged_by?: string
  metadata?: string
  timestamp: string
}

export type TimelineItem =
  | { type: 'symptom'; timestamp: string; data: SymptomData }
  | { type: 'event'; timestamp: string; data: EventData }

export interface Interaction {
  medications?: string[]
  interaction?: string
  description?: string
  severity?: string
}

/** What the AI saw on a photo. A draft: nothing is saved until a person confirms each line. */
export interface PrescriptionDraft {
  doctor: string
  date: string
  medicines: { name: string; strength: string; timing: string; unclear: boolean }[]
}

export interface PrescriptionLine {
  name: string
  written: string
  dosage: string
  timing: string
  ingredient: string
  list_code: string
  confirmed?: boolean
}

export interface Prescription {
  id: string
  doctor: string
  date: string
  photo: string
  confirmed_by: string
  medicines: PrescriptionLine[]
}

export interface DoctorQuestion {
  id: string
  kind: string
  title: string
  question: string
  chain: string[]
  state: 'open' | 'hidden' | 'answered'
  note: string
}

export interface DoctorPage {
  questions: DoctorQuestion[]
  prescriptions: number
  nothing: string
  reported: { name: string; times: number }[]
  since: string
  side_effects_note: string
}

export interface ReportData {
  patient: Patient
  medications: Medication[]
  symptoms: SymptomData[]
  ai_summary: string
}

// ---------- calls ----------

export const api = {
  patients: () => request<{ patients: Patient[] }>('/api/patients').then((r) => r.patients),
  patient: (id: string) => request<Patient>(`/api/patient/${encodeURIComponent(id)}`),
  createPatient: (p: Patient) => request<Patient>('/api/patient', json(p)),
  updatePatient: (id: string, changes: Partial<Patient>) =>
    request<{ patient: Patient }>(`/api/patient/${encodeURIComponent(id)}`, { ...json(changes), method: 'PUT' }).then((r) => r.patient),

  medications: (id: string) =>
    request<{ medications: Medication[] }>(`/api/patient/${encodeURIComponent(id)}/medications`).then(
      (r) => r.medications,
    ),
  addMedication: (id: string, med: MedicationInput) =>
    request(`/api/patient/${encodeURIComponent(id)}/medications`, json(med)),
  updateMedication: (id: string, name: string, changes: MedicationInput) =>
    request(`/api/patient/${encodeURIComponent(id)}/medications/${encodeURIComponent(name)}`, { ...json(changes), method: 'PUT' }),
  logAsNeeded: (id: string, name: string, loggedBy: string) =>
    request(`/api/patient/${encodeURIComponent(id)}/medications/${encodeURIComponent(name)}/taken?` + q({ logged_by: loggedBy }), {
      method: 'POST',
    }),
  searchMedicines: (text: string) =>
    request<{ available: boolean; results: ListedMedicine[] }>('/api/medicine-list/search?' + q({ q: text })),
  removeMedication: (id: string, name: string) =>
    request(`/api/patient/${encodeURIComponent(id)}/medications/${encodeURIComponent(name)}`, {
      method: 'DELETE',
    }),
  doses: (id: string, from?: string, to?: string) =>
    request<{ today: string; doses: DoseRecord[] }>(
      `/api/patient/${encodeURIComponent(id)}/doses?` + q({ date_from: from, date_to: to }),
    ).then((r) => r.doses),
  answerDose: (id: string, doseId: string, status: DoseAnswer, loggedBy: string) =>
    request(`/api/patient/${encodeURIComponent(id)}/doses`, {
      ...json({ dose_id: doseId, status, logged_by: loggedBy }),
      method: 'PUT',
    }),
  sideEffects: (name: string) =>
    request<{ side_effects: string[] }>(`/api/medication/${encodeURIComponent(name)}/side-effects`).then(
      (r) => r.side_effects ?? [],
    ),
  interaction: (a: string, b: string) => request<Interaction>(`/api/medication/interactions?` + q({ med1: a, med2: b })),

  contacts: (id: string) => request<ContactsInfo>(`/api/patient/${encodeURIComponent(id)}/contacts`),
  contactLink: (id: string, name: string) =>
    request<{ link: string; expires: string }>(`/api/patient/${encodeURIComponent(id)}/contacts/link`, json({ name })),
  setRemindersTo: (id: string, name: string) =>
    request<ContactsInfo>(`/api/patient/${encodeURIComponent(id)}/contacts/reminders`, { ...json({ name }), method: 'PUT' }),
  disconnectContact: (id: string, name: string) =>
    request<ContactsInfo>(`/api/patient/${encodeURIComponent(id)}/contacts/disconnect`, json({ name })),

  addCondition: (id: string, name: string) =>
    request(`/api/patient/${encodeURIComponent(id)}/conditions`, json({ name })),
  removeCondition: (id: string, name: string) =>
    request(`/api/patient/${encodeURIComponent(id)}/conditions/${encodeURIComponent(name)}`, { method: 'DELETE' }),

  timeline: (id: string, days: number) =>
    request<{ timeline: TimelineItem[] }>(`/api/patient/${encodeURIComponent(id)}/timeline?` + q({ days })).then(
      (r) => r.timeline,
    ),

  draftPrescription: (file: File) => {
    const body = new FormData()
    body.append('file', file)
    return request<PrescriptionDraft>('/api/prescriptions/read', { method: 'POST', body })
  },
  prescriptions: (id: string) =>
    request<{ prescriptions: Prescription[] }>(`/api/patient/${encodeURIComponent(id)}/prescriptions`).then((r) => r.prescriptions),
  savePrescription: (id: string, rx: { doctor: string; date: string; logged_by: string; medicines: PrescriptionLine[] }, photo?: File) => {
    const body = new FormData()
    body.append('prescription', JSON.stringify(rx))
    if (photo) body.append('photo', photo)
    return request(`/api/patient/${encodeURIComponent(id)}/prescriptions`, { method: 'POST', body })
  },
  removePrescription: (id: string, rx: string) =>
    request(`/api/patient/${encodeURIComponent(id)}/prescriptions/${encodeURIComponent(rx)}`, { method: 'DELETE' }),
  prescriptionPhoto: (id: string, rx: string) =>
    `${API_BASE}/api/patient/${encodeURIComponent(id)}/prescriptions/${encodeURIComponent(rx)}/photo`,
  doctorQuestions: (id: string) => request<DoctorPage>(`/api/patient/${encodeURIComponent(id)}/doctor-questions`),
  setDoctorQuestion: (id: string, question: string, state: DoctorQuestion['state'], note: string, loggedBy: string) =>
    request<DoctorPage>(`/api/patient/${encodeURIComponent(id)}/doctor-questions/${encodeURIComponent(question)}`, {
      ...json({ state, note, logged_by: loggedBy }),
      method: 'PUT',
    }),

  report: (id: string, start: string, end: string) =>
    request<ReportData>('/api/report/generate?' + q({ patient_id: id, start_date: start, end_date: end, format: 'json' }), {
      method: 'POST',
    }),
  reportPdf: async (id: string, start: string, end: string) => {
    let res: Response
    try {
      res = await fetch(
        API_BASE + '/api/report/generate?' + q({ patient_id: id, start_date: start, end_date: end, format: 'pdf' }),
        { method: 'POST' },
      )
    } catch {
      throw new ApiError('offline', 0)
    }
    if (!res.ok) throw new ApiError(res.statusText, res.status)
    return res.blob()
  },
}
