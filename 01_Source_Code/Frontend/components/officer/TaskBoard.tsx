"use client";

import { useCallback, useEffect, useState } from "react";
import { officerApi, type CaseTask, type Department } from "@/lib/officer-api";
import { useLive } from "@/lib/live";
import { TaskRow } from "./CaseTasks";
import { ErrorNote } from "./ui";

/** All open department tasks the signed-in officer may work on, nearest deadline first. Stopped loops come first. */
export function TaskBoard() {
  const [rows, setRows] = useState<CaseTask[] | null>(null);
  const [deps, setDeps] = useState<Department[]>([]);
  const [all, setAll] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => officerApi.tasks(!all).then((r) => { setRows([...r].sort((a, b) => Number(b.loop_stopped) - Number(a.loop_stopped))); setError(null); }).catch((e) => setError(e.message)), [all]);
  useEffect(() => {
    officerApi.departments().then(setDeps).catch(() => {});
  }, []);
  useLive("officer", load, ["tasks", "grievances"]);
  return (
    <div className="space-y-3">
      <label className="flex items-center gap-2 text-sm text-muted"><input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} /> also show finished tasks</label>
      <ErrorNote error={error} />
      {rows?.length === 0 && <p className="text-muted">No tasks. They are created on the page of a complaint that needs several departments.</p>}
      {!!rows?.length && <ul className="grid gap-3 rounded-3xl bg-white p-3 lg:grid-cols-2">{rows.map((t) => <TaskRow key={t.id} t={t} deps={deps} onDone={async () => { await load(); }} showCase />)}</ul>}
    </div>
  );
}
