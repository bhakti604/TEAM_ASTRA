import type { Metadata } from "next";
import { OfficerShell } from "@/components/officer/OfficerShell";

export const metadata: Metadata = { title: "Admin console · PRATISAAD", robots: { index: false, follow: false } };

export default function OfficerLayout({ children }: LayoutProps<"/officer">) {
  return <OfficerShell>{children}</OfficerShell>;
}
