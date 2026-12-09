import { Check, ChevronDown, Clipboard, Download, ExternalLink, ListChecks, Printer, Share2, Shield, TriangleAlert } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, categories, download, feedLabels, geminiIssues, languageNames, mutation, needNames, packetText, responseOptions, severityLabels, stamp, states } from './api'
import { EvidenceGraph } from './EvidenceGraph'
import type { Packet, Result } from './api'

const groups = [
  ['immediate', 'Act now'], ['avoid', 'Avoid'], ['when_safe', 'When safe'],
  ['communicate', 'Tell responders'], ['secondary', 'Additional needs'],
] as const

const sourceIssues: Record<string, string> = {
  network: 'The server could not connect to the public alert source.',
  format: 'The provider returned a response the app could not read as an alert feed.',
  upstream: 'The alert source returned an error.',
  partial: 'Some alert entries could not be checked.',
}

export function ResultView({result, outage, onEdit, onDelete, onAnswer, onUpdate}: {
  result: Result; outage: boolean; onEdit: (result: Result) => void; onDelete: (result: Result) => void
  onAnswer?: (result: Result) => void
  onUpdate?: (result: Result) => void
}) {
  const [packet, setPacket] = useState<Packet | null>(null)
  const [shareNote, setShareNote] = useState('')
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [answerText, setAnswerText] = useState('')
  const [answerNote, setAnswerNote] = useState('')
  const [answering, setAnswering] = useState(false)
  const [includeLocation, setIncludeLocation] = useState(false)
  const [handoverNote, setHandoverNote] = useState('')
  useEffect(() => {
    setPacket(null); setShareNote(''); setConfirmDelete(false)
    setAnswerText(''); setAnswerNote(''); setIncludeLocation(false); setHandoverNote('')
  }, [result])
  const synthetic = result.mode === 'simulation'
  const local = result.analysis_status === 'local_fallback'
  const sourceIncomplete = !['available', 'synthetic', 'not_applicable'].includes(result.feed_state)
  const next = result.next_question
  const hazards = result.hazards ?? []
  const weather = hazards.some(item => item.category === 'flood' || item.category === 'severe_weather')
    || result.category === 'flood' || result.category === 'severe_weather'
  const count = result.people_count_basis ?? result.people_affected ?? 'Unknown'
  const handover = [
    'JANRAKSHA · Reported emergency handover',
    'Area: ' + (includeLocation && result.location ? result.location : 'Give your location directly to the call handler.'),
    'Reported hazards: ' + (hazards.map(item => categories[item.category]).join(', ') || categories[result.category]),
    'People affected: ' + count,
    'Help requested: ' + (result.needs.map(item => needNames[item] ?? item).join(', ') || 'Describe the help needed.'),
    'Details are user reported. Call 112 for immediate danger.',
  ].join('\n')

  async function answer(value: string) {
    if (!next || !value.trim() || answering || !onAnswer) return
    setAnswering(true)
    setAnswerNote('')
    try {
      const revised = await mutation<Result>('/incidents/' + result.id + '/answers', {
        method: 'POST', headers: {'Content-Type': 'application/json', 'If-Match': String(result.version)},
        body: JSON.stringify({question: next.id, answer: value.trim()}),
      })
      onAnswer(revised)
    } catch (error) {
      setAnswerNote(error instanceof Error ? error.message : 'Could not save the answer.')
    } finally { setAnswering(false) }
  }

  async function prepare() {
    setShareNote('')
    try {
      const path = synthetic ? '/demo/scenarios/' + result.id.slice(5) + '/action-packet?outage=' + outage
        : '/incidents/' + result.id + '/action-packet'
      setPacket(await api<Packet>(path))
    } catch (error) { setShareNote(error instanceof Error ? error.message : 'The packet could not be prepared.') }
  }

  async function share(method: 'copy' | 'native', packetValue: Packet) {
    try {
      const text = packetText(packetValue)
      if (method === 'native') {
        await navigator.share({title: 'JANRAKSHA · Redacted action packet', text})
        setShareNote('The device share flow completed. Delivery is unconfirmed.')
      } else {
        await navigator.clipboard.writeText(text)
        setShareNote('Redacted packet copied.')
      }
    } catch { setShareNote('Sharing stopped or was unavailable. You can copy the preview manually.') }
  }

  return <article className="card result-card">
    <header className="result-header"><div className="section-icon"><ListChecks size={24} /></div><div>
      <div className="eyebrow">{synthetic ? 'Fictional simulation' : 'Private analysis'} · Version {result.version}</div>
      {synthetic ? <h2>Scenario result</h2> : <h1>Analysis and next steps</h1>}
      <p>{result.analysis_status === 'gemini' ? 'Structured by ' + result.model : synthetic
        ? 'Synthetic extraction · no live provider call' : local
        ? 'Local text analysis · Gemini unavailable' : 'Gemini analysis unavailable · safety guidance remains active'}</p>
      {!synthetic && result.gemini_issue && <p>{geminiIssues[result.gemini_issue]}</p>}
      {!synthetic && result.state === 'NEEDS_RETRY' && <button className="secondary retry-analysis"
        onClick={() => onEdit(result)}>Retry analysis</button>}
      {!synthetic && result.policy_version !== 'IN-3.1' && <p>This saved report uses an earlier safety policy. Reassess the original input to apply the current policy.</p>}
    </div></header>
    <section className={'priority-panel level-' + result.priority.toLowerCase()} aria-live="polite">
      <TriangleAlert size={22} />
      <div><h3>{severityLabels[result.priority] ?? 'Unknown'} severity</h3><p>{result.priority_reason}</p></div>
    </section>
    <section className="result-section immediate-actions"><div className="safety-heading"><h3>What you should do now</h3>
      <a className="emergency-call" href="tel:112">Call 112</a></div>
      {result.answer_now && <p className="direct-answer"><strong>Answer to your question</strong><br />{result.answer_now}</p>}
      {groups.map(([id, label]) => {
        const items = result.checklist.filter(item => (item.group ?? 'immediate') === id)
        return items.length > 0 && <div key={id} className="action-group"><h4>{label}</h4>
          <ol className="checklist">{items.map(item => <li key={item.text}><Check size={16} />
            <span>{item.text} {item.conditions && <small className="action-condition">{item.conditions}</small>}
              <a href={item.url}>{item.source}</a></span></li>)}</ol></div>
      })}
      <small className="policy-version">Safety policy {result.policy_version}</small>
    </section>
    {hazards.length > 0 && <section className="result-section"><h3>Detected hazards</h3>
      <div className="hazard-grid">{hazards.map(hazard => <article key={hazard.id} className={'hazard-card level-' + hazard.priority.toLowerCase()}>
        <div><strong>{categories[hazard.category]}</strong><span>{severityLabels[hazard.priority]}</span></div>
        <p>{hazard.subtype} · {hazard.evidence_ids.length} supporting {hazard.evidence_ids.length === 1 ? 'excerpt' : 'excerpts'}</p>
        {hazard.exposure.length > 0 && <p>Reported exposure · {hazard.exposure.join(', ')}</p>}
        {hazard.escalations.length > 0 && <p>{hazard.escalations[0]}</p>}
        <small>{hazard.uncertainty}</small>
      </article>)}</div>
    </section>}
    {responseOptions(result).length > 0 && <section className="result-section"><h3>Relevant emergency resources</h3>
      <div className="resource-grid">{responseOptions(result).map(item => <div className="response-option" key={item.id}>
        <strong>{item.name}</strong>
        {item.hazards.length > 0 && <small>{item.hazards.map(category => categories[category]).join(' · ')}</small>}
        {item.matchedNeeds.length > 0 && <small>{item.matchedNeeds.map(need => needNames[need] ?? need).join(' · ')}</small>}
        <p>{item.detail}</p>

{item.id !== 'relief' && (
  <small>Emergency contact in India: 112</small>
)}

<a href={item.url}
   target="_blank"
   rel="noopener noreferrer">
  Official information <ExternalLink size={14} />
</a>
      </div>)}</div>
      <small>
  Recommendations are based on reported hazards.
  No emergency service has been dispatched by this
  application. Local availability, response times
  and safe routes are unverified.
</small>
    </section>}
    {next && onAnswer && !synthetic && <section className="result-section"><h3>One detail that may help</h3>
      <p>{next.prompt} Answer only with what you already know.</p>
      <div className="actions">{next.options.map(option =>
        <button key={option} className="secondary" disabled={answering} onClick={() => void answer(option)}>{option}</button>)}</div>
      {next.id === 'location' && <form className="actions" onSubmit={event => { event.preventDefault(); void answer(answerText) }}>
        <label htmlFor="follow-up-location" className="sr-only">Area or public landmark</label>
        <input id="follow-up-location" maxLength={180} value={answerText} onChange={event => setAnswerText(event.target.value)} />
        <button className="secondary" disabled={answering || !answerText.trim()}>Save location</button></form>}
      {answerNote && <p role="alert">{answerNote}</p>}
    </section>}
    <section className="result-section"><h3>Incident summary</h3><p>{result.summary}</p>
      {local && (
  <div className="banner warning" role="status">
    <TriangleAlert size={19} />
    <div>
      <strong>Limited local analysis</strong>
      <p>
        Gemini is unavailable. Local text analysis may
        miss hazards, especially in regional or mixed
        languages. Photos and audio require Gemini.
        An undetected hazard does not mean the situation
        is safe.
      </p>
    </div>
  </div>
)}
      <dl className="facts"><div><dt>Category</dt><dd>{categories[result.category]}</dd></div>
        <div><dt>Reported area</dt><dd>{result.location ?? 'Unknown'}</dd></div>
        <div><dt>People affected</dt><dd>{count}</dd></div>
        <div><dt>Input language</dt><dd>{result.language ? languageNames[result.language.toLowerCase()] ?? result.language : 'Unknown'}</dd></div>
        {!!result.needs.length && <div><dt>Reported needs</dt><dd>{result.needs.map(item => needNames[item] ?? item).join(', ')}</dd></div>}</dl>
    </section>
    {result.conflicts.length > 0 && <section className="result-section"><h3>Contradiction radar</h3>
      {result.conflicts.map(([one, two], index) => <div key={index} className="conflict"><q>{one}</q><span>vs.</span><q>{two}</q></div>)}
      <p>Both accounts are retained for clarification.</p>
    </section>}
    <section className="result-section"><h3><Shield size={19} /> Evidence passport</h3>
      {!result.evidence.length && <p>No claim-level evidence could be extracted.</p>}
      {result.evidence.length > 0 && <EvidenceGraph key={result.id + ':' + result.version} result={result} />}
      {result.evidence.map((entry, index) => <details key={entry.source_id + index} className="evidence">
        <summary><span>{entry.claim}{entry.kind && <small className="evidence-kind">{entry.kind.replaceAll('_', ' ')}</small>}</span><span className={'state ' + (entry.state === 'OFFICIALLY_CORROBORATED' ? 'corroborated' : '')}>
          {states[entry.state]}</span><ChevronDown size={17} /></summary>
        <div className="evidence-details">
          {entry.excerpt && <blockquote>{entry.excerpt}</blockquote>}
          <p>{entry.explanation}</p>
          <p>Source {entry.source_type} · {entry.source_id} · {entry.geography}</p>
          <p>Source time {entry.source_timestamp ? stamp(entry.source_timestamp) : 'unknown'} · Checked {stamp(entry.verified_at)}</p>
          {entry.official_alert && <p><a href={entry.official_alert.url}>Official warning <ExternalLink size={14} /></a> · Retrieved {stamp(entry.official_alert.retrieved_at)}</p>}
        </div>
      </details>)}
    </section>
    <section className="result-section"><h3>Verification</h3><p>{feedLabels[result.feed_state] ?? result.feed_state}.
      {result.feed_checked_at && ' Last successful check ' + stamp(result.feed_checked_at) + '.'}</p>
      {result.feed_issue && sourceIssues[result.feed_issue] && <p>{sourceIssues[result.feed_issue]}</p>}
      {result.warnings.length > 0 && <ul>{result.warnings.map(item => <li key={item.external_id}>
        <a href={item.url}>{item.headline}</a> · {item.authority} · {item.area}.
        {' Valid ' + stamp(item.effective) + ' to ' + stamp(item.expires) + '. An area warning does not confirm the incident.'}
      </li>)}</ul>}
      {sourceIncomplete ? <p>Verification is incomplete. Check the <a href="https://sachet.ndma.gov.in/">official NDMA portal</a> for current warnings.</p>
        : result.warnings.length === 0 && result.feed_state !== 'not_applicable' && <p>The checked sample contained no matching area warning. Check the <a href="https://sachet.ndma.gov.in/">official NDMA portal</a> for current warnings.</p>}
      {!synthetic && weather && <p>For local weather warnings, open <a href="https://mausam.imd.gov.in/">India Meteorological Department</a>. This report does not include a live IMD check.</p>}
      {result.mode === 'forward' && <p>Keep this message unverified until the issuer, affected area, and warning date are confirmed.</p>}
    </section>
    <details className="result-section"><summary>Resources and report details</summary>
      <p><a href="tel:112">India emergency services · 112</a></p>
      {result.missing.length > 0 && <><h3>Missing details</h3><ul>{result.missing.map(item => <li key={item}>{item}</li>)}</ul></>}
      {result.answers && result.answers.length > 0 && <><h3>Saved clarifications</h3><ul>{result.answers.map(item =>
        <li key={item.question}>{item.question.replaceAll('_', ' ')} · {item.answer}</li>)}</ul></>}
    </details>
    {!!result.timeline?.length && <section className="result-section"><h3>Incident timeline</h3>
      <ol className="incident-timeline">{[...result.timeline].reverse().map(event => <li key={event.version}>
        <strong>Version {event.version} · {event.kind.replaceAll('_', ' ')}</strong>
        <p>{stamp(event.timestamp)} · {severityLabels[event.priority]} severity · {event.hazards.map(item => categories[item]).join(', ') || 'Unclassified'}</p>
        <small>{feedLabels[event.verification] ?? event.verification}</small>
      </li>)}</ol>
    </section>}
    {!synthetic && result.mode === 'incident' && <details className="result-section"><summary>Emergency handover</summary>
      <p>Review what you would tell the call handler.</p>
      {result.location && <label className="toggle"><input type="checkbox" checked={includeLocation}
        onChange={event => setIncludeLocation(event.target.checked)} /> Include the reported area</label>}
      <pre className="handover-text">{handover}</pre>
      <button className="secondary" onClick={async () => {
        try { await navigator.clipboard.writeText(handover); setHandoverNote('Handover copied.') }
        catch { setHandoverNote('Clipboard unavailable. You can select and copy the preview.') }
      }}><Clipboard size={16} /> Copy handover</button>
      {handoverNote && <p role="status">{handoverNote}</p>}
    </details>}
    <section className="result-section"><h3>Action packet</h3>
      <p>Preview the redacted packet before copying or sharing.</p>
      <div className="actions"><button className="secondary" onClick={() => void prepare()}><Share2 size={16} /> Preview packet</button>
        {result.mode === 'incident' && onUpdate && <button className="secondary" onClick={() => onUpdate(result)}>Add incident update</button>}
        {!synthetic && result.state !== 'NEEDS_RETRY' && <button className="secondary" onClick={() => onEdit(result)}>Correct report</button>}
        {!synthetic && <button className="quiet-danger" onClick={() => setConfirmDelete(!confirmDelete)}>Delete report</button>}</div>
      {confirmDelete && <div className="confirm"><p>Permanently remove this report and its stored versions?</p>
        <button className="quiet-danger" onClick={() => onDelete(result)}>Permanently delete report</button>
        <button className="secondary" onClick={() => setConfirmDelete(false)}>Keep report</button></div>}
      {packet && <div className="packet-preview">
        <pre>{packetText(packet)}</pre>
        <div className="actions packet-actions">
          <button className="secondary" onClick={() => void share('copy', packet)}><Clipboard size={16} /> Copy</button>
          <button className="secondary" onClick={() => download('janraksha-action-packet.json', JSON.stringify(packet, null, 2), 'application/json')}><Download size={16} /> Download JSON</button>
          <button className="secondary" onClick={() => window.print()}><Printer size={16} /> Print packet</button>
          {typeof navigator.share === 'function' && <button className="secondary" onClick={() => void share('native', packet)}><Share2 size={16} /> Share</button>}
          <a className="text-link" target="_blank" rel="noopener noreferrer" href={'https://wa.me/?text=' + encodeURIComponent(packetText(packet))}>Open WhatsApp <ExternalLink size={15} /></a>
        </div>
      </div>}
      {shareNote && <p role="status">{shareNote}</p>}
    </section>
  </article>
}
