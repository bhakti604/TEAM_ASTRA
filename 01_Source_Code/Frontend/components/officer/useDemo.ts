"use client";

import { useEffect, useState } from "react";
import { officerApi, type Health } from "@/lib/officer-api";

/** Which demonstration tools this server allows. Nothing is shown until the server has said yes; a live server says no. */
export function useDemo(): NonNullable<Health["demo"]> {
  const [demo, setDemo] = useState<NonNullable<Health["demo"]>>({ time_travel: false, tamper: false });
  useEffect(() => {
    let on = true;
    officerApi.health().then((h) => on && h.demo && setDemo(h.demo)).catch(() => undefined); // unknown = hidden
    return () => { on = false; };
  }, []);
  return demo;
}
