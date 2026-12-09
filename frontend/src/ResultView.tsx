import { Check, ChevronDown, Clipboard, Download, ExternalLink, ListChecks, Printer, Share2, Shield, TriangleAlert } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, categories, download, feedLabels, geminiIssues, packetText, priorityLabels, stamp, states } from './api'
import type { Packet, Result } from './api'

export function ResultView({result, outage, onEdit, onDelete}: {
  result: Result; outage: boolean; onEdit: (result: Result) => void; onDelete: (result: Result) => void
}) {
  const [packet, setPacket] = useState<Packet | null>(null)
  const [shareNote, setShareNote] = useState('')
  const [confirmDelete, setConfirmDelete] = useState(false)
  useEffect(() => { setPacket(null); setShareNote(''); setConfirmDelete(false) }, [result])
  const synthetic = result.mode === 'simulation'
  const local = result.analysis_status === 'local_fallback'
  const sourceIncomplete = !['available', 'synthetic'].includes(result.feed_state)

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
    </div></header>
    <section className={'priority-panel ' + (result.priority === 'P0' ? 'critical' : '')}>
      <TriangleAlert size={22} />
      <div><h3>{priorityLabels[result.priority]}</h3><p>{result.priority_reason}</p></div>
    </section>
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
      {result.evidence.map((entry, index) => <details key={entry.source_id + index} className="evidence">
        <summary><span>{entry.claim}</span><span className={'state ' + (entry.state === 'OFFICIALLY_CORROBORATED' ? 'corroborated' : '')}>
          {states[entry.state]}</span><ChevronDown size={17} /></summary>
        <div className="evidence-details">
          {entry.excerpt && <blockquote>{entry.excerpt}</blockquote>}
          <p>{entry.explanation}</p>
          <p>Source {entry.source_type} · {entry.source_id} · {entry.geography}</p>
          <p>Source time {entry.source_timestamp ? stamp(entry.source_timestamp) : 'unknown'} · Checked {stamp(entry.verified_at)}</p>
          {entry.official_alert && <a href={entry.official_alert.url}>Official warning <ExternalLink size={14} /></a>}
        </div>
      </details>)}
    </section>
    {(result.missing.length > 0 || result.questions.length > 0) && <section className="result-section"><h3>What still needs clarification</h3>
      <ul>{[...result.missing, ...result.questions].map((item, index) => <li key={index}>{item}</li>)}</ul></section>}
    <section className="result-section"><h3>Safety checklist</h3><ol className="checklist">{result.checklist.map(item =>
      <li key={item.text}><Check size={16} /><span>{item.text} <a href={item.url}>{item.source}</a></span></li>)}</ol>
      <small>Policy {result.policy_version}</small>
    </section>
    <section className="result-section"><h3>Official warnings</h3><p>{feedLabels[result.feed_state] ?? result.feed_state}.
      {result.feed_checked_at && ' Last successful check ' + stamp(result.feed_checked_at) + '.'}</p>
      {result.warnings.length > 0 && <ul>{result.warnings.map(item => <li key={item.external_id}><a href={item.url}>{item.headline}</a> · {item.authority}</li>)}</ul>}
      {sourceIncomplete ? <p>Verification is incomplete. Check the <a href="https://sachet.ndma.gov.in/">official NDMA portal</a> for current warnings.</p>
        : result.warnings.length === 0 && <p>The checked sample contained no matching area warning. Check the <a href="https://sachet.ndma.gov.in/">official NDMA portal</a> for current warnings.</p>}
    </section>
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
