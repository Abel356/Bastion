import { useState } from 'react'
import { Audit } from './Audit'
import { Evaluation } from './Evaluation'
import { Personas } from './Personas'
import { Workspace } from './Workspace'
import { useDemoSession } from './session'

type View = 'workspace' | 'audit' | 'evaluation'

export function App() {
  const session = useDemoSession()
  const [view, setView] = useState<View>('workspace')
  const canAudit = session.current?.role === 'security'
  const activeView = view === 'audit' && !canAudit ? 'workspace' : view
  return <main>
    <header><h1>Bastion</h1><Personas people={session.people} select={session.select} current={session.current?.id ?? ''} busy={session.busy} /></header>
    {session.error && <p role="alert">{session.error}</p>}
    <p className="eyebrow">Acme Systems · {session.provider === 'offline' ? 'Offline demo' : session.provider === 'cohere' ? 'Cohere' : 'Provider unavailable'}</p>
    <nav className="views" aria-label="Demo views">
      <button type="button" aria-pressed={activeView === 'workspace'} onClick={() => setView('workspace')}>Workspace</button>
      {canAudit && <button type="button" aria-pressed={activeView === 'audit'} onClick={() => setView('audit')}>Audit</button>}
      <button type="button" aria-pressed={activeView === 'evaluation'} onClick={() => setView('evaluation')}>Evaluation</button>
    </nav>
    {session.current && <p className="identity">{session.current.name} · {session.current.role.replaceAll('_', ' ')} · Clearance {session.current.clearance}</p>}
    {activeView === 'evaluation' ? <Evaluation />
      : activeView === 'audit' ? <Audit people={session.people} />
      : session.current ? <Workspace key={session.current.id} personaId={session.current.id} />
      : <p>Choose a demo persona to start a governed run.</p>}
  </main>
}
