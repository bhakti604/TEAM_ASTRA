import type { Metadata } from "next";
import { CitizenGate } from "@/components/citizen/CitizenGate";

export const metadata: Metadata = { title: "तक्रार नोंदवा · PRATISAAD", referrer: "no-referrer" };

export default function CitizenPage() {
  return <CitizenGate />;
}
