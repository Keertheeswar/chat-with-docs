import { useRef, type MouseEvent } from 'react'
import { Orb } from './Orb'

interface Props {
  gardenName: string | null
  documents: number
  folders: number
  chats: number
  onKnowledge: () => void
  onAgents: () => void
}

/** The landing screen: two choices, shown one after the other, each a card that tilts in 3D under the pointer. */
export function Home(p: Props) {
  return (
    <div className="home">
      <div className="home-hero">
        <div className="eyebrow">{p.gardenName ? `Garden · ${p.gardenName}` : 'No garden yet'}</div>
        <h1>Chat with your documents</h1>
        <p>Build a knowledge garden, then let an agent answer from exactly the part of it you choose. Every answer cites its passages.</p>
      </div>
      <div className="home-cards">
        <Card3D delay={0} onClick={p.onKnowledge} title="Knowledge Hub" step="01" blurb="Upload PDF, DOCX, TXT or Markdown. Organise into folders with metadata that cascades down to every chunk. See exactly how each file was chunked and masked."
          stats={[[p.documents, 'documents'], [p.folders, 'folders']]} cta="Open the hub" />
        <Card3D delay={220} onClick={p.onAgents} title="RAG Agents" step="02" blurb="Start a chat, pick the folders or files it may read, then ask. Watch retrieval happen stage by stage and open any citation in the original document."
          stats={[[p.chats, 'chats'], [p.documents, 'documents in reach']]} cta="Start chatting" accent />
      </div>
    </div>
  )
}

function Card3D({ title, step, blurb, stats, cta, onClick, delay, accent = false }: { title: string; step: string; blurb: string; stats: [number, string][]; cta: string; onClick: () => void; delay: number; accent?: boolean }) {
  const ref = useRef<HTMLDivElement>(null)
  // Tilt toward the pointer: the card is a plane in a perspective box, rotated a few degrees on both axes.
  const move = (e: MouseEvent<HTMLDivElement>) => {
    const el = ref.current
    if (!el) return
    const r = el.getBoundingClientRect()
    const x = (e.clientX - r.left) / r.width - 0.5
    const y = (e.clientY - r.top) / r.height - 0.5
    el.style.transform = `rotateY(${x * 14}deg) rotateX(${-y * 12}deg) translateZ(12px)`
    el.style.setProperty('--mx', `${(x + 0.5) * 100}%`)
    el.style.setProperty('--my', `${(y + 0.5) * 100}%`)
  }
  const leave = () => { if (ref.current) ref.current.style.transform = '' }
  return (
    <div className="card3d-box" style={{ animationDelay: `${delay}ms` }}>
      <div ref={ref} className={`card3d ${accent ? 'accent' : ''}`} onMouseMove={move} onMouseLeave={leave} onClick={onClick} role="button" tabIndex={0} onKeyDown={(e) => e.key === 'Enter' && onClick()}>
        <div className="shine" />
        <div className="card3d-top">
          <span className="step">{step}</span>
          <Orb size={accent ? '' : 'small'} />
        </div>
        <h2>{title}</h2>
        <p>{blurb}</p>
        <div className="card3d-stats">
          {stats.map(([n, label]) => <div key={label}><b>{n}</b><span>{label}</span></div>)}
        </div>
        <div className="card3d-cta">{cta} →</div>
      </div>
    </div>
  )
}
