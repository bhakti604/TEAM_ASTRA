"""GET (WebSocket) /api/live: "something you may see has changed".

The page sends one message first: {"kind": "officer" | "citizen" | "private", "token": "..."} (never in the URL, which ends up in logs).
Then the server sends
    {"type": "ready"}                                           connected; load everything now
    {"type": "change", "topics", "ids", "arrived", "gone", "at"}  ids only; arrived / gone = came into / left this person's view
    {"type": "resync"}                                          load everything again
    {"type": "ping"}                                            every 10 seconds
The account is read again before every message, so a deactivated officer or a changed password ends the connection."""
import asyncio
import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.api.auth import citizen_for, officer_for
from app.config import allowed_origins, settings
from app.db.models import AnonymousAccess, Grievance
from app.db.session import SessionLocal
from app.services import live, privacy, vault
from app.services.access import scope
from app.utils import iso

router = APIRouter()
PING_S = 10
BAD_REQUEST, SIGNED_OUT, TOO_MANY = 4400, 4401, 4429


class SignedOut(Exception):
    pass


class View:
    """What one signed-in person may see, and which complaints they could see so far."""

    def __init__(self, kind: str, token: str):
        self.kind, self.token, self.rule, self.known = kind, token, None, set()

    def _where(self, db) -> tuple[list, object, str, bool]:
        """(filter, what the filter depends on, account name, sees the whole district)"""
        if self.kind == "officer":
            if who := officer_for(db, self.token):
                where = scope(who)
                return where, (who.role, who.department_id, tuple(who.talukas)), who.username, not where
        elif self.kind == "private":  # the code of an anonymous complaint; it stays in this connection's memory
            v = vault.verifier(self.token)
            if v and db.get(AnonymousAccess, v):
                gid = privacy.anonymous_case(db, v)
                return [Grievance.id == gid], gid, f"private:{v[:16]}", False
        elif user := citizen_for(db, self.token):
            return [privacy.mine(user)], user.id, f"citizen:{user.id}", False
        raise SignedOut

    def open(self) -> str:
        with SessionLocal() as db:
            where, self.rule, account, _ = self._where(db)
            self.known = set(db.scalars(select(Grievance.id).where(*where)))
        return account

    def check(self) -> dict | None:
        """The account still exists and has the same permissions; otherwise everything is loaded again."""
        with SessionLocal() as db:
            rule = self._where(db)[1]
        if rule != self.rule:
            self.open()
            return {"type": "resync"}
        return None

    def message(self, changes: list[live.Change]) -> dict | None:
        if again := self.check():
            return again
        ids = {i for c in changes for i in c.ids}
        groups = {i for c in changes for i in c.incidents}
        with SessionLocal() as db:
            where, _, _, district = self._where(db)
            seen, of_group = set(), {}
            for part in _parts(ids):
                seen |= set(db.scalars(select(Grievance.id).where(Grievance.id.in_(part), *where)))
            for part in _parts(groups):
                for gid, iid in db.execute(select(Grievance.id, Grievance.incident_id).where(Grievance.incident_id.in_(part), *where)):
                    of_group.setdefault(iid, set()).add(gid)
        gone = (ids - seen) & self.known
        topics, shown = set(), set()
        for c in changes:
            mine = (c.ids & (seen | gone)) | {g for i in c.incidents for g in of_group.get(i, ())}
            # without a complaint: only for people who see the whole district (an unfinished draft, a policy change)
            if mine or (district and not c.ids and not c.incidents):
                topics |= c.topics
                shown |= mine
        if self.kind == "officer" and any("policy" in c.topics for c in changes):
            topics.add("policy")
        if not topics:
            return None
        arrived = seen - self.known
        self.known = (self.known | seen) - gone
        if self.kind != "officer":
            topics &= {"grievances", "messages", "photos", "tasks"}  # nothing about internal alerts, groups or security
            if not topics:
                return None
        return {"type": "change", "topics": sorted(topics), "ids": sorted(shown), "arrived": sorted(arrived), "gone": sorted(gone),
                "at": iso(min(c.at for c in changes))}


def _parts(ids: set[str]):
    rows = sorted(ids)
    return (rows[i:i + 500] for i in range(0, len(rows), 500))


async def _drain(sub: live.Subscriber, first: live.Change) -> list[live.Change]:
    """One action is often several commits; send them as one message."""
    await asyncio.sleep(0.05)
    out = [first]
    while not sub.inbox.empty():
        out.append(sub.inbox.get_nowait())
    return out


@router.websocket("/api/live")
async def live_updates(ws: WebSocket):
    origin = ws.headers.get("origin")
    if origin and origin not in allowed_origins(settings.cors_origins):
        await ws.close(BAD_REQUEST)
        return
    await ws.accept()
    sub = None
    listen = wait = None
    try:
        try:
            hello = json.loads(await asyncio.wait_for(ws.receive_text(), 10))
            view = View(str(hello["kind"]), str(hello["token"]))
        except (ValueError, KeyError, TypeError, asyncio.TimeoutError):
            await ws.close(BAD_REQUEST)
            return
        account = await run_in_threadpool(view.open)
        if (sub := live.join(account)) is None:
            await ws.close(TOO_MANY)
            return
        await run_in_threadpool(view.open)  # again: a complaint may have arrived just before joining
        await ws.send_json({"type": "ready"})
        listen, wait = asyncio.create_task(ws.receive_text()), asyncio.create_task(sub.inbox.get())
        clock = asyncio.get_running_loop().time
        said = clock()
        while True:
            # changes this person may not see must not delay the sign of life
            done, _ = await asyncio.wait({listen, wait}, timeout=max(0.0, said + PING_S - clock()), return_when=asyncio.FIRST_COMPLETED)
            if listen in done:
                listen.result()  # raises when the page has gone; anything it says is ignored
                listen = asyncio.create_task(ws.receive_text())
            if wait in done:
                changes = await _drain(sub, wait.result())
                wait = asyncio.create_task(sub.inbox.get())
                if sub.overflow:
                    sub.overflow = False
                    await run_in_threadpool(view.open)
                    msg = {"type": "resync"}
                else:
                    msg = await run_in_threadpool(view.message, changes)
                if msg:
                    await ws.send_json(msg)
                    said = clock()
            if clock() - said >= PING_S:
                await ws.send_json(await run_in_threadpool(view.check) or {"type": "ping"})
                said = clock()
    except SignedOut:
        await ws.close(SIGNED_OUT)
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        for t in (listen, wait):
            if t:
                t.cancel()
        if sub:
            live.leave(sub)
