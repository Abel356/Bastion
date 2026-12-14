import recording from './incident-response-replay.json'
import { RunSources } from './RunSources'

export function IncidentResponseReplay() {
  return <details className="result">
    <summary>Open recorded incident response</summary>
    <h3>Incident response <span className="status">Recorded run</span></h3>
    <p>Recorded with Bastion’s offline provider using synthetic Acme Systems documents.</p>
    <p>{recording.request}</p>
    <p className="answer">{recording.answer}</p>
    <RunSources citations={recording.citations} />
  </details>
}
