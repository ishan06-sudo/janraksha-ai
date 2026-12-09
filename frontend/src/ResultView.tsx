import { Check, ChevronDown, Clipboard, Download, ExternalLink, ListChecks, Printer, Share2, Shield, TriangleAlert } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, categories, download, feedLabels, geminiIssues, mutation, packetText, severityLabels, stamp, states } from './api'
import type { Packet, Result } from './api'

export function ResultView({result, outage, onEdit, onDelete, onAnswer}: {
  result: Result; outage: boolean; onEdit: (result: Result) => void; onDelete: (result: Result) => void
  onAnswer?: (result: Result) => void
}) {
  const [packet, setPacket] = useState<Packet | null>(null)
  const [shareNote, setShareNote] = useState('')
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [answerText, setAnswerText] = useState('')
  const [answerNote, setAnswerNote] = useState('')
  const [answering, setAnswering] = useState(false)
  const [node, setNode] = useState<number | null>(null)
  useEffect(() => {
    setPacket(null); setShareNote(''); setConfirmDelete(false)
    setAnswerText(''); setAnswerNote(''); setNode(null)
  }, [result])
  const synthetic = result.mode === 'simulation'
  const local = result.analysis_status === 'local_fallback'
  const sourceIncomplete = !['available', 'synthetic', 'not_applicable'].includes(result.feed_state)
  const next = result.next_question
  const selectedEvidence = node === null ? undefined : result.evidence[node]
  const relatedAction = selectedEvidence?.kind === 'resource' && result.category === 'fire'
    && /\b(?:lift|elevator|stairs?|stairway|exit)\b/i.test(selectedEvidence.excerpt)
    ? result.checklist.find(item => /\bstairs\b/i.test(item.text)) : undefined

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
      <h2>{synthetic ? 'Scenario result' : 'Analysis and next steps'}</h2>
      <p>{result.analysis_status === 'gemini' ? 'Structured by ' + result.model : synthetic
        ? 'Synthetic extraction · no live provider call' : local
        ? 'Local text analysis · Gemini unavailable' : 'Gemini analysis unavailable · safety guidance remains active'}</p>
      {!synthetic && result.gemini_issue && <p>{geminiIssues[result.gemini_issue]}</p>}
      {!synthetic && result.policy_version === 'IN-1.0' && <p>This saved report uses the earlier safety policy. Use Correct report or Retry analysis to reassess the original input.</p>}
    </div></header>
    <section className={'priority-panel level-' + result.priority.toLowerCase()} aria-live="polite">
      <TriangleAlert size={22} />
      <div><h3>{severityLabels[result.priority] ?? 'Unknown'} severity</h3><p>{result.priority_reason}</p></div>
    </section>
    <section className="result-section immediate-actions"><h3>Immediate safety actions</h3>
      <ol className="checklist">{result.checklist.map(item =>
        <li key={item.text}><Check size={16} /><span>{item.text} <a href={item.url}>{item.source}</a></span></li>)}</ol>
      <a className="emergency-call" href="tel:112">Call 112</a>
      <small className="policy-version">Safety policy {result.policy_version}</small>
    </section>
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
      {local && <p>Details and excerpts come from the submitted text. Reports with photos or audio need Gemini to interpret those attachments.</p>}
      <dl className="facts"><div><dt>Category</dt><dd>{categories[result.category]}</dd></div>
        <div><dt>Reported area</dt><dd>{result.location ?? 'Unknown'}</dd></div>
        <div><dt>People affected</dt><dd>{result.people_affected ?? 'Unknown'}</dd></div>
        <div><dt>Input language</dt><dd>{result.language ?? 'Unknown'}</dd></div>
        {!!result.needs.length && <div><dt>Reported needs</dt><dd>{result.needs.join(', ')}</dd></div>}</dl>
    </section>
    {result.conflicts.length > 0 && <section className="result-section"><h3>Contradiction radar</h3>
      {result.conflicts.map(([one, two], index) => <div key={index} className="conflict"><q>{one}</q><span>vs.</span><q>{two}</q></div>)}
      <p>Both accounts are retained for clarification.</p>
    </section>}
    <section className="result-section"><h3><Shield size={19} /> Evidence passport</h3>
      {!result.evidence.length && <p>No claim-level evidence could be extracted.</p>}
      {result.evidence.length > 0 && <details className="evidence intelligence">
        <summary>Evidence Intelligence Graph</summary>
        <div className="graph" aria-label="Evidence connections">
          <div className="graph-group"><strong>Input sources</strong><p>{[...new Set(result.evidence.map(item => item.source_type))].join(' · ')}</p></div>
          <div className="graph-group"><strong>Evidence</strong><div className="actions">
            {result.evidence.map((item, index) => <button key={item.evidence_id ?? index} className="secondary"
              aria-pressed={node === index} onClick={() => setNode(index)}>{item.kind?.replaceAll('_', ' ') ?? 'Claim'} {index + 1}</button>)}
          </div></div>
          <div className="graph-group"><strong>Assessment and actions</strong><p>{categories[result.category]} · {severityLabels[result.priority]} severity</p>
            <p>{result.conflicts.length} reported conflicts · {result.checklist.length} sourced safety actions</p></div>
        </div>
        {selectedEvidence && <div className="evidence-details" aria-live="polite">
          <strong>{selectedEvidence.claim}</strong><blockquote>{selectedEvidence.excerpt || 'No matching excerpt'}</blockquote>
          <p>{selectedEvidence.source_type} · {states[selectedEvidence.state]}</p>
          <p>{selectedEvidence.explanation}</p>
          {relatedAction && <p>{relatedAction.text} <a href={relatedAction.url}>{relatedAction.source}</a></p>}
        </div>}
      </details>}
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
      {result.warnings.length > 0 && <ul>{result.warnings.map(item => <li key={item.external_id}><a href={item.url}>{item.headline}</a> · {item.authority}</li>)}</ul>}
      {sourceIncomplete ? <p>Verification is incomplete. Check the <a href="https://sachet.ndma.gov.in/">official NDMA portal</a> for current warnings.</p>
        : result.warnings.length === 0 && result.feed_state !== 'not_applicable' && <p>The checked sample contained no matching area warning. Check the <a href="https://sachet.ndma.gov.in/">official NDMA portal</a> for current warnings.</p>}
    </section>
    <details className="result-section"><summary>Resources and report details</summary>
      <p><a href="tel:112">India emergency services · 112</a></p>
      <p>Local facility availability and routes are unverified.</p>
      {result.missing.length > 0 && <><h3>Missing details</h3><ul>{result.missing.map(item => <li key={item}>{item}</li>)}</ul></>}
      {result.answers && result.answers.length > 0 && <><h3>Saved clarifications</h3><ul>{result.answers.map(item =>
        <li key={item.question}>{item.question === 'danger' ? 'Immediate danger' : 'Location'} · {item.answer}</li>)}</ul></>}
    </details>
    <section className="result-section"><h3>Action packet</h3>
      <p>Preview the redacted packet before copying or sharing.</p>
      <div className="actions"><button className="secondary" onClick={() => void prepare()}><Share2 size={16} /> Preview packet</button>
        {!synthetic && <button className="secondary" onClick={() => onEdit(result)}>{result.state === 'NEEDS_RETRY' ? 'Retry analysis' : 'Correct report'}</button>}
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
