import { useMemo, useState, type KeyboardEvent } from 'react'
import { Link } from 'react-router-dom'
import { X } from 'lucide-react'
import { t } from '../i18n'
import type { Medication, SymptomData } from '../lib/api'
import { capitalise, matchesEffect } from '../lib/care'
import { firstName, useMedications, useSession, useSideEffects, useTimeline } from '../lib/session'
import { parseStamp, whenLabel } from '../lib/time'
import { Avatar, ErrorNotice, Loading, useIsPhone } from '../components/ui'

const W = 880
const H = 660
const CX = W / 2
const CY = H / 2

const textW = (s: string, px = 15) => s.length * px * 0.55 + 26

interface EffectNode {
  name: string
  meds: string[]
  logs: SymptomData[]
  x: number
  y: number
}

interface MedNode {
  med: Medication
  name: string
  x: number
  y: number
}

type Selection = { kind: 'med' | 'effect'; name: string } | null

/** Lets an SVG group act as a button for mouse, touch and keyboard. */
function pressable(onPress: () => void) {
  return {
    role: 'button',
    tabIndex: 0,
    onClick: onPress,
    onKeyDown: (e: KeyboardEvent) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault()
        onPress()
      }
    },
    style: { cursor: 'pointer' },
  } as const
}

export function CareGraph() {
  const { patient, patientId } = useSession()
  const meds = useMedications(patientId)
  const effects = useSideEffects(meds.data)
  const timeline = useTimeline(patientId, 30)
  const phone = useIsPhone()
  const name = firstName(patient)
  const [selected, setSelected] = useState<Selection>(null)
  const [hovered, setHovered] = useState<Selection>(null)
  const [onlyLogged, setOnlyLogged] = useState(false)

  const symptoms = useMemo(
    () => (timeline.data ?? []).flatMap((i) => (i.type === 'symptom' ? [i.data] : [])),
    [timeline.data],
  )

  const graph = useMemo(() => {
    const list = meds.data ?? []
    const n = Math.max(list.length, 1)
    const medNodes: (MedNode & { a: number })[] = list.map((m, i) => {
      const a = -Math.PI / 2 + (i * 2 * Math.PI) / n
      return { med: m, name: m.name, a, x: CX + Math.cos(a) * 165, y: CY + Math.sin(a) * 135 }
    })
    const byEffect = new Map<string, string[]>()
    for (const m of list) for (const e of effects[m.name] ?? []) byEffect.set(e, [...(byEffect.get(e) ?? []), m.name])

    const raw = [...byEffect.entries()]
      .map(([e, ms]) => {
        const angles = ms.map((mn) => medNodes.find((x) => x.name === mn)!.a)
        const sx = angles.reduce((s, a) => s + Math.cos(a), 0)
        const sy = angles.reduce((s, a) => s + Math.sin(a), 0)
        const logs = symptoms
          .filter((s) => matchesEffect(s.name, e))
          .sort((p, q) => q.timestamp.localeCompare(p.timestamp))
        return { name: e, meds: ms, a: Math.atan2(sy, sx), logs }
      })
      .filter((r) => !onlyLogged || r.logs.length > 0)
    raw.sort((p, q) => p.a - q.a)
    const count = raw.length || 1
    const nodes: EffectNode[] = raw.map((r, i) => {
      // blend each effect's natural angle with even spacing so labels do not collide
      const even = -Math.PI + (i + 0.5) * ((2 * Math.PI) / count)
      const a = r.a * 0.35 + even * 0.65
      return { name: r.name, meds: r.meds, logs: r.logs, x: CX + Math.cos(a) * 345, y: CY + Math.sin(a) * 270 }
    })
    return { medNodes, nodes }
  }, [meds.data, effects, symptoms, onlyLogged])

  // What is lit: the focused node and everything it connects to.
  const focus = hovered ?? selected
  const lit = useMemo(() => {
    if (!focus) return null
    const set = new Set<string>([`${focus.kind}:${focus.name}`])
    if (focus.kind === 'med') {
      for (const e of graph.nodes) if (e.meds.includes(focus.name)) set.add(`effect:${e.name}`)
    } else {
      const e = graph.nodes.find((x) => x.name === focus.name)
      for (const m of e?.meds ?? []) set.add(`med:${m}`)
    }
    return set
  }, [focus, graph.nodes])
  const isLit = (kind: 'med' | 'effect', n: string) => !lit || lit.has(`${kind}:${n}`)
  const edgeLit = (med: string, effect: string) => !lit || (lit.has(`med:${med}`) && lit.has(`effect:${effect}`))

  const toggle = (s: NonNullable<Selection>) =>
    setSelected((cur) => (cur && cur.kind === s.kind && cur.name === s.name ? null : s))

  const matched = graph.nodes.filter((n) => n.logs.length > 0)

  return (
    <>
      <header className="page-head">
        <h1 className="h1">{t('graph.title')}</h1>
        <p className="lead">{t('graph.sub', { name })}</p>
      </header>
      {meds.error ? (
        <ErrorNotice error={meds.error} onRetry={() => void meds.refetch()} />
      ) : meds.isLoading ? (
        <Loading lines={2} />
      ) : !meds.data?.length ? (
        <div className="empty">
          <span>{t('graph.empty')}</span>
          <Link to="/medicines" className="btn">
            {t('today.doses.add')}
          </Link>
        </div>
      ) : (
        <div className="graph-wrap">
          <div>
            <div className="toolbar" style={{ marginBottom: 12 }}>
              <div className="segmented" role="group" aria-label={t('graph.filter')}>
                <button aria-pressed={!onlyLogged} onClick={() => setOnlyLogged(false)}>
                  {t('graph.filter.all')}
                </button>
                <button aria-pressed={onlyLogged} onClick={() => setOnlyLogged(true)}>
                  {t('graph.filter.logged')}
                </button>
              </div>
              <span className="meta">{t('graph.hint')}</span>
            </div>
            {phone ? (
              <div style={{ display: 'grid', gap: 12 }}>
                {graph.medNodes.map((m) => (
                  <div key={m.name} className="panel" style={{ display: 'grid', gap: 10 }}>
                    <button
                      className="chip chip--plain graph-med-chip"
                      aria-pressed={selected?.kind === 'med' && selected.name === m.name}
                      onClick={() => toggle({ kind: 'med', name: m.name })}
                    >
                      {m.name} <span className="muted">{m.med.dosage}</span>
                    </button>
                    <div className="effects">
                      {graph.nodes
                        .filter((e) => e.meds.includes(m.name))
                        .map((e) => (
                          <button
                            key={e.name}
                            className={`chip${e.logs.length ? ' chip--attention' : ' chip--plain'}`}
                            aria-pressed={selected?.kind === 'effect' && selected.name === e.name}
                            onClick={() => toggle({ kind: 'effect', name: e.name })}
                          >
                            {e.name}
                            {e.logs.length > 0 && ` · ${e.logs.length}×`}
                          </button>
                        ))}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <figure className="graph" style={{ margin: 0 }}>
                <svg viewBox={`0 0 ${W} ${H}`} role="group" aria-label={t('graph.sub', { name })}>
                  <rect width={W} height={H} fill="transparent" onClick={() => setSelected(null)} />
                  {graph.nodes.flatMap((e) =>
                    e.meds.map((mn) => {
                      const m = graph.medNodes.find((x) => x.name === mn)!
                      const on = edgeLit(mn, e.name)
                      return (
                        <line
                          key={e.name + mn}
                          className="g-fade"
                          x1={m.x}
                          y1={m.y}
                          x2={e.x}
                          y2={e.y}
                          stroke={e.logs.length ? '#FF8A5B' : '#CFC7BF'}
                          strokeWidth={e.logs.length ? 2.5 : 1.5}
                          opacity={on ? 1 : 0.12}
                        />
                      )
                    }),
                  )}
                  {graph.medNodes.map((m) => (
                    <line
                      key={'p' + m.name}
                      className="g-fade"
                      x1={CX}
                      y1={CY}
                      x2={m.x}
                      y2={m.y}
                      stroke="#1D2430"
                      strokeWidth={2}
                      opacity={isLit('med', m.name) ? 1 : 0.15}
                    />
                  ))}
                  <g {...pressable(() => setSelected(null))} aria-label={t('graph.clear')}>
                    <circle cx={CX} cy={CY} r={44} fill="#1D2430" />
                    <text x={CX} y={CY + 6} textAnchor="middle" fill="#fff" fontSize={18} fontWeight={720}>
                      {name}
                    </text>
                  </g>
                  {graph.medNodes.map((m) => {
                    const w = textW(m.name, 16)
                    const sel = selected?.kind === 'med' && selected.name === m.name
                    return (
                      <g
                        key={m.name}
                        className="g-node g-fade"
                        opacity={isLit('med', m.name) ? 1 : 0.25}
                        {...pressable(() => toggle({ kind: 'med', name: m.name }))}
                        aria-pressed={sel}
                        aria-label={`${m.name} ${m.med.dosage ?? ''}`}
                        onMouseEnter={() => setHovered({ kind: 'med', name: m.name })}
                        onMouseLeave={() => setHovered(null)}
                        onFocus={() => setHovered({ kind: 'med', name: m.name })}
                        onBlur={() => setHovered(null)}
                      >
                        {sel && <rect x={m.x - w / 2 - 5} y={m.y - 23} width={w + 10} height={46} rx={23} fill="none" stroke="#1D2430" strokeWidth={2} />}
                        <rect x={m.x - w / 2} y={m.y - 18} width={w} height={36} rx={18} fill="#1D2430" />
                        <text x={m.x} y={m.y + 5} textAnchor="middle" fill="#fff" fontSize={16} fontWeight={680}>
                          {m.name}
                        </text>
                      </g>
                    )
                  })}
                  {graph.nodes.map((e) => {
                    const label = e.logs.length ? `${e.name} · ${e.logs.length}×` : e.name
                    const w = textW(label)
                    const logged = e.logs.length > 0
                    const sel = selected?.kind === 'effect' && selected.name === e.name
                    return (
                      <g
                        key={e.name}
                        className="g-node g-fade"
                        opacity={isLit('effect', e.name) ? 1 : 0.25}
                        {...pressable(() => toggle({ kind: 'effect', name: e.name }))}
                        aria-pressed={sel}
                        aria-label={logged ? t('graph.node.logged', { name: e.name, count: e.logs.length }) : e.name}
                        onMouseEnter={() => setHovered({ kind: 'effect', name: e.name })}
                        onMouseLeave={() => setHovered(null)}
                        onFocus={() => setHovered({ kind: 'effect', name: e.name })}
                        onBlur={() => setHovered(null)}
                      >
                        {sel && (
                          <rect x={e.x - w / 2 - 5} y={e.y - 21} width={w + 10} height={42} rx={21} fill="none" stroke={logged ? '#A3401A' : '#1D2430'} strokeWidth={2} />
                        )}
                        <rect
                          x={e.x - w / 2}
                          y={e.y - 16}
                          width={w}
                          height={32}
                          rx={16}
                          fill={logged ? '#FFF1EA' : '#FFFFFF'}
                          stroke={logged ? '#FF8A5B' : '#CFC7BF'}
                          strokeWidth={logged ? 2 : 1.25}
                        />
                        <text x={e.x} y={e.y + 5} textAnchor="middle" fill={logged ? '#A3401A' : '#48505C'} fontSize={15} fontWeight={logged ? 700 : 560}>
                          {label}
                        </text>
                      </g>
                    )
                  })}
                </svg>
              </figure>
            )}
            <div className="legend" aria-hidden="true">
              <span>
                <i style={{ background: 'var(--ink)' }} />
                {t('graph.legend.med')}
              </span>
              <span>
                <i style={{ background: '#fff', border: '1.5px solid var(--line-strong)' }} />
                {t('graph.legend.effect')}
              </span>
              <span>
                <i style={{ background: 'var(--apricot-wash)', border: '2px solid var(--apricot)' }} />
                {t('graph.legend.logged')}
              </span>
            </div>
          </div>

          <aside className="panel graph-detail" aria-live="polite">
            {selected?.kind === 'med' ? (
              <MedDetail
                node={graph.medNodes.find((m) => m.name === selected.name)}
                effects={graph.nodes.filter((e) => e.meds.includes(selected.name))}
                onPick={(n) => setSelected({ kind: 'effect', name: n })}
                onClose={() => setSelected(null)}
              />
            ) : selected?.kind === 'effect' ? (
              <EffectDetail
                node={graph.nodes.find((e) => e.name === selected.name)}
                patientName={name}
                onPick={(n) => setSelected({ kind: 'med', name: n })}
                onClose={() => setSelected(null)}
              />
            ) : (
              <>
                <h2 className="h2">{t('graph.matches')}</h2>
                {matched.length === 0 ? (
                  <p className="muted">{t('graph.matches.none')}</p>
                ) : (
                  <ul className="list">
                    {matched.map((e) => (
                      <li key={e.name}>
                        <button className="graph-row" onClick={() => setSelected({ kind: 'effect', name: e.name })}>
                          <b>
                            {capitalise(e.name)} · {e.logs.length}×
                          </b>
                          <span className="muted">{e.meds.map((m) => t('why.sideEffect', { med: m })).join(' · ')}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
                <p className="meta">{t('graph.pick')}</p>
              </>
            )}
            <p className="meta">{t('graph.source')}</p>
          </aside>
        </div>
      )}
    </>
  )
}

function DetailHead({ title, sub, onClose }: { title: string; sub?: string; onClose: () => void }) {
  return (
    <div className="section-head" style={{ alignItems: 'flex-start', margin: 0 }}>
      <div style={{ display: 'grid', gap: 2 }}>
        <h2 className="h2">{title}</h2>
        {sub && <span className="muted">{sub}</span>}
      </div>
      <button className="btn btn--ghost btn--icon" onClick={onClose} aria-label={t('graph.clear')}>
        <X size={20} aria-hidden="true" />
      </button>
    </div>
  )
}

function MedDetail({
  node,
  effects,
  onPick,
  onClose,
}: {
  node?: MedNode
  effects: EffectNode[]
  onPick: (effect: string) => void
  onClose: () => void
}) {
  if (!node) return null
  const m = node.med
  return (
    <>
      <DetailHead title={m.name} sub={[m.dosage, m.time_schedule?.join(', ')].filter(Boolean).join(' · ')} onClose={onClose} />
      {(m.purpose || m.prescribing_doctor) && (
        <dl className="kv">
          {m.purpose && (
            <>
              <dt>{t('meds.purpose')}</dt>
              <dd>{m.purpose}</dd>
            </>
          )}
          {m.prescribing_doctor && (
            <>
              <dt>{t('meds.doctor')}</dt>
              <dd>{m.prescribing_doctor}</dd>
            </>
          )}
        </dl>
      )}
      <span className="meta">{t('meds.sideEffects')}</span>
      {effects.length === 0 ? (
        <p className="muted">{t('meds.sideEffects.none')}</p>
      ) : (
        <ul className="list">
          {effects.map((e) => (
            <li key={e.name}>
              <button className="graph-row" onClick={() => onPick(e.name)}>
                <b>{e.name}</b>
                <span className={e.logs.length ? '' : 'muted'} style={e.logs.length ? { color: 'var(--apricot-ink)', fontWeight: 650 } : undefined}>
                  {e.logs.length
                    ? t('graph.loggedTimes', { count: e.logs.length, when: whenLabel(parseStamp(e.logs[0].timestamp)) })
                    : t('graph.notLogged')}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </>
  )
}

function EffectDetail({
  node,
  patientName,
  onPick,
  onClose,
}: {
  node?: EffectNode
  patientName: string
  onPick: (med: string) => void
  onClose: () => void
}) {
  if (!node) return null
  return (
    <>
      <DetailHead
        title={capitalise(node.name)}
        sub={node.logs.length ? t('graph.loggedCount', { count: node.logs.length }) : t('graph.notLogged')}
        onClose={onClose}
      />
      <span className="meta">{t('graph.listedFor')}</span>
      <div className="effects">
        {node.meds.map((m) => (
          <button key={m} className="chip chip--plain" onClick={() => onPick(m)}>
            {m}
          </button>
        ))}
      </div>
      {node.logs.length > 0 && (
        <>
          <span className="meta">{t('graph.when')}</span>
          <ul className="list">
            {node.logs.slice(0, 8).map((s) => (
              <li key={s.timestamp + s.name} style={{ alignItems: 'flex-start', padding: '10px 0', justifyContent: 'flex-start' }}>
                <Avatar name={s.logged_by ?? ''} size="sm" />
                <span style={{ display: 'grid', gap: 2 }}>
                  <b>
                    {whenLabel(parseStamp(s.timestamp))}
                    {s.severity && <span className="muted" style={{ fontWeight: 500 }}> · {s.severity}</span>}
                  </b>
                  {s.description && <span className="muted">{s.description}</span>}
                </span>
              </li>
            ))}
          </ul>
          <p className="muted">{t('why.sideEffect.long', { symptom: capitalise(node.name), med: node.meds.join(', '), name: patientName })}</p>
          <Link to="/report" className="btn">
            {t('attention.addToReport')}
          </Link>
        </>
      )}
    </>
  )
}
