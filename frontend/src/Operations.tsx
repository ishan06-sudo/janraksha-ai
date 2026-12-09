import { Activity, Boxes, Check, ClipboardList, Download, GitMerge, MapPin, Shield, TriangleAlert } from 'lucide-react'
import { useReducer, useState } from 'react'
import { api, download } from './api'
import type { Result } from './api'
import { ResultView } from './ResultView'

type Incident = { id: string; title: string; area: string; rank: 'P0' | 'P1' | 'P2'; group?: string }
type Resource = { id: string; title: string; capability: string; capacity: number; area: string }
type Review = 'pending' | 'acknowledged' | 'resolved'
type Simulation = {
  review: Record<string, Review>; relationships: Record<string, 'related' | 'distinct'>
  assignments: Record<string, {resourceId: string; amount: number}>; events: string[]
}
type Action =
  | {type: 'review'; id: string; status: Review}
  | {type: 'relationship'; id: string; status: 'related' | 'distinct'}
  | {type: 'assign'; resourceId: string; incidentId: string; amount: number}
  | {type: 'release'; incidentId: string}
  | {type: 'reset'}

const queue: Incident[] = [
  {id: 'flood', title: 'Rising water near the bridge', area: 'Daya Nagar north', rank: 'P0', group: 'bridge'},
  {id: 'conflict', title: 'Conflicting counts at the bridge', area: 'Daya Nagar north', rank: 'P0', group: 'bridge'},
  {id: 'relief', title: 'Community hall needs shelter', area: 'Daya Nagar south', rank: 'P1'},
  {id: 'photo', title: 'Waterlogged road near the market', area: 'Daya Nagar market', rank: 'P2'},
  {id: 'forward', title: 'Rumour of a dam collapse', area: 'Daya Nagar north', rank: 'P2'},
]
const resources: Resource[] = [
  {id: 'shelter', title: 'School relief shelter', capability: 'Temporary shelter', capacity: 12, area: 'Daya Nagar south'},
  {id: 'hall', title: 'Community relief centre', capability: 'Temporary shelter', capacity: 4, area: 'Daya Nagar north'},
  {id: 'water', title: 'Water distribution point', capability: 'Water pickup kits', capacity: 24, area: 'Daya Nagar market'},
]
const coverage = [
  {area: 'Daya Nagar north', reason: 'Synthetic warning area'},
  {area: 'Daya Nagar south', reason: 'Synthetic warning area'},
  {area: 'Daya Nagar market', reason: 'Synthetic warning area'},
  {area: 'Daya Nagar east', reason: 'Synthetic warning area · seek updated field information'},
]
const start: Simulation = {review: {}, relationships: {}, assignments: {}, events: []}
const reviewLabels: Record<Review, string> = {pending: 'Awaiting review', acknowledged: 'Acknowledged', resolved: 'Resolved'}

function available(resource: Resource, state: Simulation) {
  return resource.capacity - Object.values(state.assignments)
    .filter(item => item.resourceId === resource.id).reduce((sum, item) => sum + item.amount, 0)
}

export function reduce(state: Simulation, action: Action): Simulation {
  const add = (text: string) => [text, ...state.events]
  switch (action.type) {
    case 'reset': return start
    case 'review': {
      const prior = state.review[action.id] ?? 'pending'
      if ((prior === 'pending' && action.status !== 'acknowledged') ||
          (prior === 'acknowledged' && action.status !== 'resolved') || prior === 'resolved' ||
          !queue.some(item => item.id === action.id) || state.assignments[action.id]) return state
      const title = queue.find(item => item.id === action.id)?.title
      return {...state, review: {...state.review, [action.id]: action.status}, events: add(reviewLabels[action.status] + ' · ' + title)}
    }
    case 'relationship':
      if (action.id !== 'conflict' || state.relationships.conflict) return state
      return {...state, relationships: {...state.relationships, [action.id]: action.status},
        events: add(action.status === 'related' ? 'Linked bridge reports for review' : 'Kept bridge reports separate')}
    case 'assign': {
      const resource = resources.find(item => item.id === action.resourceId)
      if (action.incidentId !== 'relief' || state.review.relief !== 'acknowledged' || !resource ||
          resource.capability !== 'Temporary shelter' || state.assignments[action.incidentId] ||
          !Number.isInteger(action.amount) || action.amount < 1 || action.amount > 6 ||
          action.amount > available(resource, state)) return state
      return {...state, assignments: {...state.assignments, [action.incidentId]: {resourceId: resource.id, amount: action.amount}},
        events: add('Reserved ' + action.amount + ' shelter places · ' + resource.title)}
    }
    case 'release': {
      if (!state.assignments[action.incidentId]) return state
      const remaining = {...state.assignments}
      delete remaining[action.incidentId]
      return {...state, assignments: remaining, events: add('Released a simulated shelter reservation')}
    }
  }
}

export default function Operations() {
  const [state, dispatch] = useReducer(reduce, start)
  const [selected, setSelected] = useState('flood')
  const [search, setSearch] = useState('')
  const [severity, setSeverity] = useState('all')
  const [reviewFilter, setReviewFilter] = useState('all')
  const [result, setResult] = useState<Result | null>(null)
  const [message, setMessage] = useState('')
  const [units, setUnits] = useState(6)
  const [resourceId, setResource] = useState('shelter')
  const incident = queue.find(item => item.id === selected)!
  const review = state.review[selected] ?? 'pending'
  const pending = queue.filter(item => !(item.id in state.review))
  const visible = queue.filter(item =>
    (severity === 'all' || item.rank === severity)
    && (reviewFilter === 'all' || (state.review[item.id] ?? 'pending') === reviewFilter)
    && (item.title + ' ' + item.area).toLowerCase().includes(search.trim().toLowerCase()),
  )
  const matched = resources.filter(item => item.capability === 'Temporary shelter')
    .sort((a, b) => Number(b.area === incident.area) - Number(a.area === incident.area) || available(b, state) - available(a, state))
  const assignment = state.assignments[selected]
  const resource = resources.find(item => item.id === resourceId)
  const distinct = queue.filter(item => item.id !== 'conflict' || state.relationships.conflict !== 'related')
  const invalid = !resource || !Number.isInteger(units) || units < 1 || units > Math.min(6, available(resource, state))

  function select(id: string) { setSelected(id); setResult(null); setMessage('') }

  async function evidence() {
    const id = selected
    setMessage('')
    try { setResult(await api<Result>('/demo/scenarios/' + id)) }
    catch (error) { setMessage(error instanceof Error ? error.message : 'Evidence could not be opened.') }
  }

  function exportReport() {
    download('janraksha-synthetic-situation-report.json', JSON.stringify({
      label: 'Fictional Odisha training scenario', reports: queue.map(item => ({...item, review: state.review[item.id] ?? 'pending'})),
      distinct_count: distinct.length, simulated_resources: resources.map(item => ({...item, available: available(item, state)})),
      decisions: state.relationships, reservations: state.assignments, audit: state.events,
    }, null, 2), 'application/json')
  }

  return <div className="ops">
    <div className="ops-head"><div><Shield size={19} /><span>Fictional Odisha flood response · Changes stay in this tab</span></div>
      <button className="ops-button" onClick={exportReport}><Download size={16} /> Export situation report</button></div>
    <div className="ops-metrics">
      <div><Activity size={19} /><span>Reports in exercise</span><strong>{queue.length}</strong></div>
      <div><ClipboardList size={19} /><span>Awaiting review</span><strong>{pending.length}</strong></div>
      <div><GitMerge size={19} /><span>Distinct entries</span><strong>{distinct.length}</strong></div>
    </div>
    <div className="ops-grid">
      <section className="ops-panel"><h2>Review queue</h2>
        <div className="queue-filters">
          <label>Find report <input type="search" value={search} onChange={event => setSearch(event.target.value)} /></label>
          <label>Severity <select value={severity} onChange={event => setSeverity(event.target.value)}>
            <option value="all">All severities</option>
            <option value="P0">Critical</option><option value="P1">High</option><option value="P2">Moderate</option>
          </select></label>
          <label>Review status <select value={reviewFilter} onChange={event => setReviewFilter(event.target.value)}>
            <option value="all">All statuses</option>
            {Object.entries(reviewLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select></label>
        </div>
        {visible.length === 0 && <p role="status">No exercise reports match these filters.</p>}
        {visible.map(item => <button key={item.id} className="queue-row" aria-pressed={selected === item.id} onClick={() => select(item.id)}>
          <span className={'rank ' + item.rank.toLowerCase()}>{item.rank}</span><span><strong>{item.title}</strong><small>{item.area} · {reviewLabels[state.review[item.id] ?? 'pending']}</small></span>
        </button>)}</section>
      <section className="ops-panel"><h2>{incident.title}</h2><p>{incident.area} · {reviewLabels[review]}</p>
        <div className="actions">
          <button className="ops-button" onClick={() => void evidence()}>Open evidence</button>
          {review !== 'resolved' && <button className="ops-button" disabled={!!assignment} onClick={() => dispatch({
            type: 'review', id: selected, status: review === 'pending' ? 'acknowledged' : 'resolved',
          })}><Check size={16} /> {review === 'pending' ? 'Acknowledge review' : 'Resolve exercise entry'}</button>}
        </div>
        {message && <p role="alert">{message}</p>}
        {incident.group && <div className="ops-inset"><h3><GitMerge size={17} /> Possible related reports</h3>
          <p>Both mention the same bridge and possible stranded people. The reported counts conflict.</p>
          {state.relationships.conflict ? <p role="status">{state.relationships.conflict === 'related' ? 'Linked for review. Original reports retained.' : 'Reviewed as separate reports.'}</p> :
            <div className="actions">
              <button className="ops-button" onClick={() => dispatch({type: 'relationship', id: 'conflict', status: 'related'})}>Link as related</button>
              <button className="ops-button" onClick={() => dispatch({type: 'relationship', id: 'conflict', status: 'distinct'})}>Keep separate</button>
            </div>}
        </div>}
        {selected === 'relief' && <div className="ops-inset"><h3><Boxes size={17} /> Match shelter capacity</h3>
          <p>Six places requested. Candidates are ranked by matching area and available capacity.</p>
          {assignment ? <div>
            <p role="status">{assignment.amount} places reserved in the simulation.</p>
            <button className="ops-button" onClick={() => dispatch({type: 'release', incidentId: selected})}>Release simulated reservation</button>
          </div> : review === 'acknowledged' ? <div className="resource-form">
            <label>Simulated shelter <select value={resourceId} onChange={event => setResource(event.target.value)}>{matched.map(item =>
              <option key={item.id} value={item.id}>{item.title} · {available(item, state)} places</option>)}</select></label>
            <label>Places to reserve <input type="number" value={units} min={1} max={6} onChange={event => setUnits(event.target.valueAsNumber || 0)} /></label>
            <button className="ops-button" disabled={invalid} onClick={() => dispatch({type: 'assign', incidentId: selected, resourceId, amount: units})}>Approve simulated reservation</button>
          </div> : <p>Review and acknowledge the request to approve a simulated reservation.</p>}
        </div>}
      </section>
      <section className="ops-panel"><h2><MapPin size={19} /> Coverage signals</h2>
        <ul className="ops-list">{coverage.map(({area, reason}) => {
          const count = distinct.filter(item => item.area === area).length
          return <li key={area}><div><strong>{area}</strong><small>{reason}</small></div><span>{count ? count + ' reports' : 'No reports'}</span></li>
        })}</ul>
        <p><TriangleAlert size={17} /> Reports show where information is available. Low coverage does not establish safety.</p>
      </section>
      <section className="ops-panel"><h2><Boxes size={19} /> Simulated resources</h2>
        <ul className="ops-list">{resources.map(item => <li key={item.id}><div><strong>{item.title}</strong><small>{item.capability} · {item.area}</small></div>
          <span>{available(item, state)} / {item.capacity} available</span></li>)}</ul>
        <h3>Exercise audit</h3>
        {state.events.length ? <ol>{state.events.map((item, i) => <li key={i}>{item}</li>)}</ol> : <p>No exercise changes yet.</p>}
        <button className="ops-button" onClick={() => {
          dispatch({type: 'reset'}); select('flood'); setSearch(''); setSeverity('all'); setReviewFilter('all')
        }}>Reset exercise</button>
      </section>
    </div>
    {result && result.id === 'demo-' + selected && <ResultView result={result} outage={false} onEdit={() => undefined} onDelete={() => undefined} />}
  </div>
}
