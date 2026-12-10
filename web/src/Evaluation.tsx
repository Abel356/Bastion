import reportUrl from './eval-smoke.json?url&no-inline'

export function Evaluation() {
  return <section className="evaluation" aria-labelledby="evaluation-heading">
    <h2 id="evaluation-heading">Evaluation</h2>
    <p>Recorded offline result from synthetic cases run with a deterministic local provider.</p>
    <a href={reportUrl} download="eval-smoke.json">Download raw JSON</a>
  </section>
}
