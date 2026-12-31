import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useQueries, useQuery } from '@tanstack/react-query'
import { api, type Medication, type Patient } from './api'
import { setZone } from './time'

// Which patient is open, and who is logging on this device. Both live in
// localStorage: there is no login yet, so "logging as" is a per-device choice.

const PATIENT_KEY = 'hg.patient'
const asKey = (id: string) => `hg.as.${id}`

interface Session {
  patients: Patient[]
  patient?: Patient
  patientId?: string
  setPatientId: (id: string) => void
  loggingAs: string
  setLoggingAs: (name: string) => void
  isLoading: boolean
  error: unknown
  refetch: () => void
}

const Ctx = createContext<Session | null>(null)

export function SessionProvider({ children }: { children: ReactNode }) {
  const patientsQ = useQuery({ queryKey: ['patients'], queryFn: api.patients })
  const patients = useMemo(() => patientsQ.data ?? [], [patientsQ.data])
  const [patientId, setPid] = useState<string | undefined>(() => localStorage.getItem(PATIENT_KEY) ?? undefined)

  const effectiveId = patients.some((p) => p.id === patientId) ? patientId : patients[0]?.id
  const patient = patients.find((p) => p.id === effectiveId)

  setZone(patient?.timezone) // before any child reads a time

  const [asMap, setAsMap] = useState<Record<string, string>>({})
  const stored = effectiveId ? (asMap[effectiveId] ?? localStorage.getItem(asKey(effectiveId))) : null
  const loggingAs = stored ?? patient?.care_circle?.[0] ?? ''

  const setPatientId = useCallback((id: string) => {
    localStorage.setItem(PATIENT_KEY, id)
    setPid(id)
  }, [])

  const setLoggingAs = useCallback(
    (name: string) => {
      if (!effectiveId) return
      localStorage.setItem(asKey(effectiveId), name)
      setAsMap((m) => ({ ...m, [effectiveId]: name }))
    },
    [effectiveId],
  )

  useEffect(() => {
    if (patient) document.title = `${patient.name.split(' ')[0]} · Health Guardian`
  }, [patient])

  const value: Session = {
    patients,
    patient,
    patientId: effectiveId,
    setPatientId,
    loggingAs,
    setLoggingAs,
    isLoading: patientsQ.isLoading,
    error: patientsQ.error,
    refetch: () => void patientsQ.refetch(),
  }
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useSession() {
  const s = useContext(Ctx)
  if (!s) throw new Error('useSession outside SessionProvider')
  return s
}

export const firstName = (p?: Patient) => p?.name.split(' ')[0] ?? ''

// ---------- shared queries ----------

export function useMedications(id?: string) {
  return useQuery({ queryKey: ['meds', id], queryFn: () => api.medications(id!), enabled: !!id })
}

/** Dose records. Today's when no dates are given. */
export function useDoses(id: string | undefined, from?: string, to?: string) {
  return useQuery({
    queryKey: ['doses', id, from ?? 'today', to ?? ''],
    queryFn: () => api.doses(id!, from, to),
    enabled: !!id,
    refetchInterval: 30_000,
  })
}

export function useContacts(id: string | undefined) {
  return useQuery({ queryKey: ['contacts', id], queryFn: () => api.contacts(id!), enabled: !!id, refetchInterval: 15_000 })
}

/** The person who gets the reminders, once they have opened their link. */
export function useReminderPerson(id: string | undefined) {
  const { data } = useContacts(id)
  const person = data?.people.find((p) => p.name === data.reminders_to)
  return data?.enabled && person && person.state !== 'none' && person.state !== 'invited' ? person : undefined
}

export function useTimeline(id: string | undefined, days: number) {
  return useQuery({
    queryKey: ['timeline', id, days],
    queryFn: () => api.timeline(id!, days),
    enabled: !!id,
    refetchInterval: 60_000,
  })
}

/** medicine name -> its listed side effects */
export function useSideEffects(meds: Medication[] | undefined) {
  const results = useQueries({
    queries: (meds ?? []).map((m) => ({
      queryKey: ['effects', m.name],
      queryFn: () => api.sideEffects(m.name),
      staleTime: 60 * 60_000,
    })),
  })
  return useMemo(() => {
    const map: Record<string, string[]> = {}
    ;(meds ?? []).forEach((m, i) => {
      map[m.name] = results[i]?.data ?? []
    })
    return map
    // results identity changes every render; the data inside is what matters
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [meds, results.map((r) => r.dataUpdatedAt).join()])
}
