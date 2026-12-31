// Turns the server's status history into a place on the road. Nothing is guessed: a stop counts as passed only when
// the history contains it, and states between two stops (review, reopened) keep their own official label.
import type { StringKey } from "./i18n";

export const STOPS: StringKey[] = ["ms1", "ms2", "ms3", "ms4", "ms5"];
export type StopState = "done" | "here" | "ahead" | "unrecorded";

export interface Journey {
  /** Place of the bus: 0..4 are the stops, .5 is between two stops. */
  at: number;
  stops: StopState[];
  /** Index of the next stop, or null at the end. */
  next: number | null;
}

/** For lists, where only the current status is known. */
export function placeOf(status: string, reachedDepartment = false): number {
  switch (status) {
    case "IN_REVIEW": return reachedDepartment ? 1.5 : 0.5;
    case "ASSIGNED": return 1;
    case "IN_PROGRESS": return 2;
    case "RESOLVED": return 3;
    case "CLOSED": return 4;
    case "REOPENED": return reachedDepartment ? 1.5 : 0.5;
    default: return 0;
  }
}

export function journeyOf(status: string, timeline: { status: string }[]): Journey {
  const all = timeline.map((x) => x.status);
  // after a dispute the work must be done again: only what happened since then counts for the later stops
  const since = all.slice(all.lastIndexOf("REOPENED") + 1);
  const reached = [true, all.includes("ASSIGNED") || all.includes("IN_PROGRESS"), since.includes("IN_PROGRESS"), status === "RESOLVED" || status === "CLOSED", status === "CLOSED"];
  const at = placeOf(status, reached[1]);
  const stops = reached.map((r, i): StopState => (i === at ? "here" : i > at ? "ahead" : r ? "done" : "unrecorded"));
  return { at, stops, next: at >= 4 ? null : Math.floor(at) + 1 };
}
