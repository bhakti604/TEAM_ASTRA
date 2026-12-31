// Short plain words for officers. The exact rule and numbers stay visible in the case.
import type { Grievance } from "./officer-api";
import { FAMILY, familyOf } from "./category";

const RULE: Record<string, string> = {
  R0: "Category unknown", R1: "Sensitive", R1B: "Sensitive words", R2: "Policy needs a person", R3: "AI not sure", R4: "Routine",
  R5: "Citizen disputed", R6: "Suspicious text", R9: "Legal claim", R10: "Outside department area", R11: "Local rule", R12: "Policy changed", R13: "Citizen silent", R14: "Not fully understood",
};
export const ruleWord = (rule: string | null) => (rule ? RULE[rule.split("_")[0]] ?? rule : "");
/** One plain sentence per rule. Rules whose own text carries the facts (R10, R11, R12) show that text instead. */
const WHY: Record<string, string> = {
  R0: "No official category fits yet, so a person must choose.", R1: "This category is protected, so a person must decide. It is never closed automatically.",
  R1B: "The words point to a sensitive case, so a person must decide.", R2: "The policy does not allow this category to be handled automatically.",
  R3: "The AI is not sure enough of the category, so a person must check.", R4: "Routine category and the AI is sure enough, so it went straight to the department.",
  R5: "The citizen said the problem is not fixed, so a person must decide.", R6: "The text tries to give the system orders, so a person must read it.",
  R9: "It mentions a legal claim or compensation, which only a person may answer.", R13: "The citizen has not answered, so a person must look at it.", R14: "The complaint could not be fully understood in the chat, so a person must read the citizen's own words.",
};
export const whySentence = (rule: string | null, reason: string | null | undefined) => (rule && WHY[rule.split("_")[0]]) || reason || "The rules have not decided yet.";
export const isProtected = (g: Grievance) => g.sensitive || g.identity_masked || Boolean(g.privacy && g.privacy !== "NORMAL");
/** Protected cases never show what they are about outside the case itself. */
export const shortName = (g: Grievance) => (isProtected(g) ? "Protected" : g.category ? (familyOf(g.category) === "other" ? "Other" : FAMILY[familyOf(g.category)].name.en) : "Unsorted");
export const isOpen = (g: Grievance) => g.status !== "RESOLVED" && g.status !== "CLOSED";
export const placeText = (g: Grievance) => (g.identity_masked ? `${g.taluka ?? "-"} (exact place hidden)` : [g.locality, g.taluka].filter(Boolean).join(", ") || "Place not known");
/** The real registration date and time, in the officer's own time zone. */
export const registered = (g: Grievance) => new Date(g.created_at.endsWith("Z") ? g.created_at : `${g.created_at}Z`).toLocaleString("en-IN", { day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" });
export const isNew = (g: Grievance, now: number) => now - new Date(g.created_at.endsWith("Z") ? g.created_at : `${g.created_at}Z`).getTime() < 24 * 3.6e6;
export const percent = (v: number | null) => (v == null ? "-" : `${Math.round(v * 100)}%`);

export function timeLeft(due: string | null, now: number): { hours: number; text: string } | null {
  if (!due) return null;
  const hours = (new Date(due.endsWith("Z") ? due : `${due}Z`).getTime() - now) / 3.6e6;
  const h = Math.abs(hours), d = Math.floor(h / 24), rest = Math.round(h % 24);
  const text = h < 1 ? "under 1 h" : h < 24 ? `${Math.round(h)} h` : h < 96 && rest && rest < 24 ? `${d} d ${rest} h` : `${Math.round(h / 24)} d`;
  return { hours, text: hours < 0 ? `${text} late` : text };
}
