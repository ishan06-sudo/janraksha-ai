import { describe, it, expect } from 'vitest'
import { responseOptions } from './api'
import type { Hazard } from './api'

function hazard(
  category: Hazard['category'],
  priority: string,
  needs: string[] = []
): Hazard {
  return {
    id: `hazard-${category}`,
    category,
    subtype: category,
    priority,
    status: 'inferred',
    evidence_ids: [],
    exposure: [],
    escalations: [],
    uncertainty: 'User-reported',
    needs,
  }
}

describe('Resource Recommendation Graph', () => {
  it('recommends rescue for urgent flooding', () => {
    const resources = responseOptions({
      hazards: [hazard('flood', 'P1')],
      needs: [],
    })

    expect(resources.map(item => item.id))
      .toContain('rescue')
  })

  it('prioritizes critical medical assistance', () => {
    const resources = responseOptions({
      hazards: [
        hazard('flood', 'P1', ['rescue']),
        hazard('medical', 'P0', ['medical']),
        hazard('relief', 'P3', ['water']),
      ],
      needs: [],
    })

    expect(resources.map(item => item.id))
      .toEqual(['medical', 'rescue', 'relief'])
  })

  it('preserves resource needs without duplicates', () => {
    const resources = responseOptions({
      hazards: [
        hazard('relief', 'P3', ['water', 'food']),
      ],
      needs: ['water'],
    })

    expect(resources[0].matchedNeeds)
      .toEqual(['water', 'food'])
  })

  it('does not infer rescue from moderate flooding alone', () => {
    const resources = responseOptions({
      hazards: [hazard('flood', 'P2')],
      needs: [],
    })

    expect(resources.map(item => item.id))
      .not.toContain('rescue')
  })

  it('handles empty reports', () => {
    expect(responseOptions({
      hazards: [],
      needs: [],
    })).toEqual([])
  })
})