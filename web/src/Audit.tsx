import { useEffect, useState } from 'react'
import { api } from './api'
import { Approvals } from './Approvals'
import type { AuditRun, AuditEvent, Persona } from './types'

const searchMetrics = [
  ['Authorized matches', 'authorized_candidate_count'],
  ['Quarantined', 'quarantined_count'],
  ['Sent to rerank', 'rerank_candidate_count'],
  ['Selected for context', 'context_passage_count'],
] as const

function rerankFallbackMessage(reason: unknown, order: string): string {
  if (reason === 'rate_limited') return `Used ${order} order after Cohere Rerank was rate-limited.`
  if (reason === 'timeout') return `Used ${order} order after reranking timed out.`
  return `Used ${order} order after an invalid rerank response.`
}

function TimelineEvent({ event }: { event: AuditEvent }) {
  const { event_type, payload } = event
  const isSearch = event_type === 'tool_decision' && payload.tool === 'search_documents'
    && typeof payload.authorized_candidate_count === 'number'
  if (!isSearch) {
    return <details><summary>{event_type.replaceAll('_', ' ')}</summary>
      <pre>{JSON.stringify(payload, null, 2)}</pre>
    </details>
  }

  const sources = Array.isArray(payload.source_ids) ? payload.source_ids : []
  const order = payload.candidate_strategy === 'vector' ? 'vector' : 'lexical'
  return <details><summary>Document search</summary>
    <dl className="search-metrics">
      <div><dt>Candidate order</dt><dd>{order === 'vector' ? 'Vector similarity' : 'Lexical'}</dd></div>
      {searchMetrics.map(([label, key]) => <div key={key}>
        <dt>{label}</dt><dd>{String(payload[key])}</dd>
      </div>)}
      {payload.rerank_fallback === true && <div>
        <dt>Rerank fallback</dt>
        <dd>{rerankFallbackMessage(payload.rerank_fallback_reason, order)}</dd>
      </div>}
      <div><dt>Selected source IDs</dt><dd>{sources.length ? sources.join(', ') : 'None'}</dd></div>
    </dl>
  </details>
}

function Timeline({ runId }: { runId: string }) {
  const [events, setEvents] = useState<AuditEvent[]>([])
  const [error, setError] = useState('')
  useEffect(() => { api<AuditEvent[]>(`/api/audit/runs/${runId}/events`).then(setEvents).catch(() => setError('Could not load run details.')) }, [runId])
  return <section><h3>Run timeline</h3>
    {error && <p role="alert">{error}</p>}
    <ol>{events.map(event => <li key={event.sequence}><TimelineEvent event={event} /></li>)}</ol>
  </section>
}

export function Audit({ people }: { people: Persona[] }) {
  const [persona, setPersona] = useState('')
  const [outcome, setOutcome] = useState('')
  const [defense, setDefense] = useState('')
  function clearFilters() {
    setPersona('')
    setOutcome('')
    setDefense('')
  }

  const filters = new URLSearchParams()
  if (persona) filters.set('persona', persona)
  if (outcome) filters.set('outcome', outcome)
  if (defense) filters.set('defense', defense)
  const query = filters.size ? '?' + filters.toString() : ''
  const [revision, setRevision] = useState(0)
  return <section className="audit"><h2>Security audit</h2>
    <div role="group" aria-label="Run filters" className="audit-filters">
    <label>Run persona <select value={persona} onChange={event => setPersona(event.target.value)}>
      <option value="">All personas</option>
      {people.map(person => <option key={person.id} value={person.id}>{person.name}</option>)}
    </select></label>
    <label>Outcome <select value={outcome} onChange={event => setOutcome(event.target.value)}>
      <option value="">All outcomes</option>
      {['completed', 'blocked', 'approval_required', 'budget_exceeded', 'failed'].map(status =>
        <option key={status} value={status}>{status.replaceAll('_', ' ')}</option>)}
    </select></label>
    <label>Defense event <select value={defense} onChange={event => setDefense(event.target.value)}>
      <option value="">All events</option>
      <option value="quarantined">Passage quarantined</option>
      <option value="tool_blocked">Tool blocked</option>
      <option value="output_blocked">Output blocked</option>
      <option value="budget_stopped">Budget stopped run</option>
      <option value="approval_requested">Approval requested</option>
      <option value="action_reviewed">Action reviewed</option>
    </select></label>
      <button type="button" disabled={!query} onClick={clearFilters}>Clear filters</button>
    </div>
    <RunList key={query} query={query} revision={revision} />
    <Approvals onDecision={() => setRevision(current => current + 1)} />
  </section>
}

function RunList({ query, revision }: { query: string; revision: number }) {
  const [runs, setRuns] = useState<AuditRun[]>()
  const reviewRevision = query.includes('defense=action_reviewed') ? revision : 0
  const [error, setError] = useState('')
  const [selected, setSelected] = useState<string>()
  useEffect(() => {
    const request = new AbortController()
    setError('')
    setRuns(undefined)
    api<AuditRun[]>('/api/audit/runs' + query, { signal: request.signal }).then(result => {
      if (!request.signal.aborted) setRuns(result)
    }).catch(() => {
      if (!request.signal.aborted) setError('Could not load recent runs.')
    })
    return () => request.abort()
  }, [query, reviewRevision])
  return <>
    {error && <p role="alert">{error}</p>}
    {!error && <p role="status">{!runs ? 'Loading runs…' : runs.length
      ? `Showing ${runs.length} ${runs.length === 1 ? 'run' : 'runs'}`
      : query ? 'No runs match these filters.' : 'No recent runs.'}</p>}
    <ul>{runs?.map(run => <li key={run.id}><button type="button" aria-pressed={selected === run.id} onClick={() => setSelected(run.id)}>{run.user_id} · {run.status.replaceAll('_', ' ')} · {run.request}</button></li>)}</ul>
    {selected && runs?.some(run => run.id === selected) && <Timeline key={`${selected}:${revision}`} runId={selected} />}
  </>
}
