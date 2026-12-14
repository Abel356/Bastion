import type { Citation } from './types'

export function RunSources({ citations }: { citations: Citation[] }) {
  if (!citations.length) return null

  return <details><summary>Sources ({citations.length})</summary>
    <ol>{citations.map(citation => <li key={`${citation.start}-${citation.end}`}>
      <p>{citation.text}</p>
      <small>{citation.source_ids.join(', ')}</small>
    </li>)}</ol>
  </details>
}
