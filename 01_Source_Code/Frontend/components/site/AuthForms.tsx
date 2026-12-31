"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, useSyncExternalStore } from "react";
import { api, ApiError } from "@/lib/api";
import type { SiteKey } from "@/lib/site-i18n";
import { t } from "@/lib/i18n";
import { nextPath, setSession, useSession } from "@/lib/session";
import { Icon } from "./Icon";
import { LangSwitch, useSite } from "./LangSwitch";
import { useLangChosen } from "@/lib/storage";
import { field, pill, Wordmark } from "../common/ui";
import { LanguageChoice } from "../common/Splash";
import { MiniBus, PratisaadBus } from "../illustrations/Bus";
import { RoadScene } from "../illustrations/Landscape";

/** Which message to show for a failed request, in the page's language. */
function errorKey(e: unknown): SiteKey {
  if (!(e instanceof ApiError)) return "eOther";
  return e.status === 0 ? "eNet" : e.status === 401 ? "eLogin" : e.status === 409 ? "eTaken" : e.status === 429 ? "eMany"
    : e.status === 422 ? "eInput" : e.status === 400 ? "eCode" : e.status === 503 ? "noCodes" : e.status === 502 ? "eSend" : "eOther";
}

export function AuthShell({ title, subtitle, children, officer }: { title: SiteKey; subtitle: SiteKey; children: React.ReactNode; officer?: boolean }) {
  const { s, lang } = useSite();
  const chosen = useLangChosen();
  if (!chosen) return <LanguageChoice />;
  return (
    <div className="grid min-h-dvh flex-1 bg-white lg:grid-cols-[1.1fr_1fr]">
      <aside className="relative hidden overflow-hidden bg-brand-700 p-10 lg:flex lg:flex-col">
        <RoadScene />
        <Link href="/" aria-label="PRATISAAD home" className="relative"><Wordmark sub="Pratisaad" /></Link>
        <h2 className="relative mt-8 text-center text-4xl font-extrabold leading-tight">{s("h1a")} {s("h1b")}</h2>
        <div className="relative flex min-h-0 flex-1 items-end justify-center"><PratisaadBus board={t("board", lang)} className="bus-arrive max-h-[30rem] w-full" /></div>
      </aside>
      <main className="flex flex-col">
        {/* phones: the same landscape as a short header, with the small bus */}
        <div className="relative h-44 overflow-hidden bg-brand-700 lg:hidden">
          <RoadScene />
          <div className="relative flex items-center justify-between gap-2 px-4 pt-[max(0.75rem,env(safe-area-inset-top))]">
            <Link href="/" aria-label="PRATISAAD home" className="flex min-h-11 items-center text-2xl font-extrabold">प्रतिसाद</Link>
            <LangSwitch />
          </div>
          <MiniBus className="bus-arrive absolute bottom-1 left-1/2 -ml-11 h-24 w-22" />
        </div>
        <div className="hidden justify-end p-6 lg:flex"><LangSwitch /></div>
        <div className="mx-auto w-full max-w-md px-5 pb-10 pt-6 lg:my-auto lg:pb-16">
          <h1 className="text-3xl font-extrabold leading-tight">{s(title)}</h1>
          <p className="mt-1.5 text-muted">{s(subtitle)}</p>
          <div className="mt-6">{children}</div>
          {officer && (
            <p className="mt-8 border-t border-line pt-4 text-center">
              <Link href="/officer/login" className="inline-flex min-h-12 items-center gap-2 rounded-full px-4 font-bold text-brand-ink hover:bg-mist"><Icon name="lock" className="h-4 w-4" /> {s("officerLogin")}</Link>
            </p>
          )}
        </div>
      </main>
    </div>
  );
}

function PasswordInput({ value, onChange, autoComplete, id }: { value: string; onChange: (v: string) => void; autoComplete: string; id: string }) {
  const { s } = useSite();
  const [show, setShow] = useState(false);
  return (
    <div className="relative">
      <input id={id} type={show ? "text" : "password"} required value={value} autoComplete={autoComplete}
             onChange={(e) => onChange(e.target.value)} className={`${field} pr-12`} />
      <button type="button" onClick={() => setShow(!show)} aria-label={show ? s("hide") : s("show")}
              className="absolute right-1 top-1/2 grid h-12 w-12 -translate-y-1/2 place-items-center rounded-full text-ink hover:bg-mist">
        <Icon name={show ? "eyeOff" : "eye"} className="h-5 w-5" />
      </button>
    </div>
  );
}

/** ?next=... carried between the sign-in and register pages (empty during server render). */
function useSearch(): string {
  return useSyncExternalStore(() => () => {}, () => window.location.search, () => "");
}

function Label({ htmlFor, children }: { htmlFor: string; children: React.ReactNode }) {
  return <label htmlFor={htmlFor} className="mb-1.5 block font-bold text-ink">{children}</label>;
}

function useRedirectIfSignedIn() {
  const s = useSession("citizen");
  const router = useRouter();
  useEffect(() => {
    if (s) router.replace(nextPath("/citizen"));
  }, [s, router]);
}

function Submit({ busy, children }: { busy: boolean; children: React.ReactNode }) {
  const { s } = useSite();
  return (
    <button type="submit" disabled={busy}
            className={`${pill.red} min-h-14 w-full text-lg`}>
      {busy ? s("wait") : children}
      {!busy && <Icon name="arrow" className="h-5 w-5" />}
    </button>
  );
}

function ErrorBox({ error }: { error: SiteKey | null }) {
  const { s } = useSite();
  return error ? (
    <p role="alert" className="flex items-start gap-2 rounded-2xl bg-danger-50 px-4 py-3 text-sm text-danger-700">
      <Icon name="alert" className="mt-0.5 h-4 w-4 shrink-0" /> {s(error)}
    </p>
  ) : null;
}

export function LoginForm() {
  useRedirectIfSignedIn();
  const search = useSearch();
  const { s } = useSite();
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<SiteKey | null>(null);
  return (
    <form className="space-y-5" onSubmit={async (e) => {
      e.preventDefault();
      setBusy(true);
      setError(null);
      try {
        const r = await api.login(phone, password);
        setSession("citizen", { token: r.token, name: r.user.name, phone_masked: r.user.phone_masked });
      } catch (err) {
        setError(errorKey(err));
      } finally {
        setBusy(false);
      }
    }}>
      <div>
        <Label htmlFor="phone">{s("phone")}</Label>
        <input id="phone" inputMode="numeric" autoComplete="tel" required placeholder={s("phoneHint")}
               value={phone} onChange={(e) => setPhone(e.target.value)} className={field} />
      </div>
      <div>
        <Label htmlFor="password">{s("password")}</Label>
        <PasswordInput id="password" value={password} onChange={setPassword} autoComplete="current-password" />
      </div>
      <ErrorBox error={error} />
      <p className="-mt-2 text-right text-sm"><Link href="/forgot" className="font-bold text-brand-ink underline underline-offset-4">{s("forgot")}</Link></p>
      <Submit busy={busy}>{s("signIn")}</Submit>
      <p className="text-center text-muted">
        {s("newHere")} <Link href={`/register${search}`} className="font-bold text-brand-ink underline underline-offset-4">{s("create")}</Link>
      </p>
    </form>
  );
}

export function RegisterForm() {
  useRedirectIfSignedIn();
  const search = useSearch();
  const { s } = useSite();
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<SiteKey | null>(null);
  return (
    <form className="space-y-5" onSubmit={async (e) => {
      e.preventDefault();
      setError(null);
      if (password.length < 8) return setError("min8");
      setBusy(true);
      try {
        const r = await api.register(name, phone, password);
        setSession("citizen", { token: r.token, name: r.user.name, phone_masked: r.user.phone_masked });
      } catch (err) {
        setError(errorKey(err));
      } finally {
        setBusy(false);
      }
    }}>
      <div>
        <Label htmlFor="name">{s("name")}</Label>
        <input id="name" autoComplete="name" required minLength={2} placeholder={s("name")}
               value={name} onChange={(e) => setName(e.target.value)} className={field} />
      </div>
      <div>
        <Label htmlFor="phone">{s("phone")}</Label>
        <input id="phone" inputMode="numeric" autoComplete="tel" required placeholder={s("phoneHint")}
               value={phone} onChange={(e) => setPhone(e.target.value)} className={field} />
        <p className="mt-1.5 flex items-center gap-1.5 text-xs text-muted"><Icon name="lock" className="h-3.5 w-3.5" /> {s("private")}</p>
      </div>
      <div>
        <Label htmlFor="password">{s("password")}</Label>
        <PasswordInput id="password" value={password} onChange={setPassword} autoComplete="new-password" />
        <p className="mt-1.5 text-xs text-muted">{s("min8")}</p>
      </div>
      <ErrorBox error={error} />
      <Submit busy={busy}>{s("create")}</Submit>
      <p className="text-center text-muted">
        {s("already")} <Link href={`/login${search}`} className="font-bold text-brand-ink underline underline-offset-4">{s("signIn")}</Link>
      </p>
    </form>
  );
}

/** Password reset with a one-time code. Offered only when the server has a real SMS / WhatsApp provider. */
export function ForgotForm() {
  const { s } = useSite();
  const router = useRouter();
  const [ready, setReady] = useState<boolean | null>(null);
  const [step, setStep] = useState<1 | 2>(1);
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<SiteKey | null>(null);
  useEffect(() => {
    api.authOptions().then((o) => setReady(o.phone_codes)).catch(() => setError("eNet"));
  }, []);
  const back = <p className="text-center text-sm"><Link href="/login" className="font-bold text-brand-ink underline underline-offset-4">{s("back")}</Link></p>;
  if (ready === false) return <div className="space-y-5"><p className="rounded-2xl border border-line bg-white p-4">{s("noCodes")}</p>{back}</div>;
  return (
    <form className="space-y-5" onSubmit={async (e) => {
      e.preventDefault();
      setBusy(true);
      setError(null);
      try {
        if (step === 1) {
          await api.sendCode(phone, "reset");
          setStep(2);
        } else {
          const r = await api.resetPassword(phone, code, password);
          setSession("citizen", { token: r.token, name: r.user.name, phone_masked: r.user.phone_masked });
          router.replace("/citizen");
        }
      } catch (err) {
        setError(errorKey(err));
      } finally {
        setBusy(false);
      }
    }}>
      <div>
        <Label htmlFor="phone">{s("phone")}</Label>
        <input id="phone" inputMode="numeric" autoComplete="tel" required readOnly={step === 2} placeholder={s("phoneHint")}
               value={phone} onChange={(e) => setPhone(e.target.value)} className={field} />
      </div>
      {step === 2 && (
        <>
          <p role="status" className="rounded-2xl bg-brand-50 px-4 py-3 text-sm text-brand-ink">{s("codeSent")}</p>
          <div>
            <Label htmlFor="code">{s("code")}</Label>
            <input id="code" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" required value={code} onChange={(e) => setCode(e.target.value)} className={field} />
          </div>
          <div>
            <Label htmlFor="password">{s("newPassword")}</Label>
            <PasswordInput id="password" value={password} onChange={setPassword} autoComplete="new-password" />
            <p className="mt-1.5 text-xs text-muted">{s("min8")}</p>
          </div>
        </>
      )}
      <ErrorBox error={error} />
      <Submit busy={busy || ready === null}>{s(step === 1 ? "sendCode" : "setPassword")}</Submit>
      {back}
    </form>
  );
}

/** Asks a signed-in citizen to confirm their number. Shown only when the server can really send codes. */
export function VerifyPhone({ phone, required, onDone }: { phone: string; required: boolean; onDone: () => void }) {
  const { s } = useSite();
  const [sent, setSent] = useState(false);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<SiteKey | null>(null);
  return (
    <AuthShell title="verifyH" subtitle="verifyT">
      <form className="space-y-5" onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        setError(null);
        try {
          if (sent) {
            await api.verifyPhone(code);
            onDone();
          } else {
            await api.sendVerifyCode();
            setSent(true);
          }
        } catch (err) {
          setError(errorKey(err));
        } finally {
          setBusy(false);
        }
      }}>
        <p className="text-lg font-bold">{phone}</p>
        {sent && (
          <div>
            <p role="status" className="mb-4 rounded-2xl bg-brand-50 px-4 py-3 text-sm text-brand-ink">{s("verifySent")}</p>
            <Label htmlFor="code">{s("code")}</Label>
            <input id="code" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" required value={code} onChange={(e) => setCode(e.target.value)} className={field} />
          </div>
        )}
        <ErrorBox error={error} />
        <Submit busy={busy}>{s(sent ? "verify" : "sendCode")}</Submit>
        {!required && <button type="button" onClick={onDone} className="w-full py-2 text-sm font-semibold text-brand-ink hover:underline">{s("later")}</button>}
      </form>
    </AuthShell>
  );
}
