import { useEffect, useRef, useState } from 'react'
import { categories, responseOptions, severityLabels, states } from './api'
import type { Result } from './api'

type Item = {id: string; title: string; detail: string; links: string[]; url?: string; priority?: string; badge?: string}

function excerptTitle(text: string) {
  return text.length > 84 ? text.slice(0, 81).replace(/\s+\S*$/, '') + '…' : text
}

export function EvidenceGraph({result}: {result: Result}) {
  const [selected, select] = useState('')
  const [filter, setFilter] = useState('all')
  const [zoom, setZoom] = useState(1)
  const viewport = useRef<HTMLDivElement>(null)
  const surface = useRef<HTMLDivElement>(null)
  const drawing = useRef<HTMLCanvasElement>(null)
  const hazards = (result.hazards ?? []).filter(item => filter === 'all' || item.id === filter)
  const refs = new Set(hazards.flatMap(item => item.evidence_ids))
  const evidence = result.evidence.filter(item => filter === 'all' || refs.has(item.evidence_id ?? ''))
  const evidenceNodes: Item[] = evidence.map((item, index) => ({
    id: item.evidence_id ?? 'e' + index,
    title: excerptTitle(item.excerpt || item.claim),
    badge: states[item.state] ?? item.state,
    detail: [item.excerpt || item.claim, item.source_type + ' · ' + (states[item.state] ?? item.state), item.explanation].join('\n\n'),
    links: [...hazards.filter(hazard => hazard.evidence_ids.includes(item.evidence_id ?? '')).map(hazard => hazard.id),
      ...result.checklist.filter(action => action.evidence_ids?.includes(item.evidence_id ?? ''))
        .map(action => 'action-' + action.action_id),
      ...(item.official_alert ? ['source-' + item.official_alert.external_id] : [])],
  }))
  const sources = [...new Set(evidence.map(item => item.source_type))].map(source => ({
    id: 'input-' + source, title: source, detail: 'Evidence recorded from this input or official source.',
    links: evidenceNodes.filter((_, index) => evidence[index].source_type === source).map(item => item.id),
  }))
  const official: Item[] = result.warnings.filter(item => filter === 'all' || hazards.some(hazard => hazard.category === item.category)).map(item => ({
    id: 'source-' + item.external_id, title: item.authority, detail: item.headline + '\n\n' + item.area, url: item.url, links: [],
  }))
  const actionNodes: Item[] = result.checklist.filter(item => filter === 'all' || item.hazard_ids?.includes(filter)).map((item, index) => ({
    id: 'action-' + (item.action_id || index),
    title: item.text.length > 66 ? item.text.slice(0, 63).replace(/\s+\S*$/, '') + '…' : item.text,
    detail: [item.text, item.conditions, item.source].filter(Boolean).join('\n\n'), url: item.url, links: [],
  }))
  const resources = responseOptions(result).filter(item => filter === 'all' || item.hazardIds.includes(filter))
  const columns: {label: string; items: Item[]}[] = [
    {label: 'Input', items: sources},
    {label: 'Evidence', items: evidenceNodes},
    {label: 'Hazards', items: hazards.map(item => ({
      id: item.id, title: categories[item.category] + ' · ' + severityLabels[item.priority],
      priority: item.priority,
      detail: [item.subtype, item.uncertainty, ...item.escalations].join('\n\n'),
      links: [...result.checklist.filter(action => action.hazard_ids?.includes(item.id)).map(action => 'action-' + action.action_id),
        ...resources.filter(resource => resource.hazardIds.includes(item.id)).map(resource => 'resource-' + resource.id)],
    }))},
    {label: 'Actions, resources and sources', items: [...actionNodes, ...official, ...resources.map(item => ({
      id: 'resource-' + item.id, title: item.name, detail: item.detail, links: [], url: item.url,
    }))]},
  ]
  const all = columns.flatMap(column => column.items)
  const detail = all.find(item => item.id === selected)
  const related = detail ? all.filter(item => detail.links.includes(item.id) || item.links.includes(detail.id)) : []
  useEffect(() => {
    const panel = surface.current
    const canvas = drawing.current
    if (!panel || !canvas) return
    function paint() {
      if (!panel || !canvas || !panel.clientWidth) return
      const pixelRatio = Math.min(window.devicePixelRatio || 1, 2)

      canvas.width = Math.round(panel.clientWidth * pixelRatio)
      canvas.height = Math.round(panel.clientHeight * pixelRatio)

      const context = canvas.getContext('2d')
      if (!context) return

context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0)
context.clearRect(0, 0, panel.clientWidth, panel.clientHeight)
      const origin = panel.getBoundingClientRect()
      const boxes = new Map(Array.from(panel.querySelectorAll<HTMLElement>('[data-evidence-node]'),
        element => [element.dataset.evidenceNode, element.getBoundingClientRect()]))
      for (const item of all) {
        const from = boxes.get(item.id)
        if (!from) continue
        for (const link of item.links) {
          const to = boxes.get(link)
          if (!to) continue
          context.strokeStyle = selected === item.id || selected === link ? '#21695b' : '#9fb8ab'
          context.lineWidth = selected === item.id || selected === link ? 2.5 : 1
          context.beginPath()
          const x = from.right - origin.left
          const y = from.top + from.height / 2 - origin.top
          const endX = to.left - origin.left
          const endY = to.top + to.height / 2 - origin.top
          const middle = (x + endX) / 2
          context.moveTo(x, y)
          context.bezierCurveTo(middle, y, middle, endY, endX, endY)
          context.stroke()
        }
      }
    }
    const observer = new ResizeObserver(paint)
    observer.observe(panel)
    paint()
    return () => observer.disconnect()
  })

  return <details open className="evidence intelligence">
    <summary>Evidence Intelligence Graph</summary>

    <p className="graph-intro">
      Explore how reported evidence connects to detected
      hazards, safety actions and emergency resources.
      Select any node to inspect its supporting details.
      Connections do not independently confirm a claim.
    </p>

    <div className="graph-stats">
      <span>{evidenceNodes.length} evidence items</span>
      <span>{hazards.length} hazards</span>
      <span>{actionNodes.length} safety actions</span>
      <span>{resources.length} resource options</span>
    </div>
    <div className="actions graph-controls">
      <label>Filter by hazard <select value={filter} onChange={event => {setFilter(event.target.value); select('')}}>
        <option value="all">All hazards</option>
        {(result.hazards ?? []).map(item => <option key={item.id} value={item.id}>{categories[item.category]}</option>)}
      </select></label>
      <button className="secondary" onClick={() => setZoom(Math.max(0, zoom - 1))} disabled={zoom === 0}>Zoom out</button>
      <button className="secondary" onClick={() => setZoom(Math.min(2, zoom + 1))} disabled={zoom === 2}>Zoom in</button>
      <button className="secondary" onClick={() => {setZoom(0); viewport.current?.scrollTo(0, 0)}}>Fit view</button>
    </div>
    <div className="graph-viewport" ref={viewport} tabIndex={0} aria-label="Scrollable evidence graph">
      <div className={'graph-network graph-zoom-' + zoom} ref={surface}>
        <canvas ref={drawing} aria-hidden="true" />
        {columns.map(column => <div className="graph-lane" key={column.label}><strong>{column.label}</strong>
          {column.items.map(item => <button key={item.id} type="button" className={'secondary graph-node ' + (item.priority ? 'level-' + item.priority.toLowerCase() : '')}
            aria-pressed={selected === item.id} data-evidence-node={item.id} onClick={() => select(item.id)}>
            <span>{item.title}</span>{item.badge && <small>{item.badge}</small>}</button>)}
        </div>)}
      </div>
    </div>
    {detail && <div className="evidence-details" aria-live="polite">
      <strong>{detail.title}</strong><p className="graph-detail">{detail.detail}</p>
      {detail.url && <a href={detail.url}>Open attributed source</a>}
      {related.length > 0
  ? <strong>Connected evidence and decisions ({related.length})</strong>
  : <p>No direct connections are visible for this item
      under the current filter.</p>}
      {related.map(item => <div key={item.id}><button type="button" className="text-button" onClick={() => select(item.id)}>{item.title}</button>
        {item.id.startsWith('action-') && <p>{item.detail}</p>}</div>)}
    </div>}
  </details>
}
