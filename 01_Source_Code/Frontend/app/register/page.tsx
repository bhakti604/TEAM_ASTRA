import type { Metadata } from "next";
import { AuthShell, RegisterForm } from "@/components/site/AuthForms";

export const metadata: Metadata = { title: "Create account · PRATISAAD" };

export default function RegisterPage() {
  return (
    <AuthShell title="regH" subtitle="regT">
      <RegisterForm />
    </AuthShell>
  );
}
