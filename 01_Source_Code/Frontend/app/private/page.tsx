import type { Metadata } from "next";
import { PrivateGate } from "@/components/citizen/PrivateGate";

// A neutral title: it is what the browser history and the tab show.
export const metadata: Metadata = { title: "PRATISAAD", referrer: "no-referrer", robots: { index: true } };

export default function PrivatePage() {
  return <PrivateGate />;
}
