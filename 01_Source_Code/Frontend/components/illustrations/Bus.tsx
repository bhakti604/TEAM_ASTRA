// The PRATISAAD bus, drawn from the front like the red State Transport buses of Maharashtra. Flat vector, no images.

/** Large bus. `board` is the destination text, `label` the word on the red body, `children` sit inside the windshield
 *  (centre 150,150). Everything is decorative: the element around it carries the accessible name. */
export function PratisaadBus({ board, label, children, className }: {
  board: string;
  label?: string;
  children?: React.ReactNode;
  className?: string;
}) {
  return (
    <svg viewBox="0 0 300 352" className={className} aria-hidden focusable="false">
      <ellipse cx="150" cy="336" rx="132" ry="13" fill="#1c2321" opacity=".35" />
      {/* tyres */}
      <rect x="52" y="292" width="42" height="46" rx="8" fill="#1c2321" />
      <rect x="206" y="292" width="42" height="46" rx="8" fill="#1c2321" />
      {/* mirrors */}
      <path d="M36 96H22M264 96h14" stroke="#1c2321" strokeWidth="7" />
      <rect x="6" y="90" width="20" height="50" rx="6" fill="#1c2321" />
      <rect x="274" y="90" width="20" height="50" rx="6" fill="#1c2321" />
      {/* body, with the shaded side of the roof */}
      <path d="M34 306V46C34 20 50 6 76 6h148c26 0 42 14 42 40v260z" fill="#cd351f" />
      <path d="M240 8c17 4 26 17 26 38v260h-20V30c0-9-2-16-6-22z" fill="#a92918" />
      {/* destination board */}
      <rect x="62" y="22" width="176" height="38" rx="5" fill="#1c2321" />
      <text x="150" y="48" textAnchor="middle" fontSize={board.length > 16 ? 15.5 : 21} fontWeight="700" fill="#ffda55">{board}</text>
      {/* windshield */}
      <rect x="50" y="72" width="200" height="146" rx="14" fill="#fff" />
      <rect x="56" y="78" width="188" height="134" rx="10" fill="#dfe9ee" />
      <path d="M56 176 128 78h36L66 212h-4q-6 0-6-8zM150 212 244 92v44l-58 76z" fill="#eef4f6" />
      {children}
      {/* front: headlights, word, bumper */}
      <circle cx="68" cy="254" r="15" fill="#ffda55" />
      <circle cx="68" cy="254" r="9" fill="#fff0a6" />
      <circle cx="232" cy="254" r="15" fill="#ffda55" />
      <circle cx="232" cy="254" r="9" fill="#fff0a6" />
      {label && <text x="150" y="266" textAnchor="middle" fontSize="38" fontWeight="800" fill="#fff">{label}</text>}
      <rect x="30" y="286" width="240" height="22" rx="7" fill="#fafaf7" />
      <rect x="30" y="299" width="240" height="9" rx="4" fill="#d5dccd" />
    </svg>
  );
}

/** Microphone in its yellow circle, for the windshield. */
export function BusMic({ pulse = true }: { pulse?: boolean }) {
  return (
    <g>
      {pulse && <circle cx="150" cy="145" r="54" fill="#ffda55" className="mic-pulse" />}
      <circle cx="150" cy="145" r="58" fill="#fff" />
      <circle cx="150" cy="145" r="52" fill="#ffda55" />
      <g fill="none" stroke="#1c2321" strokeWidth="6.5" strokeLinecap="round">
        <rect x="139" y="112" width="22" height="40" rx="11" fill="#1c2321" />
        <path d="M127 139a23 23 0 0 0 46 0M150 163v13M137 177h26" />
      </g>
    </g>
  );
}

const TONES = {
  red: { body: "#cd351f", board: "#ffda55", bumper: "#fafaf7" },
  protected: { body: "#1c2321", board: "#ffda55", bumper: "#d5dccd" },
  yellow: { body: "#ffda55", board: "#1c2321", bumper: "#1c2321" },
};

/** Small bus for roads and lists: stays recognisable at 24 px. */
export function MiniBus({ tone = "red", className = "h-10 w-10" }: { tone?: keyof typeof TONES; className?: string }) {
  const t = TONES[tone];
  return (
    <svg viewBox="0 0 48 56" className={className} aria-hidden focusable="false">
      <rect x="8" y="46" width="9" height="9" rx="2.5" fill="#1c2321" stroke="#fff" />
      <rect x="31" y="46" width="9" height="9" rx="2.5" fill="#1c2321" stroke="#fff" />
      <path d="M3 48V11C3 5 7 2 12 2h24c5 0 9 3 9 9v37z" fill={t.body} stroke="#fff" strokeWidth="2" />
      <rect x="10" y="6" width="28" height="6" rx="2" fill={t.board} />
      <rect x="8" y="15" width="32" height="19" rx="4" fill="#eef4f6" />
      <path d="M8 30 20 15h7L12 34h-1q-3 0-3-3z" fill="#fff" />
      <circle cx="11" cy="40" r="3" fill={tone === "yellow" ? "#fff" : "#ffda55"} />
      <circle cx="37" cy="40" r="3" fill={tone === "yellow" ? "#fff" : "#ffda55"} />
      <rect x="3" y="45" width="42" height="4" rx="1.5" fill={t.bumper} />
    </svg>
  );
}
