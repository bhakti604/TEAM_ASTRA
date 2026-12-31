"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError } from "@/lib/api";
import { officerLogin } from "@/lib/officer-api";
import { useSession } from "@/lib/session";
import { field, pill } from "../common/ui";
import { MiniBus } from "../illustrations/Bus";
import { RoadScene } from "../illustrations/Landscape";
import { Icon } from "../site/Icon";

/** Officer sign-in: individual accounts made by an administrator, or the bootstrap administrator. */
export function AdminLogin() {
  const s = useSession("officer");
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (s) router.replace("/officer");
  }, [s, router]);

  return (
    <main className="relative grid min-h-dvh flex-1 place-items-center overflow-hidden bg-brand-700 px-4 py-8">
      <RoadScene />
      <div className="relative w-full max-w-md rounded-3xl bg-white p-6 sm:p-8">
        <div className="flex items-center gap-3">
          <MiniBus tone="protected" className="h-16 w-14" />
          <div>
            <p className="font-bold">प्रतिसाद</p>
            <h1 className="text-2xl font-extrabold">Officer desk</h1>
          </div>
        </div>
        <p className="mt-3 text-muted">For authorised district officers only. Every action is recorded.</p>
        <form className="mt-6 space-y-4" onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          setError(null);
          try {
            await officerLogin(username, password);
          } catch (err) {
            setError(err instanceof ApiError && err.status !== 0 ? err.message : "Cannot reach the server. Please try again.");
          } finally {
            setBusy(false);
          }
        }}>
          <div>
            <label htmlFor="u" className="mb-1.5 block font-bold">Username or email</label>
            <input id="u" autoComplete="username" required value={username} onChange={(e) => setUsername(e.target.value)} className={field} />
          </div>
          <div>
            <label htmlFor="p" className="mb-1.5 block font-bold">Password</label>
            <div className="relative">
              <input id="p" type={show ? "text" : "password"} autoComplete="current-password" required value={password}
                     onChange={(e) => setPassword(e.target.value)} className={`${field} pr-12`} />
              <button type="button" onClick={() => setShow(!show)} aria-label={show ? "Hide password" : "Show password"}
                      className="absolute right-1 top-1/2 grid h-12 w-12 -translate-y-1/2 place-items-center rounded-full hover:bg-mist">
                <Icon name={show ? "eyeOff" : "eye"} className="h-5 w-5" />
              </button>
            </div>
          </div>
          {error && (
            <p role="alert" className="flex items-start gap-2 rounded-2xl bg-danger-50 px-4 py-3 text-sm text-danger-700">
              <Icon name="alert" className="mt-0.5 h-4 w-4 shrink-0" /> {error}
              {password !== password.trim() && ". The password starts or ends with a space. Remove it and try again."}
            </p>
          )}
          <button type="submit" disabled={busy}
                  className={`${pill.dark} min-h-14 w-full text-lg`}>
            {busy ? "Signing in…" : "Sign in"}
          </button>
        </form>
        <p className="mt-4 text-center"><Link href="/" className="inline-flex min-h-11 items-center font-bold text-brand-ink underline underline-offset-4">Back to the citizen site</Link></p>
      </div>
    </main>
  );
}
