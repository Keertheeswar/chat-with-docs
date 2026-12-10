/** The glowing sphere used as the brand mark and the assistant's avatar. Pure CSS, see .orb in index.css. */
export function Orb({ size = '', thinking = false }: { size?: '' | 'small' | 'big'; thinking?: boolean }) {
  return <div className={`orb ${size} ${thinking ? 'thinking' : ''}`} aria-hidden />
}
