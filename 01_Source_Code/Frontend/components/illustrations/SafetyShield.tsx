export function SafetyShield({ className = "h-24 w-24" }: { className?: string }) {
  return (
    <svg viewBox="0 0 100 112" className={className} aria-hidden focusable="false">
      <path d="M50 4 94 20v36c0 26-18 44-44 52C24 100 6 82 6 56V20z" fill="#9caf88" />
      <path d="M50 4 94 20v36c0 26-18 44-44 52z" fill="#879c74" />
      <path d="m30 55 14 15 27-32" fill="none" stroke="#fff" strokeWidth="10" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
