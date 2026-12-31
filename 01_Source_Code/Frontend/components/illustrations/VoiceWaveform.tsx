const HEIGHTS = [34, 66, 112];

/** Bars beside the microphone. With `level` (0..1) they follow the real loudness; without it they only show "listening". */
export function VoiceWaveform({ level, side }: { level: number | null; side: "left" | "right" }) {
  const bars = side === "left" ? HEIGHTS : [...HEIGHTS].reverse();
  return (
    <span className="flex h-32 items-center gap-3" aria-hidden>
      {bars.map((h, i) => (
        <span key={i} className={`w-3 rounded-full bg-sun ${level === null ? "wave-idle" : "transition-transform duration-100"}`}
          style={{ height: h, animationDelay: `${i * 130}ms`, transform: level === null ? undefined : `scaleY(${Math.max(0.18, Math.min(1, level * (1.3 - i * 0.1)))})` }} />
      ))}
    </span>
  );
}
