"""개발자 예제(developers/samples/)를 실제 FELPRA MCP 로 돌려 본다 — 예제가 기대하는 응답 모양이 그대로인지.

    python _guide/check_samples.py        # 무료 호출 약 16회. 키 없이 돈다. 0 = 모두 통과, 1 = 고칠 것 있음

값이 아니라 모양을 본다. 링크가 비어 있거나 레짐 변화가 없는 것은 정상이다.
"""
import importlib.util
import json
import os
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

SAMPLES = Path(__file__).resolve().parent.parent / "developers" / "samples"
sys.dont_write_bytecode = True
sys.path.insert(0, str(SAMPLES))
import dashboard  # noqa: E402
import felpra_client as fc  # noqa: E402
import relations  # noqa: E402

failed = 0


def check(name, ok, detail=""):
    global failed
    failed += not ok
    print(("ok    " if ok else "FAIL  ") + name + (f" — {detail}" if detail else ""))


def noticed(view):
    return all((view.get("notice") or {}).get(k) for k in ("disclaimer", "data_classification", "_source"))


board = dashboard.board()
check("dashboard: macros", all(m.get("indicator") and m.get("as_of") for m in board["macros"]), json.dumps(board["macros"], ensure_ascii=False)[:300])
check("dashboard: regime changes", isinstance(board["changes"].get("events"), list), f"total {board['changes'].get('total')} {board['changes'].get('message', '')}")
for s in board["symbols"]:
    check(f"dashboard: {s['id']}", len(s.get("roles") or []) == 4 and bool(s.get("as_of")) and noticed(s), s.get("message") or f"{s.get('as_of')} {s.get('basis')}")
check("rate-limit headers", fc.limits.get("x-ratelimit-daily-limit") == "1500", str(fc.limits))

with tempfile.TemporaryDirectory() as tmp:
    os.chdir(tmp)
    relations.main()
    page = Path("relations.html").read_text(encoding="utf-8")
    os.chdir(SAMPLES)
view = fc.symbol_view(fc.call("get_symbol_context", {"symbol": "005930", "market_id": "kr_stock"}))
check("relations: page", "005930" in page and "</html>" in page, f"{len(view['upstream'])}/{view['upstream_total']} links, peers {len(view['peers'])}")
check("relations: every statistical link has lag and n", all(x["lag"] and x["n"] for x in view["upstream"] + view["peers"] if x["kind"] == "statistical"))
check("relations: empty peers come with a reason", bool(view["peers"]) or any(g["section"] == "peers" for g in view["gaps"]))

if importlib.util.find_spec("flask"):
    spec = importlib.util.spec_from_file_location("pickle_app", SAMPLES / "pickle-mini-app" / "app.py")
    mini = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mini)
    web = mini.app.test_client()
    today = web.get("/api/today").get_json()
    check("pickle: today", bool(today["brief"].get("regime")) and len(today["macros"]) == 3, str(today["brief"]))
    found = web.get("/api/symbol?q=005930").get_json()
    check("pickle: symbol", found.get("status") == "resolved" and noticed(found), found.get("message", ""))
    vague = web.get("/api/symbol?q=삼성").get_json()
    check("pickle: ambiguous name gives candidates", vague.get("status") == "ambiguous" and len(vague["candidates"]) > 1, str(vague)[:200])
    check("pickle: page", web.get("/").status_code == 200)
else:
    check("pickle: flask installed", False)

try:
    fc.call("get_macro_context", {"factor": "vix"})
    check("wrong argument name is an error", False)
except fc.FelpraError as e:
    check("wrong argument name is an error", e.kind in ("tool", "rpc"), f"{e.kind}: {str(e)[:160]}")
try:
    fc.call("get_account_status")
    check("get_account_status without an account is 401", False)
except fc.FelpraError as e:
    check("get_account_status without an account is 401", e.kind == "unauthorized", f"{e.kind}: {str(e)[:160]}")
if "FELPRA_MCP_URL" not in os.environ:  # 안내대로 브라우저 호출이 막혀 있는지 — 열리면 안내 글을 고친다
    req = urllib.request.Request(fc.MCP_URL, method="OPTIONS", headers={"Origin": "https://example.com", "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type", "User-Agent": "felpra-sample/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            status, allow = r.status, r.headers.get("Access-Control-Allow-Origin")
    except urllib.error.HTTPError as e:
        status, allow = e.code, e.headers.get("Access-Control-Allow-Origin")
    check("no CORS on /mcp, as the guide says", not allow, f"HTTP {status}, allow-origin {allow}")
print(f"\n{'FAILED: ' + str(failed) if failed else 'all passed'}")
sys.exit(1 if failed else 0)
