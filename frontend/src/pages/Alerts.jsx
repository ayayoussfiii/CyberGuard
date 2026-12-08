import { useEffect, useMemo, useState } from 'react'
import {
  Alert as MuiAlert,
  Box,
  Button,
  Drawer,
  FormControl,
  IconButton,
  InputAdornment,
  InputLabel,
  LinearProgress,
  MenuItem,
  Pagination,
  Paper,
  Select,
  Skeleton,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TextField,
} from '@mui/material'
import SearchRounded from '@mui/icons-material/SearchRounded'
import CloseRounded from '@mui/icons-material/CloseRounded'
import RefreshRounded from '@mui/icons-material/RefreshRounded'
import FilterAltOffRounded from '@mui/icons-material/FilterAltOffRounded'
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { DEMO_MODE, getAlerts } from '../services/api'

const PAGE_SIZE = 8

function attackType(alert) {
  return alert?.type ?? alert?.attack_type ?? alert?.predicted_label ?? ''
}

function confidencePercent(alert) {
  const raw = alert?.confidence ?? alert?.confidence_score
  if (raw === null || raw === undefined || raw === '') return null
  const numeric = Number(raw)
  if (!Number.isFinite(numeric)) return null
  return Math.max(0, Math.min(100, numeric <= 1 ? numeric * 100 : numeric))
}

function displayValue(value) {
  if (value === null || value === undefined || value === '') return null
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

function StatCard({ label, value, detail, tone = 'default' }) {
  return (
    <Paper className={`ti-stat-card ti-stat-${tone}`} elevation={0}>
      <span className="ti-stat-label">{label}</span>
      <strong className="ti-stat-value">{value}</strong>
      {detail && <span className="ti-stat-detail">{detail}</span>}
    </Paper>
  )
}

function ThreatCharts({ alerts }) {
  const attackData = useMemo(() => {
    const counts = new Map()
    alerts.forEach(alert => {
      const type = attackType(alert) || 'Unknown'
      counts.set(type, (counts.get(type) ?? 0) + 1)
    })
    return [...counts.entries()]
      .map(([name, count]) => ({ name, count }))
      .sort((a, b) => b.count - a.count)
  }, [alerts])

  return (
    <div className="ti-chart-grid ti-single-chart">
      <Paper className="ti-panel" elevation={0}>
        <div className="ti-panel-heading">
          <div>
            <span className="ti-eyebrow">THREAT LANDSCAPE / 01</span>
            <h2>Attack distribution</h2>
            <p>Alert categories in the current result set</p>
          </div>
          <span className="ti-panel-index">01</span>
        </div>
        {attackData.length ? (
          <div className="ti-chart ti-attack-chart">
            <ResponsiveContainer width="100%" height="100%" minWidth={0} minHeight={0}>
              <BarChart data={attackData} layout="vertical" margin={{ top: 4, right: 18, bottom: 4, left: 8 }}>
                <CartesianGrid stroke="#E8EFED" horizontal={false} />
                <XAxis type="number" allowDecimals={false} axisLine={false} tickLine={false} tick={{ fill: '#819497', fontSize: 11 }} />
                <YAxis type="category" dataKey="name" width={105} axisLine={false} tickLine={false} tick={{ fill: '#506C70', fontSize: 11 }} />
                <Tooltip cursor={{ fill: '#F1F7F5' }} contentStyle={{ borderRadius: 10, border: '1px solid #DDE8E6', fontSize: 12 }} />
                <Bar dataKey="count" name="Alerts" fill="#168E94" radius={[0, 7, 7, 0]} barSize={18} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        ) : <p className="ti-chart-empty">No threat categories match the current filters.</p>}
      </Paper>

    </div>
  )
}

function ThreatDetails({ alert, onClose }) {
  if (!alert) return null
  const confidence = confidencePercent(alert)
  const detailFields = [
    ['Alert ID', alert.id ?? alert.alert_id ?? alert.record_id],
    ['Source prediction', alert.prediction_id],
    ['Attack type', attackType(alert)],
    ['Actual class', alert.true_label],
    ['Predicted class', alert.predicted_label],
    ['Prediction score', confidence === null ? null : `${confidence.toFixed(1)}%`],
    ['Attack score', alert.attack_score === null || alert.attack_score === undefined
      ? null
      : `${(Number(alert.attack_score) * 100).toFixed(1)}%`],
  ].filter(([, value]) => displayValue(value) !== null)

  return (
    <Drawer
      anchor="right"
      open={Boolean(alert)}
      onClose={onClose}
      PaperProps={{ className: 'ti-drawer-paper', 'aria-labelledby': 'ti-details-title' }}
    >
      <div className="ti-drawer-header">
        <div>
          <span className="ti-eyebrow">INVESTIGATION / DETAIL</span>
          <h2 id="ti-details-title">Threat details</h2>
        </div>
        <IconButton aria-label="Close threat details" onClick={onClose}>
          <CloseRounded />
        </IconButton>
      </div>
      <div className="ti-drawer-content">
        <div className="ti-detail-summary">
          <span className="ti-detail-mark" aria-hidden="true">!</span>
          <div>
            <strong>{attackType(alert) || 'Threat alert'}</strong>
            <span>{displayValue(alert.id ?? alert.alert_id ?? alert.record_id) ?? 'Alert ID unavailable'}</span>
          </div>
        </div>
        <div className="ti-detail-list">
          {detailFields.map(([label, value]) => (
            <div className="ti-detail-row" key={label}>
              <span>{label}</span>
              <strong>{displayValue(value)}</strong>
            </div>
          ))}
          {confidence !== null && (
            <div className="ti-detail-confidence">
                <div><span>Prediction score</span><strong>{confidence.toFixed(1)}%</strong></div>
              <LinearProgress variant="determinate" value={confidence} />
            </div>
          )}
        </div>
        <Button fullWidth variant="outlined" onClick={onClose} className="ti-close-detail">
          Close details
        </Button>
      </div>
    </Drawer>
  )
}

function Alerts() {
  const [alerts, setAlerts] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [refreshKey, setRefreshKey] = useState(0)
  const [query, setQuery] = useState('')
  const [attack, setAttack] = useState('all')
  const [sortBy, setSortBy] = useState('score-desc')
  const [page, setPage] = useState(1)
  const [selectedAlert, setSelectedAlert] = useState(null)

  useEffect(() => {
    let active = true
    getAlerts()
      .then(data => {
        if (active) setAlerts(Array.isArray(data) ? data : [])
      })
      .catch(() => {
        if (active) {
          setAlerts([])
          setError('Threat alerts could not be loaded. Check the API connection and try again.')
        }
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [refreshKey])

  const attackOptions = useMemo(() => [...new Set(alerts.map(attackType).filter(Boolean))].sort(), [alerts])

  const filteredAlerts = useMemo(() => {
    const needle = query.trim().toLowerCase()
    const filtered = alerts.filter(alert => {
      const searchable = [alert.id, alert.alert_id, alert.prediction_id, alert.record_id, attackType(alert)]
        .filter(Boolean).join(' ').toLowerCase()
      return (!needle || searchable.includes(needle))
        && (attack === 'all' || attackType(alert) === attack)
    })

    return filtered.sort((a, b) => {
      const field = sortBy === 'attack-score' ? 'attack_score' : 'score'
      return (Number(b[field]) || -1) - (Number(a[field]) || -1)
    })
  }, [alerts, query, attack, sortBy])

  const visibleAlerts = filteredAlerts.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE)
  const frequentAttack = useMemo(() => {
    const counts = new Map()
    alerts.forEach(alert => {
      const type = attackType(alert)
      if (type) counts.set(type, (counts.get(type) ?? 0) + 1)
    })
    return [...counts.entries()].sort((a, b) => b[1] - a[1])[0]?.[0] ?? '—'
  }, [alerts])
  const averageAttackScore = alerts.length
    ? alerts.reduce((sum, alert) => sum + (Number(alert.attack_score) || 0), 0) / alerts.length
    : null

  const resetFilters = () => {
    setQuery('')
    setAttack('all')
    setSortBy('score-desc')
    setPage(1)
  }

  const refreshAlerts = () => {
    setPage(1)
    setLoading(true)
    setError('')
    setRefreshKey(key => key + 1)
  }

  return (
    <Box className="ti-page">
      <header className="ti-page-header">
        <div>
          <span className="ti-eyebrow">02 / THREAT MONITORING</span>
          <h1>Threat Intelligence</h1>
          <p>Monitor, investigate and understand detected network threats.</p>
        </div>
        <div className="ti-header-actions">
          {DEMO_MODE && <span className="ti-demo-badge"><i /> DEMO DATA</span>}
          <Button
            variant="outlined"
            startIcon={<RefreshRounded />}
            onClick={refreshAlerts}
            disabled={loading}
          >
            Refresh Data
          </Button>
        </div>
      </header>

      {error && <MuiAlert severity="error" className="ti-api-error">{error}</MuiAlert>}

      <section className="ti-overview" aria-labelledby="ti-overview-heading">
        <div className="ti-section-heading">
          <div>
            <span className="ti-eyebrow">PREDICTION RESULTS / 01</span>
            <h2 id="ti-overview-heading">Threat overview</h2>
          </div>
          <span className="ti-total-caption">{alerts.length.toLocaleString('fr-FR')} alerts loaded</span>
        </div>
        <div className="ti-stat-grid">
          {loading ? Array.from({ length: 4 }, (_, index) => <Skeleton key={index} variant="rounded" height={132} />) : (
            <>
              <StatCard label="Attack prediction rows" value={alerts.length.toLocaleString('fr-FR')} detail="Non-BENIGN rows; record IDs can repeat" />
              <StatCard label="Attack categories" value={attackOptions.length.toLocaleString('fr-FR')} detail="Distinct predicted classes" />
              <StatCard label="Most frequent attack" value={frequentAttack} detail="Across loaded alerts" tone="featured" />
              <StatCard
                label="Average attack score"
                value={averageAttackScore === null ? '—' : `${(averageAttackScore * 100).toFixed(1)}%`}
                detail="Mean model attack probability"
              />
            </>
          )}
        </div>
      </section>

      {!loading && <ThreatCharts alerts={filteredAlerts} />}

      <section className="ti-investigation" aria-labelledby="ti-investigation-heading">
        <div className="ti-section-heading ti-investigation-heading">
          <div>
            <span className="ti-eyebrow">ALERT QUEUE / 03</span>
            <h2 id="ti-investigation-heading">Threat investigation</h2>
            <p>Search and filter detections, then select a row to inspect the available evidence.</p>
          </div>
          <div className="ti-result-count"><strong>{filteredAlerts.length.toLocaleString('fr-FR')}</strong> results</div>
        </div>

        <Paper className="ti-filter-panel" elevation={0}>
          <div className="ti-filter-controls">
            <TextField
              className="ti-search"
              size="small"
              label="Search alerts"
              placeholder="Prediction ID, record ID or attack type"
              value={query}
              onChange={event => { setQuery(event.target.value); setPage(1) }}
              slotProps={{ input: { startAdornment: <InputAdornment position="start"><SearchRounded fontSize="small" /></InputAdornment> } }}
            />
            <FormControl size="small" className="ti-filter-select">
              <InputLabel id="ti-attack-label">Attack type</InputLabel>
              <Select labelId="ti-attack-label" value={attack} label="Attack type" onChange={event => { setAttack(event.target.value); setPage(1) }}>
                <MenuItem value="all">All attack types</MenuItem>
                {attackOptions.map(value => <MenuItem key={value} value={value}>{value}</MenuItem>)}
              </Select>
            </FormControl>
            <FormControl size="small" className="ti-sort-select">
              <InputLabel id="ti-sort-label">Sort by</InputLabel>
              <Select labelId="ti-sort-label" value={sortBy} label="Sort by" onChange={event => { setSortBy(event.target.value); setPage(1) }}>
                <MenuItem value="score-desc">Prediction score</MenuItem>
                <MenuItem value="attack-score">Attack score</MenuItem>
              </Select>
            </FormControl>
            <Button className="ti-reset-button" startIcon={<FilterAltOffRounded />} onClick={resetFilters}>
              Reset Filters
            </Button>
          </div>
        </Paper>

        <Paper className="ti-table-panel" elevation={0}>
          {loading ? (
            <Stack spacing={1.5} sx={{ p: 2.5 }}>
              {Array.from({ length: 6 }, (_, index) => <Skeleton key={index} height={42} />)}
            </Stack>
          ) : error ? (
            <div className="ti-empty-state"><strong>Alert data unavailable</strong><span>Refresh the page after checking the API connection.</span></div>
          ) : filteredAlerts.length === 0 ? (
            <div className="ti-empty-state"><strong>No matching threats</strong><span>Try a different search or reset your filters.</span></div>
          ) : (
            <TableContainer className="ti-table-scroll">
              <Table className="ti-table" aria-label="Threat alerts">
                <TableHead>
                  <TableRow>
                    <TableCell>Alert ID</TableCell>
                    <TableCell>Attack type</TableCell>
                    <TableCell>Prediction ID</TableCell>
                    <TableCell>Actual class</TableCell>
                    <TableCell>Prediction score</TableCell>
                    <TableCell>Attack score</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {visibleAlerts.map((alert, index) => {
                    const confidence = confidencePercent(alert)
                    return (
                      <TableRow
                        key={alert.id ?? alert.alert_id ?? `${attackType(alert)}-${index}`}
                        hover
                        tabIndex={0}
                        onClick={() => setSelectedAlert(alert)}
                        onKeyDown={event => {
                          if (event.key === 'Enter' || event.key === ' ') {
                            event.preventDefault()
                            setSelectedAlert(alert)
                          }
                        }}
                        className="ti-alert-row"
                        aria-label={`View ${attackType(alert) || 'alert'} details`}
                      >
                        <TableCell className="ti-mono ti-id-cell">{alert.id ?? alert.alert_id ?? alert.record_id ?? '—'}</TableCell>
                        <TableCell className="ti-attack-cell">{attackType(alert) || '—'}</TableCell>
                        <TableCell className="ti-mono">{alert.prediction_id ?? '—'}</TableCell>
                        <TableCell>{alert.true_label ?? '—'}</TableCell>
                        <TableCell>
                          {confidence === null ? <span className="ti-missing-value">—</span> : (
                            <div className="ti-confidence-cell">
                              <strong>{confidence.toFixed(0)}%</strong>
                              <LinearProgress variant="determinate" value={confidence} />
                            </div>
                          )}
                        </TableCell>
                        <TableCell>
                          {Number.isFinite(Number(alert.attack_score))
                            ? `${(Number(alert.attack_score) * 100).toFixed(1)}%`
                            : '—'}
                        </TableCell>
                      </TableRow>
                    )
                  })}
                </TableBody>
              </Table>
            </TableContainer>
          )}
          {!loading && !error && filteredAlerts.length > 0 && (
            <div className="ti-table-footer">
              <span>Showing {((page - 1) * PAGE_SIZE) + 1}–{Math.min(page * PAGE_SIZE, filteredAlerts.length)} of {filteredAlerts.length}</span>
              <Pagination count={Math.max(1, Math.ceil(filteredAlerts.length / PAGE_SIZE))} page={page} onChange={(_, nextPage) => setPage(nextPage)} size="small" shape="rounded" />
            </div>
          )}
        </Paper>
      </section>

      <ThreatDetails alert={selectedAlert} onClose={() => setSelectedAlert(null)} />
    </Box>
  )
}

export default Alerts
