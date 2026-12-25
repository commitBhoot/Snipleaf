"""Counts visitors and MCP setups. /api/people shows it all to the owner."""
import hashlib
import secrets
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, Field

DAY = 86400
basic = HTTPBasic(realm="Snipleaf owner: any name, and the OWNER_KEY as the password")


class Ping(BaseModel):
    id: str = Field(pattern=r"^[0-9a-f]{32}$")


def routes(s, kv, visitor):
    api = APIRouter()
    today = lambda: time.strftime("%Y-%m-%d", time.gmtime())

    def limit(request, kind, most):
        if kv.add(f"{kind}-rate:{visitor(request)}:{int(time.time() // 3600)}", 1, 3600) > most:
            raise HTTPException(429, "Too many tries. Wait an hour, then try again.")

    @api.post("/api/visit")
    def visit(request: Request):
        """One count per visitor and day. The address is only kept as a hash whose salt is thrown away after a day or two."""
        day = today()
        salt = kv.get(f"salt:{day}")
        if not salt:
            kv.setex(f"salt:{day}", 2 * DAY, salt := secrets.token_hex(16))
        who = hashlib.sha256((salt + visitor(request)).encode()).hexdigest()[:24]
        if kv.add(f"seen:{day}:{who}", 1, 2 * DAY) == 1:
            kv.hadd("visits", {day: 1})
        return {"ok": True}

    @api.post("/api/ping")
    def ping(body: Ping, request: Request):
        """Sent by an MCP server whose user chose to be counted. The id is a random number made on their computer."""
        limit(request, "ping", 60)
        day = today()
        if kv.add(f"mcp-day:{day}:{body.id}", 1, 2 * DAY) == 1:
            kv.hadd("mcp-days", {day: 1})
        if kv.add(f"mcp:{body.id}", 1, 400 * DAY) == 1:
            kv.hadd("mcp-total", {"setups": 1})
        return {"ok": True}

    @api.get("/api/people", include_in_schema=False)
    def people(request: Request, given: HTTPBasicCredentials = Depends(basic)):
        if not s.owner_key:
            raise HTTPException(404, "Set OWNER_KEY to turn this page on.")
        tries = f"owner-rate:{visitor(request)}:{int(time.time() // 3600)}"
        if float(kv.get(tries) or 0) >= 10:
            raise HTTPException(429, "Too many wrong passwords. Wait an hour, then try again.")
        if not secrets.compare_digest(given.password.encode(), s.owner_key.encode()):
            kv.add(tries, 1, 3600)
            raise HTTPException(401, "Wrong password.", {"WWW-Authenticate": "Basic"})
        visits, mcp = kv.hall("visits"), kv.hall("mcp-days")
        setups = kv.hall("mcp-total").get("setups", 0)
        days = "".join(f"<tr><td>{d}<td>{visits.get(d, 0):,.0f}<td>{mcp.get(d, 0):,.0f}" for d in sorted({*visits, *mcp}, reverse=True)[:30])
        note = "" if kv.kind == "redis" else "<p><b>These numbers are lost when the server restarts.</b> Set REDIS_URL to keep them.</p>"
        return HTMLResponse(f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>People | Snipleaf</title><style>body{{max-width:44rem;margin:3rem auto;padding:0 1rem;font:1rem/1.6 system-ui}}
table{{width:100%;border-collapse:collapse;margin-bottom:2.5rem}}td,th{{padding:.4rem 0;border-bottom:1px solid #ccc;text-align:left}}</style>
<h1>People</h1>{note}<p>{setups:,.0f} MCP setups agreed to be counted.</p>
<h2>Each day (UTC)</h2><table><tr><th>Day<th>Visitors<th>MCP setups in use{days}</table></html>""", headers={"Cache-Control": "no-store"})

    return api
