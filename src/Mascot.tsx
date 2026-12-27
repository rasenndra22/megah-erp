import { useEffect, useRef } from 'react'
import './motion.css'

export type Mood = 'idle' | 'happy' | 'sad' | 'hide' | 'think'

const FACETS: [string, string][] = [
  ['50,50 15,92 62,92', '#bfe9dc'], ['50,50 100,50 62,92', '#e9fbf5'], ['100,50 138,92 62,92', '#d3f3e9'],
  ['100,50 150,50 138,92', '#f6fffc'], ['150,50 185,92 138,92', '#aadfcf'], ['15,92 62,92 100,185', '#a5dccb'],
  ['62,92 138,92 100,185', '#dcf7ee'], ['138,92 185,92 100,185', '#8acdb9'],
]
const STARS = [[22, 34, 9], [180, 40, 12], [100, 18, 8], [6, 150, 7], [194, 156, 8]]
const MOUTHS: Record<Mood, string> = {
  idle: 'M90 127 Q100 137 110 127', happy: 'M87 124 Q100 146 113 124 Z', sad: 'M91 134 Q100 125 109 134',
  hide: 'M94 131 Q100 135 106 131', think: 'M94 131 H107',
}
const star = (x: number, y: number, r: number) =>
  `M${x} ${y - r} Q${x} ${y} ${x + r} ${y} Q${x} ${y} ${x} ${y + r} Q${x} ${y} ${x - r} ${y} Q${x} ${y} ${x} ${y - r}Z`

/** Maskot cincin berlian. Matanya mengikuti kursor; `ring={false}` menampilkan berliannya saja untuk ukuran kecil. */
export function Mascot({ mood = 'idle', ring = true, className = '' }: { mood?: Mood; ring?: boolean; className?: string }) {
  const ref = useRef<SVGSVGElement>(null)
  useEffect(() => {
    const look = (event: PointerEvent) => {
      const svg = ref.current
      if (!svg) return
      const box = svg.getBoundingClientRect()
      const x = event.clientX - box.left - box.width / 2
      const y = event.clientY - box.top - box.height / 2
      const far = Math.max(120, Math.hypot(x, y))
      svg.style.setProperty('--look-x', `${(x / far) * 5}px`)
      svg.style.setProperty('--look-y', `${(y / far) * 4}px`)
    }
    window.addEventListener('pointermove', look, { passive: true })
    return () => window.removeEventListener('pointermove', look)
  }, [])
  return (
    <svg ref={ref} className={`mascot ${mood} ${className}`} viewBox={ring ? '0 0 200 296' : '0 6 200 192'} aria-hidden="true">
      {ring && <ellipse className="m-shadow" cx="100" cy="288" rx="46" ry="6" />}
      <g className="m-body">
        {ring && <>
          <circle cx="100" cy="222" r="47" fill="none" stroke="#a87820" strokeWidth="15" />
          <circle cx="100" cy="222" r="47" fill="none" stroke="#e6bb58" strokeWidth="11" />
          <path d="M64 201 A41 41 0 0 0 62 238" fill="none" stroke="#fff0bf" strokeWidth="4" strokeLinecap="round" />
          <path d="M66 154 L88 184 H112 L134 154" fill="none" stroke="#e6bb58" strokeWidth="13" strokeLinecap="round" strokeLinejoin="round" />
        </>}
        <polygon points="50,50 150,50 185,92 100,185 15,92" fill="#0d4a3d" stroke="#0d4a3d" strokeWidth="13" strokeLinejoin="round" />
        {FACETS.map(([points, color]) => <polygon key={points} points={points} fill={color} stroke={color} strokeWidth="1" />)}
        <g className="m-glint"><polygon points="52,50 74,50 40,120 20,98" fill="#fff" /></g>
        <ellipse cx="66" cy="122" rx="7" ry="4.5" fill="#f2a59a" opacity=".75" />
        <ellipse cx="134" cy="122" rx="7" ry="4.5" fill="#f2a59a" opacity=".75" />
        {mood === 'happy' ? (
          <path d="M71 111 Q80 98 89 111 M111 111 Q120 98 129 111" fill="none" stroke="#123a31" strokeWidth="5" strokeLinecap="round" />
        ) : (
          <g className="m-look"><g className="m-blink">
            <ellipse cx="80" cy="107" rx="8" ry="10" fill="#123a31" /><ellipse cx="120" cy="107" rx="8" ry="10" fill="#123a31" />
            <circle cx="83" cy="103" r="3" fill="#fff" /><circle cx="123" cy="103" r="3" fill="#fff" />
          </g></g>
        )}
        {mood === 'sad' && <path d="M68 95 L86 89 M132 95 L114 89" stroke="#123a31" strokeWidth="4" strokeLinecap="round" />}
        <path d={MOUTHS[mood]} fill={mood === 'happy' ? '#123a31' : 'none'} stroke="#123a31" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round" />
        {([['left', 22], ['right', 178]] as const).map(([side, x]) => (
          <g key={side} className={`m-hand ${side}`}>
            <rect x={x - 15} y="118" width="30" height="31" rx="13" />
            <path d={`M${x - 5} 120 V131 M${x + 5} 120 V131`} />
          </g>
        ))}
      </g>
      {STARS.map(([x, y, r], index) => (
        <path key={index} className="m-star" style={{ animationDelay: `${index * 0.55}s` }} d={star(x, y, r)} />
      ))}
    </svg>
  )
}
