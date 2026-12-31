"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { VerifyPhone } from "@/components/site/AuthForms";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import { Splash } from "../common/Splash";
import { ChatApp } from "./ChatApp";

const LATER = "pratisaad.verifyLater";

/** The citizen app needs a signed-in account: otherwise go to sign-in and come back here afterwards. */
export function CitizenGate() {
  const s = useSession("citizen");
  const router = useRouter();
  useEffect(() => {
    if (s === null) router.replace(`/login?next=${encodeURIComponent(window.location.pathname + window.location.search)}`);
  }, [s, router]);
  // Ask for phone verification only when the server can send codes and this account is not verified yet.
  const [ask, setAsk] = useState<{ phone: string; required: boolean } | null>(null);
  const token = s?.token;
  useEffect(() => {
    if (!token) return;
    Promise.all([api.authOptions(), api.me()])
      .then(([o, me]) => {
        const later = localStorage.getItem(LATER) === "1";
        if (o.phone_codes && !me.phone_verified && (o.require_phone_verification || !later)) setAsk({ phone: me.phone_masked, required: o.require_phone_verification });
      })
      .catch(() => {}); // the chat shows its own connection errors
  }, [token]);
  if (!s) return <Splash />;
  if (ask) {
    return <VerifyPhone phone={ask.phone} required={ask.required} onDone={() => { localStorage.setItem(LATER, "1"); setAsk(null); }} />;
  }
  return <ChatApp userName={s.name} account={`${s.phone_masked ?? ""}-${s.name}`} />;
}
