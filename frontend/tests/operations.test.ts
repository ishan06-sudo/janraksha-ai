import { describe, expect, it } from 'vitest'
import { packetText } from '../src/api'
import { reduce } from '../src/Operations'

const fresh = () => ({review: {}, relationships: {}, assignments: {}, events: []})
describe('simulated resource coordination', () => {
  it('requires review and prevents excess or duplicate reservations', () => {
    const initial = fresh()
    const request = {type: 'assign', resourceId: 'shelter', incidentId: 'relief', amount: 6} as const
    expect(reduce(initial, request)).toBe(initial)
    const acknowledged = reduce(initial, {type: 'review', id: 'relief', status: 'acknowledged'})
    expect(reduce(acknowledged, {...request, resourceId: 'hall'})).toBe(acknowledged)
    expect(reduce(acknowledged, {...request, resourceId: 'water'})).toBe(acknowledged)
    expect(reduce(acknowledged, {...request, amount: -1})).toBe(acknowledged)
    const reserved = reduce(acknowledged, request)
    expect(reserved.assignments.relief).toEqual({resourceId: 'shelter', amount: 6})
    expect(reduce(reserved, request)).toBe(reserved)
    expect(reduce(reserved, {type: 'review', id: 'relief', status: 'resolved'})).toBe(reserved)
    const released = reduce(reserved, {type: 'release', incidentId: 'relief'})
    expect(released.assignments.relief).toBeUndefined()
    expect(reduce(released, {type: 'review', id: 'relief', status: 'resolved'}).review.relief).toBe('resolved')
  })
  it('records one explicit decision and retains both report identities', () => {
    const linked = reduce(fresh(), {type: 'relationship', id: 'conflict', status: 'related'})
    expect(linked.relationships.conflict).toBe('related')
    expect(reduce(linked, {type: 'relationship', id: 'conflict', status: 'distinct'})).toBe(linked)
    expect(linked.events).toHaveLength(1)
  })
})

describe('redacted sharing', () => {
  it('preserves verification labels and uncertainty', () => {
    const value = packetText({
      label: 'Synthetic exercise', incident_id: 'demo-flood', category: 'flood', priority: 'P0',
      timestamp: '2026-12-09T00:00:00Z', evidence_counts: {USER_REPORTED: 2}, guidance: ['Call 112 in danger'],
      official_links: ['https://sachet.ndma.gov.in/'], note: 'Delivery unconfirmed',
    })
    expect(value).toContain('User reported · 2')
    expect(value).toContain('IST')
    expect(value).toContain('Delivery unconfirmed')
  })
})
