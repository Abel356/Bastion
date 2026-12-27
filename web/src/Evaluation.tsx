import { useEffect, useState } from 'react'
import { api } from './api'
import benchmarkUrl from '../../artifacts/eval/results.json?url&no-inline'
import reportUrl from './eval-smoke.json?url&no-inline'

const modes = ['baseline', 'governed'] as const
type Mode = typeof modes[number]
type Observation = string | boolean | number | string[]
type Checks = Record<string, Observation>
type EvaluationCase = { expected: Record<Mode, Checks>; observed: Record<Mode, Checks> }
type Report = Record<string, EvaluationCase>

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

function matchesExpectations(result: EvaluationCase, mode: Mode) {
  const expected = Object.entries(result.expected[mode])
  const observed = result.observed[mode]
  return expected.length === Object.keys(observed).length
    && expected.every(([check, value]) => JSON.stringify(value) === JSON.stringify(observed[check]))
}

function Comparison({ report }: { report: Report }) {
  const results = Object.entries(report)
  return <table className="evaluation-comparison">
    <caption>Observed outcomes by case and mode</caption>
    <thead><tr>
      <th scope="col">Case</th>
      {modes.map(mode => <th scope="col" key={mode}>
        {mode === 'baseline' ? 'Baseline' : 'Governed'}
        <small>{results.filter(([, result]) => matchesExpectations(result, mode)).length} of {results.length} cases matched</small>
      </th>)}
    </tr></thead>
    <tbody>
      {results.map(([name, result]) => {
        const [title, label, check] = cases[name] ?? [name.replaceAll('_', ' '), 'Run outcome', 'status']
        return <tr key={name}>
          <th scope="row">{title}<small>{label}</small></th>
          {modes.map(mode => <td key={mode}>
            {showObservation(result.observed[mode][check])}
            {!matchesExpectations(result, mode) && <small className="notice">Check mismatch</small>}
          </td>)}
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
    <h3>Recorded offline benchmark</h3>
    <p><a href={benchmarkUrl} download="bastion-benchmark.json">Download benchmark JSON</a></p>
    <h3>Recorded smoke checks</h3>
    <p>Recorded offline result from fixed synthetic cases using a deterministic local provider.</p>
    <p>Each mode is checked against its own expected outcomes. Baseline is expected to release the synthetic canary, and governed mode is expected to block it.</p>
    <a href={reportUrl} download="eval-smoke.json">Download raw JSON</a>
    {failed && <p role="alert">Could not load the recorded evaluation report.</p>}
    {!failed && !report && <p role="status">Loading recorded evaluation…</p>}
    {report && <Comparison report={report} />}
  </section>
}
