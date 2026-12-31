// Checks the plain rules behind the screens. Loads the TypeScript through Vite; no server is started.
// The browser is put in New York on purpose: every time must still be the patient's.
process.env.TZ = 'America/New_York'
import assert from 'node:assert/strict'
import { after, test } from 'node:test'
import { createServer } from 'vite'

const vite = await createServer({ server: { middlewareMode: true, ws: false }, appType: 'custom', logLevel: 'error', optimizeDeps: { noDiscovery: true } })
after(() => vite.close())
const time = await vite.ssrLoadModule('/src/lib/time.ts')
const care = await vite.ssrLoadModule('/src/lib/care.ts')

const at = (text) => time.onPatientClock(new Date(text))
const dose = (hhmm, status = 'waiting', more = {}) => ({
  id: `P|Metformin|2026-12-31|${hhmm}`, medicine: 'Metformin', label: 'Metformin', date: '2026-12-31', time: hhmm,
  due: `2026-12-31T${hhmm}:00+05:30`, status, ...more,
})

test('a saved time reads as the patient’s clock, whatever the browser’s zone', () => {
  const d = time.parseStamp('2026-12-31T08:05:00.000000000+05:30')
  assert.equal(time.dayKey(d), '2026-12-31')
  assert.equal(d.getHours(), 8)
  assert.equal(time.parseStamp('2026-12-31T20:30:00+00:00').getDate(), 1) // already New Year in India
})

test('today is the patient’s today', () => {
  const now = at('2027-01-01T01:00:00+05:30') // still 31 December in New York
  assert.deepEqual(care.buildSlots([dose('08:00')], now), [])
  assert.equal(care.buildSlots([dose('08:00', 'waiting', { date: '2027-01-01' })], now).length, 1)
})

test('slot states', () => {
  const now = at('2026-12-31T09:30:00+05:30')
  const state = (...doses) => care.buildSlots(doses, now).map((s) => s.state)
  assert.deepEqual(state(dose('08:00'), dose('10:00'), dose('20:00')), ['late', 'due', 'upcoming'])
  assert.deepEqual(state(dose('08:00', 'no_reply')), ['late'])
  assert.deepEqual(state(dose('08:00', 'not_asked')), ['late'])
  for (const s of ['taken', 'skipped', 'not_sure']) assert.deepEqual(state(dose('08:00', s)), ['done'])
})

const event = (type, stamp, metadata = {}) => ({ type: 'event', timestamp: stamp, data: { type, timestamp: stamp, logged_by: '', metadata: JSON.stringify(metadata) } })

test('no reply is never counted as skipped or missed', () => {
  const now = at('2026-12-31T22:00:00+05:30')
  const quiet = [1, 2, 3].map((d) => event('medication_no_reply', `2026-12-2${d + 5}T20:00:00+05:30`, { medication: 'Metformin', scheduled: '20:00' }))
  assert.equal(care.buildAttention({ slots: [], timeline: quiet, effects: {}, patientName: 'Robert', now }).length, 0)
  const said = quiet.map((e) => ({ ...e, data: { ...e.data, type: 'medication_skipped' } }))
  assert.equal(care.buildAttention({ slots: [], timeline: said, effects: {}, patientName: 'Robert', now })[0].id, 'missed-week')
})

test('doses nobody was asked about appear on past days only', () => {
  const list = care.notAskedEntries([dose('08:00', 'not_asked'), dose('08:00', 'not_asked', { date: '2027-01-01' })], '2027-01-01')
  assert.equal(list.length, 1)
  assert.match(list[0].text, /Nobody was asked about Metformin 08:00/)
})

test('the feed groups one person’s doses for one time', () => {
  const m = (med) => event('medication_taken', '2026-12-31T08:05:00+05:30', { medication: med, scheduled: '08:00', date: '2026-12-31' })
  assert.deepEqual(care.buildFeed([m('A'), m('B')]).map((e) => e.text), ['Marked 2 morning doses taken'])
})

test('schedules read the same as the backend’s', () => {
  assert.equal(care.describeSchedule({ time_schedule: ['20:00', '08:00'] }), 'every day at 08:00 and 20:00')
  assert.equal(care.describeSchedule({ time_schedule: ['08:00'], repeat: 'weekdays', weekdays: [3, 0] }), 'only on Monday and Thursday at 08:00')
  assert.equal(care.describeSchedule({ time_schedule: ['08:00'], end_date: '2027-01-05', food: 'after' }), 'every day at 08:00, until 5 January 2027, after food')
  assert.equal(care.describeSchedule({ repeat: 'as_needed' }), 'only when needed, no reminders')
})
