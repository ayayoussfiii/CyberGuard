import { useEffect, useState } from 'react'
import {
  PieChart,
  Pie,
  Cell,
  Tooltip,
  ResponsiveContainer,
} from 'recharts'

import { getDistribution } from '../services/api'

const COLORS = ['#4BD2D0', '#147C85', '#2E9FA6', '#85C9C8', '#B7D9D7']

export default function ThreatDistribution() {
  const [data, setData] = useState([])
  const [attackData, setAttackData] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [selected, setSelected] = useState(null)

  useEffect(() => {
    let active = true

    getDistribution()
      .then(result => {
        if (!active) return
        setData(Array.isArray(result?.byPredictedLabel) ? result.byPredictedLabel : [])
        setAttackData(Array.isArray(result?.byAttackType) ? result.byAttackType : [])
      })
      .catch(() => {
        if (active) setError('Impossible de charger les données.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
    }
  }, [])

  const total = data.reduce((sum, item) => sum + item.value, 0)
  const attacks = attackData
    .filter(item => !['BENIGN', 'NORMAL'].includes(item.name.trim().toUpperCase()))
    .sort((a, b) => b.value - a.value || a.name.localeCompare(b.name))
  const attackTotal = attacks.reduce((sum, item) => sum + item.value, 0)
  const topAttacks = attacks.slice(0, 5)
  const largestAttackCount = topAttacks[0]?.value ?? 0

  return (
    <section className="threat-card" aria-labelledby="threat-distribution-title">
      <div className="threat-heading">
        <div>
          <span className="threat-eyebrow">02 / THREAT INTELLIGENCE</span>
          <h2 id="threat-distribution-title">Threat Distribution</h2>
        </div>
      </div>

      {loading ? (
        <p className="threat-state">Chargement des données…</p>
      ) : error ? (
        <p className="threat-state" role="status">{error}</p>
      ) : data.length === 0 ? (
        <p className="threat-state">Aucune donnée disponible.</p>
      ) : (
        <div className="threat-body">
          <div className="threat-chart">
            <ResponsiveContainer width="100%" height="100%" minWidth={0} minHeight={0}>
              <PieChart>
                <Pie
                  data={data}
                  dataKey="value"
                  nameKey="name"
                  cx="50%"
                  cy="50%"
                  innerRadius="62%"
                  outerRadius="88%"
                  paddingAngle={3}
                  stroke="none"
                  onMouseEnter={(_, index) => setSelected(index)}
                  onMouseLeave={() => setSelected(null)}
                >
                  {data.map((item, index) => (
                    <Cell
                      key={`${item.name}-${index}`}
                      fill={COLORS[index % COLORS.length]}
                      opacity={selected === null || selected === index ? 1 : 0.35}
                    />
                  ))}
                </Pie>
                <Tooltip
                  formatter={value => Number(value).toLocaleString('fr-FR')}
                  contentStyle={{
                    border: '1px solid #DDE8E6',
                    borderRadius: 10,
                    boxShadow: '0 8px 24px rgba(0, 0, 0, 0.18)',
                    fontSize: 12,
                  }}
                />
              </PieChart>
            </ResponsiveContainer>
            <div className="threat-chart-center" aria-live="polite">
              <strong>{total.toLocaleString('fr-FR')}</strong>
              <span>EVENTS</span>
            </div>
          </div>

          <div className="threat-legend" aria-label="Threat categories">
            {data.map((item, index) => {
              const percent = total ? ((item.value / total) * 100).toFixed(1) : '0.0'
              return (
                <div
                  key={`${item.name}-${index}`}
                  className="threat-legend-row"
                  onMouseEnter={() => setSelected(index)}
                  onMouseLeave={() => setSelected(null)}
                >
                  <span className="threat-dot" style={{ background: COLORS[index % COLORS.length] }} />
                  <span className="threat-name" title={item.name}>{item.name}</span>
                  <strong>{percent}%</strong>
                </div>
              )
            })}
          </div>
        </div>
      )}

      {!loading && !error && data.length > 0 && (
        <div className="threat-top-attacks">
          <h3 id="top-detected-attacks-title">Top 5 Detected Attacks</h3>
          <p className="threat-top-attacks-caption">
            Share of all {attackTotal.toLocaleString('fr-FR')} predicted attacks
          </p>
          {topAttacks.length === 0 ? (
            <p className="threat-top-attacks-empty">No attack predictions available.</p>
          ) : (
            <div className="threat-top-attack-list" role="list" aria-labelledby="top-detected-attacks-title">
              {topAttacks.map(item => {
                const percent = attackTotal ? ((item.value / attackTotal) * 100).toFixed(1) : '0.0'
                const barWidth = largestAttackCount ? (item.value / largestAttackCount) * 100 : 0

                return (
                  <div
                    className="threat-top-attack-row"
                    key={item.name}
                    role="listitem"
                    aria-label={`${item.name}: ${item.value.toLocaleString('fr-FR')} detections, ${percent}% of attacks`}
                  >
                    <div className="threat-top-attack-labels">
                      <strong title={item.name}>{item.name}</strong>
                      <span>
                        {item.value.toLocaleString('fr-FR')} detections
                        <b>{percent}%</b>
                      </span>
                    </div>
                    <div className="threat-top-attack-track" aria-hidden="true">
                      <span style={{ width: `${barWidth}%` }} />
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </div>
      )}
    </section>
  )
}
