// Sage hills with trees. Used behind the bus (with a road running to the viewer) and behind the journey road.

function Tree({ x, y, s = 1 }: { x: number; y: number; s?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <path d="M0 0v-46M0-20l12-12M0-28l-10-10" stroke="#3b4d2f" strokeWidth="5" strokeLinecap="round" fill="none" />
      <circle cx="0" cy="-62" r="25" fill="#5f7550" />
      <circle cx="-19" cy="-48" r="15" fill="#5f7550" />
      <circle cx="19" cy="-48" r="15" fill="#566b48" />
    </g>
  );
}

/** Background of the citizen home and the landing page. Fills its (positioned) parent; the road widens to the viewer. */
export function RoadScene({ className = "", besideText }: { className?: string; besideText?: boolean }) {
  return (
    <svg viewBox="0 0 800 520" preserveAspectRatio="xMidYMax slice" className={`absolute inset-0 h-full w-full overflow-visible ${className}`} aria-hidden focusable="false">
      <rect width="800" height="520" fill="#9caf88" />
      <path d="M-1400 300c220-60 420-50 640-14s330 26 480-4 190-14 280-20c90-58 170-52 250-14s170 26 260-14 190-44 290 6v280H-1400z" fill="#879c74" />
      <path d="M-1400 380c260-50 480-40 760-22s450 10 640-28c120-46 210-30 320-4s300 20 480-34v228H-1400z" fill="#768c64" />
      {!besideText && <Tree x={70} y={318} s={0.9} />}
      <Tree x={188} y={332} s={1.15} />
      <Tree x={612} y={330} s={1.1} />
      <Tree x={735} y={306} s={0.85} />
      <path d="M366 300h68l186 220H180z" fill="#343d38" />
      <path d="M366 300h6L212 520h-32zM428 300h6l186 220h-32z" fill="#59635d" />
      <path d="M397 314h6l1 26h-8zM395 356h10l2 38h-14zM391 414h18l4 106h-26z" fill="#fff0a6" />
    </svg>
  );
}

/** Layered hills only, for the journey screens. */
export function Hills({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 400 700" preserveAspectRatio="none" className={`absolute inset-0 h-full w-full ${className}`} aria-hidden focusable="false">
      <rect width="400" height="700" fill="#9caf88" />
      <path d="M0 150c70-46 130 6 210-14s120-60 190-34v598H0z" fill="#93a77e" />
      <path d="M0 330c90 24 150-40 240-26s110 30 160 2v394H0z" fill="#8a9f75" />
      <path d="M0 520c60-34 150-22 220 2s120 10 180-22v200H0z" fill="#7f9469" />
    </svg>
  );
}
