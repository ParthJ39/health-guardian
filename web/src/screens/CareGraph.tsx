import { useMemo } from 'react'
import { Link } from 'react-router-dom'
import { t } from '../i18n'
import { capitalise, matchesEffect } from '../lib/care'
import { firstName, useMedications, useSession, useSideEffects, useTimeline } from '../lib/session'
import { ErrorNotice, Loading, useIsPhone } from '../components/ui'

const W = 880
const H = 660
const CX = W / 2
const CY = H / 2

const textW = (s: string, px = 15) => s.length * px * 0.55 + 26

interface EffectNode {
  name: string
  meds: string[]
  logged: boolean
  x: number
  y: number
}

export function CareGraph() {
  const { patient, patientId } = useSession()
  const meds = useMedications(patientId)
  const effects = useSideEffects(meds.data)
  const timeline = useTimeline(patientId, 30)
  const phone = useIsPhone()
  const name = firstName(patient)

  const symptoms = useMemo(() => {
    const s = new Set<string>()
    for (const i of timeline.data ?? []) if (i.type === 'symptom') s.add(i.data.name.toLowerCase())
    return [...s]
  }, [timeline.data])

  const graph = useMemo(() => {
    const list = meds.data ?? []
    const n = Math.max(list.length, 1)
    const medNodes = list.map((m, i) => {
      const a = -Math.PI / 2 + (i * 2 * Math.PI) / n
      return { name: m.name, dosage: m.dosage ?? '', a, x: CX + Math.cos(a) * 165, y: CY + Math.sin(a) * 135 }
    })
    const byEffect = new Map<string, string[]>()
    for (const m of list) for (const e of effects[m.name] ?? []) byEffect.set(e, [...(byEffect.get(e) ?? []), m.name])

    // Place each effect near the medicines that list it, spread around the outer ring.
    const raw = [...byEffect.entries()].map(([e, ms]) => {
      const angles = ms.map((mn) => medNodes.find((x) => x.name === mn)!.a)
      const sx = angles.reduce((s, a) => s + Math.cos(a), 0)
      const sy = angles.reduce((s, a) => s + Math.sin(a), 0)
      return { name: e, meds: ms, a: Math.atan2(sy, sx), logged: symptoms.some((s) => matchesEffect(s, e)) }
    })
    raw.sort((p, q) => p.a - q.a)
    const count = raw.length || 1
    const nodes: EffectNode[] = raw.map((r, i) => {
      // blend natural angle with even spacing so labels do not collide
      const even = -Math.PI + (i + 0.5) * ((2 * Math.PI) / count)
      const a = r.a * 0.35 + even * 0.65
      return { name: r.name, meds: r.meds, logged: r.logged, x: CX + Math.cos(a) * 345, y: CY + Math.sin(a) * 270 }
    })
    return { medNodes, nodes }
  }, [meds.data, effects, symptoms])

  const matched = graph.nodes.filter((n) => n.logged)
  const loading = meds.isLoading

  return (
    <>
      <header className="page-head">
        <h1 className="h1">{t('graph.title')}</h1>
        <p className="lead">{t('graph.sub', { name })}</p>
      </header>
      {meds.error ? (
        <ErrorNotice error={meds.error} onRetry={() => void meds.refetch()} />
      ) : loading ? (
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
            {phone ? (
              <div style={{ display: 'grid', gap: 12 }}>
                {graph.medNodes.map((m) => (
                  <div key={m.name} className="panel" style={{ display: 'grid', gap: 10 }}>
                    <b style={{ fontSize: 18 }}>
                      {m.name} <span className="muted" style={{ fontWeight: 500 }}>{m.dosage}</span>
                    </b>
                    <div className="effects">
                      {graph.nodes
                        .filter((e) => e.meds.includes(m.name))
                        .map((e) => (
                          <span key={e.name} className={`chip${e.logged ? ' chip--attention' : ' chip--plain'}`}>
                            {e.name}
                          </span>
                        ))}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <figure className="graph" style={{ margin: 0 }}>
                <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={t('graph.sub', { name })}>
                  {graph.nodes.flatMap((e) =>
                    e.meds.map((mn) => {
                      const m = graph.medNodes.find((x) => x.name === mn)!
                      return (
                        <line
                          key={e.name + mn}
                          x1={m.x}
                          y1={m.y}
                          x2={e.x}
                          y2={e.y}
                          stroke={e.logged ? '#FF8A5B' : '#D9D1C9'}
                          strokeWidth={e.logged ? 2.5 : 1.5}
                        />
                      )
                    }),
                  )}
                  {graph.medNodes.map((m) => (
                    <line key={'p' + m.name} x1={CX} y1={CY} x2={m.x} y2={m.y} stroke="#1D2430" strokeWidth={2} />
                  ))}
                  <g>
                    <circle cx={CX} cy={CY} r={44} fill="#1D2430" />
                    <text x={CX} y={CY + 6} textAnchor="middle" fill="#fff" fontSize={18} fontWeight={720}>
                      {name}
                    </text>
                  </g>
                  {graph.medNodes.map((m) => {
                    const w = textW(m.name, 16)
                    return (
                      <g key={m.name}>
                        <rect x={m.x - w / 2} y={m.y - 18} width={w} height={36} rx={18} fill="#1D2430" />
                        <text x={m.x} y={m.y + 5} textAnchor="middle" fill="#fff" fontSize={16} fontWeight={680}>
                          {m.name}
                        </text>
                      </g>
                    )
                  })}
                  {graph.nodes.map((e) => {
                    const w = textW(e.name)
                    return (
                      <g key={e.name}>
                        <rect
                          x={e.x - w / 2}
                          y={e.y - 16}
                          width={w}
                          height={32}
                          rx={16}
                          fill={e.logged ? '#FFF1EA' : '#FFFFFF'}
                          stroke={e.logged ? '#FF8A5B' : '#CFC7BF'}
                          strokeWidth={e.logged ? 2 : 1.25}
                        />
                        <text
                          x={e.x}
                          y={e.y + 5}
                          textAnchor="middle"
                          fill={e.logged ? '#A3401A' : '#48505C'}
                          fontSize={15}
                          fontWeight={e.logged ? 700 : 560}
                        >
                          {e.name}
                        </text>
                      </g>
                    )
                  })}
                </svg>
              </figure>
            )}
            <div className="legend" aria-hidden={!phone}>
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
          <aside className="panel" style={{ display: 'grid', gap: 12 }}>
            <h2 className="h2">{t('graph.matches')}</h2>
            {matched.length === 0 ? (
              <p className="muted">{t('graph.matches.none')}</p>
            ) : (
              <ul className="list">
                {matched.map((e) => (
                  <li key={e.name} style={{ display: 'grid', gap: 2, justifyContent: 'stretch', padding: '10px 0' }}>
                    <b>{capitalise(e.name)}</b>
                    <span className="muted">{e.meds.map((m) => t('why.sideEffect', { med: m })).join(' · ')}</span>
                  </li>
                ))}
              </ul>
            )}
            <p className="meta">{t('graph.source')}</p>
          </aside>
        </div>
      )}
    </>
  )
}
