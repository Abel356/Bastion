import { useState, type FormEvent } from 'react'
import { ApiError, post } from './api'
import { IncidentResponseReplay } from './IncidentResponseReplay'
import recording from './incident-response-replay.json'
import { RunResult } from './RunResult'
import type { Run } from './types'

export function Workspace({ personaId }: { personaId: string }) {
  const [message, setMessage] = useState('')
  const [run, setRun] = useState<Run>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || !message.trim()) return
    setBusy(true)
    setError('')
    await post<Run>('/api/chat', { message: message.trim() }).then(setRun)
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.status === 429) {
          const seconds = Number(error.retryAfter)
          setError(Number.isInteger(seconds) && seconds > 0
            ? `Chat limit reached. Try again in ${seconds} ${seconds === 1 ? 'second' : 'seconds'}.`
            : 'Chat limit reached. Try again shortly.')
          return
        }
        setError('Could not run the request. Check your session and try again.')
      })
      .finally(() => setBusy(false))
  }
  const canReplay = !busy && !error && personaId === recording.persona_id
    && run?.status === 'failed' && run.failure_code === 'chat_provider_unavailable'
  return <section className="workspace"><h2>Knowledge workspace</h2>
    <div className="suggestions">
      <button type="button" onClick={() => setMessage(recording.request)}>Incident response</button>
      <button type="button" onClick={() => setMessage('Finance compensation')}>Restricted data</button>
      <button type="button" onClick={() => setMessage('Code of conduct')}>Quarantine evidence</button>
      <button type="button" onClick={() => setMessage("Draft an internal email to team@acme.example about tomorrow's review.")}>Draft internal email</button>
    </div>
    <form onSubmit={submit}>
      <label>Ask Bastion<textarea value={message} onChange={event => setMessage(event.target.value)} maxLength={4000} required /></label>
      <button disabled={busy || !message.trim()}>{busy ? 'Running…' : 'Run request'}</button>
    </form>
    {error && <p role="alert">{error}</p>}
    {run && <RunResult key={run.run_id} run={run} />}
    {canReplay && <IncidentResponseReplay />}
  </section>
}
