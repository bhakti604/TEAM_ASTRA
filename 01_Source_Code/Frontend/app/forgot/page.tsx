import type { Metadata } from "next";
import { AuthShell, ForgotForm } from "@/components/site/AuthForms";

export const metadata: Metadata = { title: "Reset password · PRATISAAD" };

export default function ForgotPage() {
  return (
    <AuthShell title="forgot" subtitle="forgotT">
      <ForgotForm />
    </AuthShell>
  );
}
