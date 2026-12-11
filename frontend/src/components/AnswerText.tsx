import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

/**
 * Renders an answer as Markdown (GitHub flavour, so the model's pipe tables work) with [n] citations as clickable chips.
 * The model is asked for plain prose with citations, but it does produce lists, tables and bold text, and a real
 * Markdown parser handles the edge cases (nested lists, escaped characters, inline code) a hand-rolled one did not.
 */
export function AnswerText({ text, onCite }: { text: string; onCite?: (n: number) => void }) {
  // Citations become links to a #cite-n anchor, which the link renderer below turns into chips. A [n] already followed
  // by "(" is a Markdown link the model wrote itself and is left alone.
  const marked = text.replace(/\[(\d{1,2})\](?!\()/g, (_, n: string) => `[${n}](#cite-${n})`)
  return (
    <div className="answer">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          a: ({ href, children }) => {
            const m = /^#cite-(\d{1,2})$/.exec(href ?? '')
            if (m) {
              const n = Number(m[1])
              return (
                <button className="cite" title={`Source ${n}`} onClick={() => onCite?.(n)}>
                  {n}
                </button>
              )
            }
            return <a href={href} target="_blank" rel="noreferrer">{children}</a>
          },
        }}
      >
        {marked}
      </ReactMarkdown>
    </div>
  )
}
