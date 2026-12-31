"use client";

import { useEffect } from "react";

/** Registers the service worker (production only). It keeps the app shell for offline use and never touches API answers. */
export function AppInstall() {
  useEffect(() => {
    if (process.env.NODE_ENV === "production" && "serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js", { scope: "/", updateViaCache: "none" }).catch(() => {});
    }
  }, []);
  return null;
}
