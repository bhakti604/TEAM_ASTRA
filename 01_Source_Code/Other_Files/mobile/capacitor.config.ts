import type { CapacitorConfig } from "@capacitor/cli";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

// The app opens the running website, because PRATISAAD needs its Next.js server and its API. Nothing is exported or copied.
// Set PRATISAAD_URL before `npm run sync` to point it at another address. Only an https address is right outside a test.
const url = process.env.PRATISAAD_URL ?? "http://localhost:3000";

// "Try again" on the offline page needs the same address, written into the page itself
for (const name of ["offline.html", "index.html"]) {
  const file = join(__dirname, "www", name);
  writeFileSync(file, readFileSync(file, "utf8").replace(/id="again" href="[^"]*"/, `id="again" href="${url}/citizen"`));
}

const config: CapacitorConfig = {
  appId: "in.pratisaad.citizen",
  appName: "PRATISAAD",
  webDir: "www",
  backgroundColor: "#9caf88",
  server: { url: `${url}/citizen`, cleartext: url.startsWith("http://"), errorPath: "offline.html" },
};

export default config;
