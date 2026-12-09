import {
  Activity, ArrowDownRight, ArrowLeft, ArrowRight, ArrowUpRight, AudioLines, ChevronRight, CircleHelp,
  FileText, FlaskConical, ImagePlus, Info, LayoutGrid, LockKeyhole, MapPin, MessageSquareText, Phone,
  Radar, Radio, ShieldCheck, TriangleAlert, Waves, X,
} from 'lucide-react'
import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { api, attachment, feedLabels, mutation } from './api'
import type { Feed, Guidance, Result, Status } from './api'
import { ResultView } from './ResultView'

const Operations = lazy(() => import('./Operations'))
const pages = [
  ['report', 'Report an incident', MessageSquareText],
  ['verify', 'Check a forward', ShieldCheck],
  ['operations', 'Operations demo', LayoutGrid],
  ['trust', 'Trust centre', CircleHelp],
] as const
type Page = typeof pages[number][0] | 'incident'

const samples = [
  {id: 'flood', title: 'Rising floodwater', description: 'A mixed-language distress report', icon: Waves, color: 'blue'},
  {id: 'photo', title: 'Waterlogged road', description: 'A report with a visual observation', icon: ImagePlus, color: 'green'},
  {id: 'forward', title: 'Dam collapse rumour', description: 'An urgent, unverified forward', icon: Radio, color: 'amber'},
  {id: 'conflict', title: 'Conflicting accounts', description: 'Two different reports of the same place', icon: Radio, color: 'amber'},
  {id: 'relief', title: 'Shelter and water', description: 'A community relief request', icon: MapPin, color: 'green'},
] as const

function route(): [Page, string] {
  const [page, id = ''] = location.hash.slice(1).split('/')
  if (page === 'incident' && /^[a-f0-9]{32}$/.test(id)) return ['incident', id]
  return [pages.find(([key]) => key === page)?.[0] ?? 'report', '']
}

function Emergency() {
  return <div className="emergency">
    <div className="emergency-copy"><span className="danger-icon"><TriangleAlert size={22} /></span>
      <div><strong>Is anyone in immediate danger?</strong>
        <p>Call India’s emergency number for police, fire or ambulance.</p>

<p lang="hi">
  तत्काल खतरे में 112 पर कॉल करें।
</p>

<p lang="or">
  ତୁରନ୍ତ ବିପଦରେ ୧୧୨ ନମ୍ବରକୁ ଫୋନ୍ କରନ୍ତୁ।
</p>

<p lang="bn">
  তাৎক্ষণিক বিপদে ১১২ নম্বরে ফোন করুন।
</p></div></div>
    <a href="tel:112" className="emergency-call"><Phone size={17} /> Call 112 <ArrowUpRight size={16} /></a>
  </div>
}

function Trust() {
  const [status, setStatus] = useState<Status | null>(null)
  const [feed, setFeed] = useState<Feed | null>(null)
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState('')
  useEffect(() => { void api<Status>('/system/status').then(setStatus).catch(() => setNote('System status is unavailable.')) }, [])
  async function check() {
    setBusy(true)
    setNote('')
    try { setFeed(await api<Feed>('/official-alerts')) }
    catch (err) { setNote(err instanceof Error ? err.message : 'The source check failed.') }
    finally { setBusy(false) }
  }
  return <section className="trust-grid">
    <article className="card trust-card">
      <ShieldCheck className="accent" size={28} /><h2>How claims are checked</h2>
      <p>Gemini structures the report into individual claims. The server checks that each excerpt traces back to a supplied source.</p>
      <p>Current official warnings can corroborate an area warning when its hazard, stated area and date match. Individual people, road conditions and forwarded instructions need their own evidence.</p>
      <p>Guidance comes from a versioned safety policy. The workspace has no dispatch or public alerting connection.</p>
      <a className="text-link" href="/offline.html">Open static safety guidance <ArrowUpRight size={16} /></a>
    </article>
    <article className="card trust-card">
      <Radar className="accent" size={28} /><h2>Sources and availability</h2>
      <dl className="status-list"><div><dt>Gemini</dt><dd>{status ? status.model ?? 'Key required' : 'Status pending'}</dd></div>
        <div><dt>NDMA SACHET</dt><dd>{feedLabels[feed?.state ?? status?.feed ?? 'not checked']}</dd></div></dl>
      <button className="secondary" onClick={() => void check()} disabled={busy}>{busy ? 'Checking…' : 'Check official alert feed'}</button>
      {note && <p role="alert">{note}</p>}
      {feed && <p role="status">{['unavailable', 'disabled'].includes(feed.state)
        ? 'The public alert feed could not be checked. Open the official portal for current warnings.'
        : feed.alerts.length + ' active CAP entries in the sampled response. A feed sample never establishes that an area is safe.'}</p>}
      {feed?.alerts.slice(0, 5).map(item => <p key={item.external_id + item.area + item.headline}>
        <a href={item.url}>{item.headline}</a><br /><small>{item.area} · {item.authority}</small></p>)}
      <p><a className="text-link" href="https://sachet.ndma.gov.in/CapFeed">Go to the official NDMA portal <ArrowUpRight size={16} /></a></p>
    </article>
    <article className="card trust-card">
      <LockKeyhole className="accent" size={28} /><h2>Private by design</h2>
      <p>Submit synthetic examples here. Analysis sends the supplied input to Gemini after you consent. Raw attachments are processed in memory. Provider retention is governed by Google’s Gemini terms.</p>
      <p>Extracted report details stay within your private browser session for up to 24 hours. You can delete a report from its result page. Shared packets omit raw report content, private locations and excerpts.</p>
      <a className="text-link" href="https://ai.google.dev/gemini-api/terms">Gemini API terms <ArrowUpRight size={16} /></a>
    </article>
  </section>
}

export function App() {
  const [earlyActions, setEarlyActions] = useState<Guidance[]>([])
  const [[page, incident], setRoute] = useState(route)
  const [online, setOnline] = useState(navigator.onLine)
  const [text, setText] = useState('')
  const [locationHint, setLocationHint] = useState('')
  const [warningArea, setWarningArea] = useState('')
  const [warningDate, setWarningDate] = useState('')
  const [language, setLanguage] = useState('auto')
  const [channel, setChannel] = useState<'text' | 'photo' | 'voice'>('text')
  const [image, setImage] = useState<File | null>(null)
  const [audio, setAudio] = useState<File | null>(null)
  const [imagePreview, setImagePreview] = useState('')
  const [audioPreview, setAudioPreview] = useState('')
  const [consent, setConsent] = useState(false)
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<Result | null>(null)
  const [edit, setEdit] = useState<Result | null>(null)
  const [adding, setAdding] = useState(false)
  const [demo, setDemo] = useState('')
  const [outage, setOutage] = useState(false)
  const cachedResult = useRef<Result | null>(null)
  const operation = useRef({fingerprint: '', key: ''})
  const controller = useRef<AbortController | null>(null)
  const resultRegion = useRef<HTMLElement>(null)
  const textField = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    const update = () => { setRoute(route()); setMessage('') }
    const connection = () => setOnline(navigator.onLine)
    addEventListener('hashchange', update)
    addEventListener('online', connection)
    addEventListener('offline', connection)
    return () => {
      removeEventListener('hashchange', update)
      removeEventListener('online', connection)
      removeEventListener('offline', connection)
    }
  }, [])

  useEffect(() => {
    if (page !== 'incident') return
    if (cachedResult.current?.id === incident) {
      setResult(cachedResult.current)
      return
    }
    const request = new AbortController()
    setResult(null)
    setBusy(true)
    void api<Result>('/incidents/' + incident, {signal: request.signal})
      .then(setResult)
      .catch((error: Error) => { if (!request.signal.aborted) setMessage(error.message) })
      .finally(() => { if (!request.signal.aborted) setBusy(false) })
    return () => { request.abort(); setBusy(false) }
  }, [page, incident])

  useEffect(() => {
    if (result) resultRegion.current?.focus()
  }, [result])

  useEffect(() => {
    if (!image) { setImagePreview(''); return }
    const url = URL.createObjectURL(image)
    setImagePreview(url)
    return () => URL.revokeObjectURL(url)
  }, [image])

  useEffect(() => {
    if (!audio) { setAudioPreview(''); return }
    const url = URL.createObjectURL(audio)
    setAudioPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [audio])

  function beginEdit(value: Result, additional = false) {
    setEdit(value)
    setAdding(additional)
    if (additional) {
      setText(''); setImage(null); setAudio(null); setLocationHint(''); setChannel('text')
    }
    setResult(null)
    setDemo('')
    setConsent(false)
    operation.current = {fingerprint: '', key: ''}
    location.hash = value.mode === 'forward' ? 'verify' : 'report'
    window.setTimeout(() => textField.current?.focus(), 50)
  }

  function openIncident(value: Result) {
    cachedResult.current = value
    setResult(value)
    setEdit(null)
    setAdding(false)
    setDemo('')
    location.hash = 'incident/' + value.id
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (controller.current || !online) return
    if (!consent) { setMessage('Allow Gemini processing before submitting.'); return }
    if (!/[\p{L}\p{N}]/u.test(text) && !image && !audio) {
      setMessage('Describe what happened or add an attachment.')
      textField.current?.focus()
      return
    }
    const request = new AbortController()
    controller.current = request
    setBusy(true)
    setMessage('')
    setEarlyActions([])
    try {
      if (page === 'report' && text.trim()) {
        await mutation<Guidance[]>('/incidents/triage', {
          method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({text, consent: true}),
          signal: AbortSignal.any([request.signal, AbortSignal.timeout(2000)]),
        }).then(actions => {
          if (controller.current === request) setEarlyActions(actions)
        }).catch(() => {})
      }
      if (request.signal.aborted) throw new Error('Analysis cancelled.')
      const body = JSON.stringify({
        text, location: locationHint, language, consent,
        warning_area: page === 'verify' ? warningArea : '', warning_date: page === 'verify' ? warningDate : '',
        image: image ? await attachment(image) : null,
        audio: audio ? await attachment(audio) : null,
      })
      const mode = page === 'verify' ? 'forward' : 'incident'
      const fingerprint = JSON.stringify([mode, edit?.id, edit?.version, adding, body])
      if (fingerprint !== operation.current.fingerprint) {
        operation.current = {fingerprint, key: crypto.randomUUID()}
      }
      const path = edit ? '/incidents/' + edit.id + (adding ? '/updates' : edit.state === 'NEEDS_RETRY' ? '/retry' : '/clarifications')
        : mode === 'forward' ? '/misinformation/check' : '/incidents/analyze'
      const headers: Record<string, string> = {'Content-Type': 'application/json', 'Idempotency-Key': operation.current.key}
      if (edit) headers['If-Match'] = String(edit.version)
      const value = await mutation<Result>(path, {method: 'POST', headers, body, signal: request.signal})
      openIncident(value)
    } catch (error) {
      setMessage(request.signal.aborted ? 'Stopped waiting. Retry the same report to recover a save that may have finished.'
        : error instanceof Error ? error.message : 'Analysis is unavailable.')
    } finally {
      controller.current = null
      setEarlyActions([])
      setBusy(false)
    }
  }

  async function showDemo(id: string, simulateFailure = outage) {
    if (controller.current) return
    setBusy(true)
    setMessage('')
    try {
      const value = await api<Result>('/demo/scenarios/' + id + '?outage=' + simulateFailure)
      setDemo(id)
      setResult(value)
    } catch (error) { setMessage(error instanceof Error ? error.message : 'The simulation is unavailable.') }
    finally { setBusy(false) }
  }

  function selectFile(kind: 'photo' | 'voice', file: File | undefined) {
    setMessage('')
    if (!file) return
    if (file.size > 3_000_000) { setMessage('Choose a file under 3 MB.'); return }
    const allowed = kind === 'photo' ? /\.(jpe?g|png)$/i : /\.wav$/i
    if (!allowed.test(file.name)) { setMessage(kind === 'photo' ? 'Choose a JPEG or PNG image.' : 'Choose a WAV recording.'); return }
    if (kind === 'photo') setImage(file)
    else setAudio(file)
  }

  async function removeReport(value: Result) {
    try {
      await mutation<undefined>('/incidents/' + value.id, {method: 'DELETE'})
      cachedResult.current = null
      operation.current = {fingerprint: '', key: ''}
      setResult(null)
      setText('')
      setLocationHint('')
      setWarningArea('')
      setWarningDate('')
      setConsent(false)
      setImage(null)
      setAudio(null)
      location.hash = 'report'
    } catch (error) { setMessage(error instanceof Error ? error.message : 'The report could not be deleted.') }
  }

  const forward = page === 'verify'
  const compose = page === 'report' || forward
  const shownResult = page === 'incident' ? result : compose && demo ? result : null
  const title = {
    report: 'From distress to direction.',
    verify: 'Check before you share.',
    operations: 'Emergency operations demo.',
    trust: 'Trust centre.',
    incident: 'Your incident report.',
  }[page]
  const descriptor = {
    report: 'Describe what happened in your own words. Get a structured report, claim checks and clear safety guidance.',
    verify: 'Paste a forwarded warning or add a screenshot. Check what official sources can substantiate.',
    operations: 'Review fictional reports, compare evidence and coordinate simulated relief resources.',
    trust: 'How this prototype handles evidence, safety and your data.',
    incident: 'Review the reported facts, source checks and suggested next steps.',
  }[page]

  return <>
    <a className="skip" href="#main-content" onClick={event => { event.preventDefault(); document.getElementById('main-content')?.focus() }}>Skip to content</a>
    <header className="topbar">
      <div className="topbar-inner">
        <a className="brand" href="#report"><img src="/mark.svg" alt="" width="42" height="42" /><span>JANRAKSHA <span>AI</span></span></a>
        <nav aria-label="Main navigation">{pages.map(([id, name, Icon]) =>
          <a key={id} href={'#' + id} aria-current={page === id || (page === 'incident' && id === 'report') ? 'page' : undefined}>
            <Icon size={16} /> <span>{name}</span></a>)}</nav>
        <a className="header-call" href="tel:112"><Phone size={15} /><span>Emergency 112</span></a>
      </div>
    </header>
    <main id="main-content" tabIndex={-1} className={'workspace ' + (page === 'operations' ? 'workspace-ops' : page === 'incident' ? 'workspace-incident' : '')}>
      <section className="hero">
        <div>
          <div className="eyebrow"><span></span>{page === 'operations' ? 'Synthetic exercise' : 'Emergency intelligence · India'}</div>
          <h1>{title}</h1><p>{descriptor}</p>
        </div>
        <span className={'connection ' + (online ? '' : 'offline')} role="status">
          {online ? 'Browser connection detected' : 'Browser offline'}</span>
      </section>
      {page !== 'incident' && <Emergency />}
      {!online && <div className="banner warning"><Info size={19} /> Online analysis is unavailable. <a href="/offline.html">Open offline safety guidance</a>.</div>}
      {message && <div role="alert" className="banner warning"><TriangleAlert size={19} />{message}</div>}
      {compose && <div className="layout">
        <section className="card report-card">
          <div className="card-heading">
            <span className="section-icon">{forward ? <ShieldCheck size={23} /> : <MessageSquareText size={23} />}</span>
            <div><h2>{adding ? 'Add incident update' : edit ? 'Update your report' : forward ? 'Check a forwarded message' : 'Create an incident report'}</h2>
              <p>{adding ? 'Describe what changed or add new evidence. Previous evidence stays on the report.'
                : edit ? 'Enter the complete corrected report or resupply the original input.' : 'Start with text and add supporting details if available.'}</p></div>
          </div>
          <form onSubmit={submit}>
            <fieldset disabled={busy}>
              <legend className="sr-only">Report input</legend>
              <div className="input-channels" aria-label="Input format">
                <button type="button" aria-pressed={channel === 'text'} onClick={() => setChannel('text')}><FileText size={17} /> Text</button>
                <button type="button" aria-pressed={channel === 'photo'} onClick={() => setChannel('photo')}><ImagePlus size={17} /> Photo{image && <span className="has-file" aria-label="attached" />}</button>
                <button type="button" aria-pressed={channel === 'voice'} onClick={() => setChannel('voice')}><AudioLines size={17} /> Voice{audio && <span className="has-file" aria-label="attached" />}</button>
              </div>
              <div className="field-heading"><label className="label" htmlFor="report-text">
                {forward ? 'What does the message say?' : 'What happened?'}</label>
                {text && <button type="button" className="text-button" onClick={() => setText('')}>Clear text</button>}</div>
              <div className="textarea-wrap">
                <textarea id="report-text" ref={textField} value={text} maxLength={12000}
                  onChange={event => setText(event.target.value)}
                  placeholder={forward ? 'Paste the message or describe the claim…' : 'Example: Water is rising near the bridge. The road is blocked and two people need help…'} />
                <span className="char-count">{text.length.toLocaleString()} / 12,000</span>
              </div>
              {channel !== 'text' && <div className="upload-box">
                <label className="label" htmlFor="attachment">{channel === 'photo' ? 'Add a photo or screenshot' : 'Add a voice recording'}</label>
                <input id="attachment" key={channel} type="file" accept={channel === 'photo' ? 'image/jpeg,image/png' : '.wav,audio/wav'}
                  onChange={event => selectFile(channel, event.target.files?.[0])} />
                <p className="hint">{channel === 'photo' ? 'JPEG or PNG, under 3 MB and up to 8 megapixels.' : 'PCM WAV, under 3 MB and at most 60 seconds.'}</p>
              </div>}
              {(image || audio) && <div className="files">
                {image && <button type="button" onClick={() => setImage(null)} className="token" aria-label={'Remove ' + image.name}><ImagePlus size={15} />{image.name}<X size={14} /></button>}
                {audio && <button type="button" onClick={() => setAudio(null)} className="token" aria-label={'Remove ' + audio.name}><AudioLines size={15} />{audio.name}<X size={14} /></button>}
              </div>}
              {imagePreview && image && <img className="attachment-preview" src={imagePreview} alt="Attached photo preview" />}
              {audioPreview && audio && <audio className="attachment-preview" src={audioPreview} controls preload="metadata" aria-label="Attached voice recording preview" />}
              <div className="form-grid">
                <div><label className="label" htmlFor="location">Location <span>Optional</span></label>
                  <div className="field-icon"><MapPin size={17} /><input id="location" value={locationHint} maxLength={120} onChange={event => setLocationHint(event.target.value)} placeholder="Area or public landmark" /></div></div>
                <div><label className="label" htmlFor="language">Report language</label>
                  <select id="language" value={language} onChange={event => setLanguage(event.target.value)}>
                    <option value="auto">Auto-detect / स्वतः पहचान</option>
<option value="English" lang="en">English (en)</option>
<option value="Hindi" lang="hi">हिन्दी — Hindi (hi)</option>
<option value="Odia" lang="or">ଓଡ଼ିଆ — Odia (or)</option>
<option value="Bengali" lang="bn">বাংলা — Bengali (bn)</option>
<option value="Hinglish">Hinglish — Hindi + English</option>
</select>
<p className="hint">
  Write or speak in your preferred language.
  Structured guidance is primarily in English.
  Local fallback recognition is limited.
</p>
</div>
              </div>
              {forward && <div className="form-grid">
                <div><label className="label" htmlFor="warning-area">Claimed warning area <span>Optional</span></label>
                  <input id="warning-area" value={warningArea} placeholder="Exact district or alert area" maxLength={100} onChange={event => setWarningArea(event.target.value)} /></div>
                <div><label className="label" htmlFor="warning-date">Claimed warning date <span>Optional</span></label>
                  <input id="warning-date" type="date" value={warningDate} onChange={event => setWarningDate(event.target.value)} /></div>
              </div>}
              <label className="consent"><input type="checkbox" checked={consent} onChange={event => setConsent(event.target.checked)} />
                <span>I agree to send this input to Gemini for analysis. <span className="muted-text">Use fictional details and avoid personal information.</span></span></label>
            </fieldset>
            <div className="form-action">
              <button className="primary" type="submit" disabled={busy || !online}><Activity size={18} />
                {busy ? 'Working…' : adding ? 'Save update' : edit ? 'Re-analyze report' : forward ? 'Check this forward' : 'Analyze report'} <ArrowRight size={18} /></button>
              {(text || image || audio || locationHint || warningArea || warningDate || consent) &&
                <button className="secondary" type="button" disabled={busy} onClick={() => {
                  setText(''); setImage(null); setAudio(null); setLocationHint(''); setWarningArea('')
                  setWarningDate(''); setConsent(false); setChannel('text'); setLanguage('auto'); setMessage('')
                }}>Clear all</button>}
              {controller.current && <button type="button" className="secondary" onClick={() => controller.current?.abort()}>Stop waiting</button>}
              <span className="secure"><LockKeyhole size={14} /> Private session</span>
            </div>
            {earlyActions.length > 0 && <section className="result-section" aria-live="polite">
              <h3>Initial safety guidance</h3>
              <ol className="checklist">{earlyActions.map(item => <li key={item.text}>
                <span>{item.text} <a href={item.url}>{item.source}</a></span></li>)}</ol>
            </section>}
          </form>
        </section>
        <aside className="sidebar">
          <section className="card sim-card">
            <div className="small-heading"><div className="section-icon"><FlaskConical size={20} /></div><div>
              <h2>Try a scenario</h2><p>Fictional Odisha flood exercise</p></div></div>
            <div className="scenarios">{samples.slice(0, 3).map(({id, title, description, icon: Icon, color}) =>
              <button key={id} disabled={busy || !online} onClick={() => void showDemo(id)}
                className={demo === id ? 'scenario chosen' : 'scenario'}><span className={'scenario-icon ' + color}><Icon size={19} /></span>
                <span><strong>{title}</strong><small>{description}</small></span><ChevronRight className="chevron" size={17} /></button>)}</div>
            <details className="more-demos"><summary>More scenarios</summary>
              <div className="scenarios">{samples.slice(3).map(({id, title, description, icon: Icon, color}) =>
                <button key={id} className="scenario" disabled={busy || !online} onClick={() => void showDemo(id)}>
                  <span className={'scenario-icon ' + color}><Icon size={19} /></span><span><strong>{title}</strong><small>{description}</small></span><ChevronRight className="chevron" size={17} /></button>)}</div>
              <label className="toggle"><input type="checkbox" checked={outage} disabled={busy} onChange={event => {
                setOutage(event.target.checked)
                if (demo) void showDemo(demo, event.target.checked)
              }} /> Simulate alert-source outage</label>
            </details>
            <a href="#operations" className="text-link">Open operations demo <ArrowRight size={16} /></a>
          </section>
          <section className="card how-card"><div className="small-heading"><div className="section-icon"><ShieldCheck size={20} /></div>
            <div><h2>Evidence first</h2><p>What happens after you submit</p></div></div>
            <ol><li><span>01</span> Structure the report</li><li><span>02</span> Check claims against sources</li><li><span>03</span> Show safety steps and unknowns</li></ol>
            <a href="#trust" className="text-link">How verification works <ArrowUpRight size={16} /></a>
          </section>
        </aside>
      </div>}
      {page === 'operations' && <Suspense fallback={<p role="status">Loading the simulation…</p>}><Operations /></Suspense>}
      {page === 'trust' && <Trust />}
      {page === 'incident' && <a href="#report" className="text-link return-link"><ArrowLeft size={17} /> Reporting workspace</a>}
      {page === 'incident' && busy && <p role="status">Opening your private report…</p>}
      {shownResult && <section className="result-region" tabIndex={-1} ref={resultRegion} aria-label="Analysis result">
        {shownResult.id === 'demo-photo' && <figure className="photo-fixture"><img src="/flood-exercise.jpg" alt="Fictional illustration of floodwater covering a roadway" /><figcaption>Synthetic illustration · Daya Nagar exercise</figcaption></figure>}
        <ResultView result={shownResult} outage={outage} onEdit={beginEdit} onUpdate={value => beginEdit(value, true)}
          onDelete={value => void removeReport(value)} onAnswer={openIncident} />
      </section>}
      <div className="prototype-note"><Info size={16} /><p>This is an unmonitored prototype. In a real emergency, call <a href="tel:112">112</a> directly.</p></div>
    </main>
    <footer><div><span className="footer-brand"><Activity size={17} /> JANRAKSHA AI</span>
      <p>From distress to direction</p><a href="/offline.html">Offline guidance <ArrowDownRight size={15} /></a></div></footer>
  </>
}
