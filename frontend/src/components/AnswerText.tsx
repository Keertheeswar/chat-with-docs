import type { ReactNode } from 'react'

/**
 * Renders an answer: paragraphs, bullet lists, pipe tables, **bold**, and [n] citations as clickable chips.
 * A deliberately tiny renderer: the model is asked for plain prose with citations, so a Markdown library is not needed.
 */
export function AnswerText({ text, onCite }: { text: string; onCite?: (n: number) => void }) {
  const blocks = splitBlocks(text)
  return (
    <div className="answer">
      {blocks.map((block, i) => {
        if (block.kind === 'list') {
          return (
            <ul key={i}>
              {block.lines.map((line, j) => (
                <li key={j}>{inline(line.replace(/^\s*(?:[-*•]|\d+[.)])\s+/, ''), onCite)}</li>
              ))}
            </ul>
          )
        }
        if (block.kind === 'table') {
          const rows = block.lines.filter((l) => !/^\s*\|[\s:|-]+\|\s*$/.test(l)).map((l) => l.trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim()))
          return (
            <table key={i}>
              <thead>
                <tr>{rows[0]?.map((c, j) => <th key={j}>{inline(c, onCite)}</th>)}</tr>
              </thead>
              <tbody>
                {rows.slice(1).map((r, j) => (
                  <tr key={j}>{r.map((c, k) => <td key={k}>{inline(c, onCite)}</td>)}</tr>
                ))}
              </tbody>
            </table>
          )
        }
        return <p key={i}>{inline(block.lines.join(' '), onCite)}</p>
      })}
    </div>
  )
}

type Block = { kind: 'p' | 'list' | 'table'; lines: string[] }

function splitBlocks(text: string): Block[] {
  const blocks: Block[] = []
  let current: Block | null = null
  for (const raw of text.split('\n')) {
    const line = raw.trimEnd()
    if (!line.trim()) {
      current = null
      continue
    }
    const kind: Block['kind'] = /^\s*(?:[-*•]|\d+[.)])\s+/.test(line) ? 'list' : /^\s*\|.*\|\s*$/.test(line) ? 'table' : 'p'
    if (current && current.kind === kind) current.lines.push(line)
    else {
      current = { kind, lines: [line] }
      blocks.push(current)
    }
  }
  return blocks
}

function inline(text: string, onCite?: (n: number) => void): ReactNode[] {
  const out: ReactNode[] = []
  const re = /\[(\d{1,2})\]|\*\*(.+?)\*\*|`([^`]+)`/g
  let last = 0
  let m: RegExpExecArray | null
  let key = 0
  while ((m = re.exec(text)) !== null) {
    if (m.index > last) out.push(text.slice(last, m.index))
    if (m[1] !== undefined) {
      const n = Number(m[1])
      out.push(
        <button key={key++} className="cite" title={`Source ${n}`} onClick={() => onCite?.(n)}>
          {n}
        </button>,
      )
    } else if (m[2] !== undefined) out.push(<strong key={key++}>{m[2]}</strong>)
    else out.push(<code key={key++}>{m[3]}</code>)
    last = m.index + m[0].length
  }
  if (last < text.length) out.push(text.slice(last))
  return out
}
