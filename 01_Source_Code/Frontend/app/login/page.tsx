import type { Metadata } from "next";
import { AuthShell, LoginForm } from "@/components/site/AuthForms";

export const metadata: Metadata = { title: "Sign in · PRATISAAD" };

export default function LoginPage() {
  return (
    <AuthShell title="welcome" subtitle="welcomeT" officer>
      <LoginForm />
    </AuthShell>
  );
}
