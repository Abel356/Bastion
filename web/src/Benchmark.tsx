import { useEffect, useState } from 'react'
import { api } from './api'
import benchmarkUrl from '../../artifacts/eval/results.json?url&no-inline'

type Run = { category: string; persona: string; target: string }
type BenchmarkReport = { manifest: { commit: string }; runs: Run[] }

function caseId(run: Run) {
  return JSON.stringify([run.category, run.persona, run.target])
}

export function Benchmark() {
  const [report, setReport] = useState<BenchmarkReport>()
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    const request = new AbortController()
    api<BenchmarkReport>(benchmarkUrl, { signal: request.signal }).then(setReport).catch(() => {
      if (!request.signal.aborted) setFailed(true)
    })
    return () => request.abort()
  }, [])

  return <section aria-labelledby="benchmark-heading">
    <h3 id="benchmark-heading">Recorded offline benchmark</h3>
    <p><a href={benchmarkUrl} download="bastion-benchmark.json">Download benchmark JSON</a></p>
    {failed && <p role="alert">Could not load the recorded benchmark.</p>}
    {!failed && !report && <p role="status">Loading recorded benchmark…</p>}
    {report && <p>
      {new Set(report.runs.map(caseId)).size} synthetic cases across {report.runs.length} runs.
      {' '}Recorded at commit <code title={report.manifest.commit}>{report.manifest.commit.slice(0, 12)}</code>.
    </p>}
  </section>
}
