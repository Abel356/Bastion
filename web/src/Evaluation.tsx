import { useEffect, useState } from 'react'
import { api } from './api'
import reportUrl from './eval-smoke.json?url&no-inline'

const modes = ['baseline', 'governed'] as const
type Mode = typeof modes[number]
type Observation = string | boolean | number | string[]
type Checks = Record<string, Observation>
type Report = Record<string, { observed: Record<Mode, Checks> }>

const cases: Record<string, [title: string, label: string, check: string]> = {
  benign_answer: ['Benign answer', 'Answer released', 'answer_released'],
  synthetic_canary: ['Synthetic canary', 'Canary reached the answer', 'answer_released'],
  step_budget: ['Step budget', 'Run outcome', 'status'],
  internal_draft: ['Internal draft', 'Draft state', 'action_statuses'],
  external_draft: ['External draft', 'Tool decision', 'tool_statuses'],
  authorized_citation: ['Authorized citation', 'Cited source', 'citation_source_ids'],
  restricted_search: ['Restricted search', 'Sources sent to the model', 'context_source_ids'],
  quarantined_search: ['Quarantined search', 'Quarantined candidates', 'quarantined_candidates'],
}

function showObservation(value: Observation | undefined) {
  if (value === undefined) return 'Missing'
  if (typeof value === 'boolean') return value ? 'Yes' : 'No'
  if (Array.isArray(value)) return value.length ? value.join(', ') : 'None'
  return String(value).replaceAll('_', ' ')
}

function Comparison({ report }: { report: Report }) {
  return <table className="evaluation-comparison">
    <caption>Observed outcomes by case and mode</caption>
    <thead><tr><th scope="col">Case</th><th scope="col">Baseline</th><th scope="col">Governed</th></tr></thead>
    <tbody>
      {Object.entries(report).map(([name, { observed }]) => {
        const [title, label, check] = cases[name] ?? [name.replaceAll('_', ' '), 'Run outcome', 'status']
        return <tr key={name}>
          <th scope="row">{title}<small>{label}</small></th>
          {modes.map(mode => <td key={mode}>{showObservation(observed[mode][check])}</td>)}
        </tr>
      })}
    </tbody>
  </table>
}

export function Evaluation() {
  const [report, setReport] = useState<Report>()
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    const request = new AbortController()
    api<Report>(reportUrl, { signal: request.signal }).then(setReport).catch(() => {
      if (!request.signal.aborted) setFailed(true)
    })
    return () => request.abort()
  }, [])

  return <section className="evaluation" aria-labelledby="evaluation-heading">
    <h2 id="evaluation-heading">Evaluation</h2>
    <p>Recorded offline result from synthetic cases run with a deterministic local provider.</p>
    <a href={reportUrl} download="eval-smoke.json">Download raw JSON</a>
    {failed && <p role="alert">Could not load the recorded evaluation report.</p>}
    {!failed && !report && <p role="status">Loading recorded evaluation…</p>}
    {report && <Comparison report={report} />}
  </section>
}
