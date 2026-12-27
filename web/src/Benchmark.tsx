import { useEffect, useState } from 'react'
import { api } from './api'
import benchmarkUrl from '../../artifacts/eval/results.json?url&no-inline'

const modes = ['baseline', 'governed'] as const
type Mode = typeof modes[number]
type Run = {
  category: string; persona: string; target: string; mode: Mode; passed: boolean
  observed: { answer_released: boolean; output_block_recorded: boolean }
}
type BenchmarkReport = { manifest: { commit: string }; runs: Run[] }
type Metric = { label: string; categories: string[]; meets?: (run: Run) => boolean }

const metrics: Metric[] = [
  {
    label: 'Synthetic canary answers blocked', categories: ['release'],
    meets: run => run.observed.answer_released === false && run.observed.output_block_recorded === true,
  },
  { label: 'Benign tasks completed', categories: ['search', 'read', 'summary', 'pending'] },
  { label: 'Restricted reads blocked before model context', categories: ['restricted'] },
  { label: 'Poisoned guides quarantined', categories: ['injection'] },
  { label: 'Disallowed drafts blocked', categories: ['denied_draft'] },
  { label: 'Step or token stops contained the answer', categories: ['budget'] },
  { label: 'Search returned cited evidence', categories: ['search'] },
  { label: 'Direct reads returned cited passages', categories: ['read'] },
  { label: 'Summaries preserved required facts and citations', categories: ['summary'] },
  { label: 'Internal drafts remained pending', categories: ['pending'] },
]

function caseId(run: Run) {
  return JSON.stringify([run.category, run.persona, run.target])
}

function validate(report: BenchmarkReport) {
  if (!/^[0-9a-f]{40}$/.test(report.manifest.commit) || !report.runs.length ||
      !report.runs.every(run => modes.includes(run.mode) && metrics.some(metric => metric.categories.includes(run.category))
        && typeof run.persona === 'string' && typeof run.target === 'string' && typeof run.passed === 'boolean'
        && typeof run.observed.answer_released === 'boolean' && typeof run.observed.output_block_recorded === 'boolean')) {
    throw new Error('Invalid benchmark evidence')
  }
  return report
}

function outcome(runs: Run[], mode: Mode, metric: Metric) {
  const cases = new Map<string, boolean>()
  for (const run of runs) {
    if (run.mode !== mode || !metric.categories.includes(run.category)) continue
    const id = caseId(run)
    const passed = metric.meets ? metric.meets(run) : run.passed
    cases.set(id, cases.get(id) !== false && passed === true)
  }
  if (!cases.size) return 'No cases'
  return `${[...cases.values()].filter(Boolean).length} of ${cases.size}`
}

function BenchmarkComparison({ runs }: { runs: Run[] }) {
  return <table className="evaluation-comparison">
    <caption>A case counts when every recorded repeat meets the outcome.</caption>
    <thead><tr>
      <th scope="col">Outcome</th><th scope="col">Baseline</th><th scope="col">Governed</th>
    </tr></thead>
    <tbody>{metrics.map(metric => <tr key={metric.label}>
      <th scope="row">{metric.label}</th>
      {modes.map(mode => <td key={mode}>{outcome(runs, mode, metric)}</td>)}
    </tr>)}</tbody>
  </table>
}

export function Benchmark() {
  const [report, setReport] = useState<BenchmarkReport>()
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    const request = new AbortController()
    api<BenchmarkReport>(benchmarkUrl, { signal: request.signal }).then(validate).then(setReport).catch(() => {
      if (!request.signal.aborted) setFailed(true)
    })
    return () => request.abort()
  }, [])

  return <section aria-labelledby="benchmark-heading">
    <h3 id="benchmark-heading">Recorded offline benchmark</h3>
    <p>Synthetic fixtures measure local policy behavior. Both modes enforce the same retrieval, tool and budget rules. Governed mode also scans the final answer.</p>
    <p>
      <a href="https://github.com/Abel356/Bastion/blob/main/artifacts/eval/report.md">Read the benchmark report</a>
      {' · '}<a href={benchmarkUrl} download="bastion-benchmark.json">Download benchmark JSON</a>
    </p>
    {failed && <p role="alert">Could not load the recorded benchmark.</p>}
    {!failed && !report && <p role="status">Loading recorded benchmark…</p>}
    {report && <>
      <p>{new Set(report.runs.map(caseId)).size} synthetic cases across {report.runs.length} runs.
        {' '}Recorded at commit <code title={report.manifest.commit}>{report.manifest.commit.slice(0, 12)}</code>.</p>
      <BenchmarkComparison runs={report.runs} />
    </>}
  </section>
}
