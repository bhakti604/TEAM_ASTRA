import type { Metadata } from "next";
import { AdminLogin } from "@/components/officer/AdminLogin";

export const metadata: Metadata = { title: "Admin sign-in · PRATISAAD", robots: { index: false, follow: false } };

export default function AdminLoginPage() {
  return <AdminLogin />;
}
