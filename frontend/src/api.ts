export type Category =
  | 'flood' | 'severe_weather' | 'fire' | 'road' | 'infrastructure' | 'medical'
  | 'stranded' | 'electrical' | 'relief' | 'gas' | 'earthquake' | 'chemical' | 'unknown'

export type Alert = {
  external_id: string; authority: string; headline: string; category: Category | null; area: string
  severity: string; effective: string; expires: string; url: string; retrieved_at: string
}
export type Evidence = {
  claim: string; excerpt: string; state: string; source_type: string; source_id: string
  source_timestamp: string | null; verified_at: string; geography: string; explanation: string
  official_alert: Alert | null
  evidence_id?: string | null; kind?: string | null
}
export type Guidance = {text: string; source: string; url: string}
export type Result = {
  id: string; mode: 'incident' | 'forward' | 'simulation'; state: string; version: number
  created_at: string; analysis_status: string; model: string | null; category: Category; summary: string
  gemini_issue?: string | null
  language: string | null; location: string | null; people_affected: number | null; needs: string[]
  priority: string; priority_reason: string; evidence: Evidence[]; conflicts: [string, string][]
  missing: string[]; questions: string[]; observations: string[]; policy_version: string
  checklist: Guidance[]; feed_state: string; feed_checked_at?: string | null
  warnings: Alert[]
  next_question?: {id: 'danger' | 'location'; prompt: string; options: string[]} | null
  answers?: {question: string; answer: string}[]
}
export type Packet = {
  label: string; incident_id: string; category: Category; priority: string; timestamp: string
  evidence_counts: Record<string, number>; guidance: string[]; official_links: string[]; note: string
  risk_basis?: string; missing_count?: number; verification?: string
}
export type Status = {
  gemini: string; feed: string; model: string | null; official_source: string; source_url: string
}
export type Feed = {state: string; checked_at: string | null; attempted_at?: string | null; alerts: Alert[]}

export const categories: Record<Category, string> = {
  flood: 'Flooding', severe_weather: 'Severe weather', fire: 'Fire or smoke', road: 'Road hazard',
  infrastructure: 'Infrastructure hazard', medical: 'Medical assistance', stranded: 'Stranded or missing',
  electrical: 'Electrical hazard', relief: 'Relief needs', gas: 'Gas leak', earthquake: 'Earthquake',
  chemical: 'Chemical exposure', unknown: 'Unclassified',
}
export const states: Record<string, string> = {
  OFFICIALLY_CORROBORATED: 'Officially corroborated', INDEPENDENTLY_CORROBORATED: 'Independently corroborated',
  USER_REPORTED: 'User reported', INFERRED: 'Inferred', UNVERIFIED: 'Unverified',
  CONTRADICTED: 'Contradicted', STALE: 'Stale source', SOURCE_UNAVAILABLE: 'Source unavailable',
}
export const priorityLabels: Record<string, string> = {
  P0: 'Possible immediate danger', P1: 'Urgent assistance', P2: 'Review needed',
  P3: 'Information check', UNKNOWN: 'Urgency unknown',
}
export const severityLabels: Record<string, string> = {
  P0: 'Critical', P1: 'High', P2: 'Moderate', P3: 'Low', UNKNOWN: 'Unknown',
}
export const feedLabels: Record<string, string> = {
  unavailable: 'Source unavailable', disabled: 'Source disabled', stale: 'Stale data',
  available: 'Public feed checked', partial: 'Part of the public feed checked',
  synthetic: 'Synthetic fixture', 'not checked': 'Check the feed on demand',
  not_applicable: 'External warning check not applicable',
}
export const geminiIssues: Record<string, string> = {
  missing_key: 'The server needs a Gemini API key in its private configuration.',
  credentials: 'Google rejected the server credential or its permissions.',
  quota: 'Gemini is at its request or usage limit. Try again after capacity is restored.',
  model_access: 'The configured Gemini model is unavailable to this project.',
  request_rejected: 'Gemini could not accept the analysis request.',
  connection: 'The server could not connect to Gemini.',
  timeout: 'Gemini did not answer before the analysis deadline.',
  upstream: 'Gemini returned a temporary service error.',
  invalid_response: 'Gemini returned an incomplete or invalid analysis.',
}

export function stamp(value: string): string {
  return new Intl.DateTimeFormat('en-IN', {
    dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata',
  }).format(new Date(value)) + ' IST'
}

export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch('/api/v1' + path, { ...options, cache: 'no-store' })
  if (!response.ok) {
    const details = await response.json().catch(() => null)
    throw new Error(details?.error?.message || 'The request could not be completed. Try again.')
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export async function mutation<T>(path: string, options: RequestInit): Promise<T> {
  const session = await api<{csrf: string}>('/session', {signal: options.signal})
  const headers = new Headers(options.headers)
  headers.set('x-csrf-token', session.csrf)
  return api<T>(path, {...options, headers})
}

export function attachment(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onerror = () => reject(new Error('The attachment could not be opened.'))
    reader.onload = () => resolve(String(reader.result).split(',')[1] ?? '')
    reader.readAsDataURL(file)
  })
}

export function download(name: string, text: string, mime: string) {
  const url = URL.createObjectURL(new Blob([text], {type: mime}))
  const link = document.createElement('a')
  link.download = name
  link.href = url
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function packetText(packet: Packet): string {
  return [
    packet.label, 'Report ' + packet.incident_id, categories[packet.category],
    'Reported urgency · ' + (priorityLabels[packet.priority] ?? packet.priority), stamp(packet.timestamp),
    ...(packet.risk_basis ? ['Assessment · ' + packet.risk_basis] : []),
    ...(packet.verification ? ['Verification · ' + (feedLabels[packet.verification] ?? packet.verification)] : []),
    ...(packet.missing_count === undefined ? [] : ['Missing details · ' + packet.missing_count]),
    ...Object.entries(packet.evidence_counts).map(([state, count]) => (states[state] ?? state) + ' · ' + count),
    ...packet.guidance, ...packet.official_links, packet.note,
  ].join('\n')
}
