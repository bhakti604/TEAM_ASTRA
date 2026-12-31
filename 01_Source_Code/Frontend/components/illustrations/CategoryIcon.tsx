import type { Family } from "@/lib/category";

const S = { fill: "none", stroke: "#1c2321", strokeWidth: 2.6, strokeLinecap: "round", strokeLinejoin: "round" } as const;

// 48 px grid, thick dark outline with one accent colour each, so they read at a glance without the word.
const ART: Record<Family, React.ReactNode> = {
  garbage: (<><path d="M13 16h22l-2 26H15z" {...{ ...S, fill: "#e8bd2a" }} /><path d="M9 15h30M19 15v-5h10v5M20 23v12M28 23v12" {...S} /></>),
  water: (<><path d="M6 14h22c6 0 9 4 9 11h-8c0-3-1-4-3-4H6z" {...{ ...S, fill: "#9fd3e8" }} /><path d="M17 14V8M10 7h14" {...S} /><path d="M33 31c3 4 5 6 5 9a5 5 0 0 1-10 0c0-3 2-5 5-9z" {...{ ...S, fill: "#2f8fb5" }} /></>),
  drain: (<><path d="M7 8h34v13H7z" {...{ ...S, fill: "#7f9a6b" }} /><path d="M15 8v13M24 8v13M33 8v13" {...S} /><path d="M7 31c4-4 7-4 11 0s7 4 11 0 8-4 12 0M7 40c4-4 7-4 11 0s7 4 11 0 8-4 12 0" {...S} /></>),
  road: (<><path d="M17 7h14l10 34H7z" {...{ ...S, fill: "#c9c4b6" }} /><path d="M24 11v5M24 21v4" {...S} /><ellipse cx="24" cy="33" rx="9" ry="4" fill="#343d38" stroke="#1c2321" strokeWidth="2" /></>),
  light: (<><path d="M13 42V13c0-4 3-6 7-6h9M8 42h10" {...S} /><path d="M24 7h14l-2 8H26z" {...{ ...S, fill: "#1c2321" }} /><path d="M26 18h10l5 14H21z" fill="#f08c1b" /></>),
  safety: (<><path d="M24 5l16 6v12c0 10-7 16-16 20C15 39 8 33 8 23V11z" {...{ ...S, fill: "#a05c9a" }} /><path d="m17 24 5 5 9-11" {...{ ...S, stroke: "#fff", strokeWidth: 3.4 }} /></>),
  other: (<><path d="M8 9h32v23H22l-9 8v-8H8z" {...{ ...S, fill: "#fff" }} /><path d="M16 17h16M16 24h10" {...S} /></>),
};

export function CategoryIcon({ family, className = "h-12 w-12" }: { family: Family; className?: string }) {
  return <svg viewBox="0 0 48 48" className={className} aria-hidden focusable="false">{ART[family]}</svg>;
}
