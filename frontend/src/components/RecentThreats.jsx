import { Link } from 'react-router-dom'

function formatScore(value) {
  const score = Number(value)
  return Number.isFinite(score) ? `${(score * 100).toFixed(1)}%` : '—'
}

export default function RecentThreats({ alerts = [] }) {
  const rows = Array.isArray(alerts) ? alerts.slice(0, 5) : []

  return (
    <section className="cg-panel" aria-labelledby="recent-threats-title">
      <div className="cg-panel-header">
        <div>
          <span className="cg-eyebrow">SECURITY MONITORING / 03</span>
          <h2 id="recent-threats-title">Detected Threats</h2>
          <p>Alertes issues des lignes de prédiction ML</p>
        </div>
        <Link className="cg-view-all" to="/alerts">View all</Link>
      </div>

      <div className="cg-table-wrapper">
        <table className="cg-table">
          <thead>
            <tr>
              <th scope="col">Threat</th>
              <th scope="col">Prediction ID</th>
              <th scope="col">Attack score</th>
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 ? (
              <tr><td colSpan="3" className="cg-empty-state">Aucune alerte disponible.</td></tr>
            ) : rows.map((alert, index) => (
                <tr key={alert?.id ?? `${alert?.type ?? 'alert'}-${index}`}>
                  <td className="cg-threat-name">{alert?.type ?? '—'}</td>
                  <td>{alert?.prediction_id ?? '—'}</td>
                  <td>{formatScore(alert?.attack_score)}</td>
                </tr>
              ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}
