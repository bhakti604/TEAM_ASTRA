"use client";

import { useState } from "react";
import { officerApi, type Department, type OfficerAccount } from "@/lib/officer-api";
import { TALUKAS } from "@/lib/places";
import { btnGhost, btnPrimary, field } from "./ui";

/** Level, area, new password and the separate permission to open protected identities. */
export function EditOfficer({ o, deps, run }: { o: OfficerAccount; deps: Department[]; run: (fn: () => Promise<unknown>, ok: string) => Promise<boolean> }) {
  const [open, setOpen] = useState(false);
  const [dept, setDept] = useState(o.department_id ?? "");
  const [level, setLevel] = useState<string>(o.level);
  const [talukas, setTalukas] = useState(o.talukas);
  const [password, setPassword] = useState("");
  return (
    <>
      <button type="button" className={btnGhost} aria-expanded={open} onClick={() => setOpen(!open)}>Edit</button>
      {open && (
        <div className="basis-full space-y-3 rounded-2xl bg-mist p-3" data-testid={`edit-${o.username}`}>
          {o.role === "OFFICER" && (
            <>
              <label className="block font-semibold">Department
                <select className={`${field} mt-1`} value={dept} onChange={(e) => setDept(e.target.value)}>{deps.map((d) => <option key={d.department_id} value={d.department_id}>{d.department_id} {d.department_name}</option>)}</select></label>
              <label className="block font-semibold">Level
                <select className={`${field} mt-1`} value={level} onChange={(e) => setLevel(e.target.value)}><option value="DUTY">Duty officer</option><option value="SUPERVISOR">Supervisor</option><option value="SENIOR">Senior officer</option></select></label>
              <fieldset><legend className="font-semibold">Talukas (none = all)</legend>
                <div className="grid max-h-36 grid-cols-2 gap-1 overflow-y-auto sm:grid-cols-3">
                  {TALUKAS.map((x) => {
                    const v = typeof x === "string" ? x : (x as { value: string }).value;
                    return <label key={v} className="flex items-center gap-2 text-xs"><input type="checkbox" checked={talukas.includes(v)} onChange={(e) => setTalukas(e.target.checked ? [...talukas, v] : talukas.filter((y) => y !== v))} />{v}</label>;
                  })}
                </div>
              </fieldset>
              <button type="button" className={btnPrimary} onClick={() => run(() => officerApi.updateOfficer(o.username, { department_id: dept, level, talukas }), `${o.name}: department, level and area saved`)}>Save department, level and area</button>
              <div>
                <button type="button" className={btnGhost} onClick={() => run(() => officerApi.updateOfficer(o.username, { can_view_identity: !o.can_view_identity }), `${o.name} ${o.can_view_identity ? "can no longer" : "may now"} open protected identities`)}>
                  {o.can_view_identity ? "Take away the permission to open identities" : "Allow opening protected identities"}</button>
                <p className="mt-1 text-xs text-muted">Only for complaints this officer is responsible for, with a written reason each time. Every opening is recorded and the citizen sees it.</p>
              </div>
            </>
          )}
          <form className="flex flex-wrap items-end gap-2" autoComplete="off" onSubmit={async (e) => {
            e.preventDefault();
            if (await run(() => officerApi.updateOfficer(o.username, { password }), `New password set for ${o.name}`)) setPassword("");
          }}>
            <label className="flex-1 font-semibold">New password<input type="password" autoComplete="new-password" required minLength={12} className={`${field} mt-1`} value={password} onChange={(e) => setPassword(e.target.value)} /></label>
            <button type="submit" className={btnGhost}>Reset password</button>
          </form>
        </div>
      )}
    </>
  );
}
