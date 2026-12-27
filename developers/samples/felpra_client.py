"""FELPRA MCP 를 표준 라이브러리만으로 부르는 작은 클라이언트.
A small FELPRA MCP client that needs only the Python standard library (3.9+).

  from felpra_client import call, symbol_view
  view = symbol_view(call("get_symbol_context", {"symbol": "005930"}))

무료 이용에는 키가 필요 없습니다. Pro 키는 환경 변수 FELPRA_API_KEY 로만 넘기세요(브라우저·저장소에 넣지 마세요).
No key on the free plan. Pass a Pro key only through FELPRA_API_KEY, never in a browser or a repository.
"""
import json
import os
import threading
import time
import urllib.error
import urllib.request

MCP_URL = os.environ.get("FELPRA_MCP_URL", "https://api.felpra.ai/mcp")
CACHE_SECONDS = 900  # 무료 한도는 IP당 하루 1,500회 / the free plan allows 1,500 calls a day per IP
limits = {}          # 마지막 응답의 X-RateLimit-* 헤더 / rate-limit headers of the last response

_cache, _lock, _blocked_until = {}, threading.Lock(), 0.0


class FelpraError(Exception):
    """kind: rate_limited / unauthorized / http / network / rpc / tool"""

    def __init__(self, kind, message, retry_after=None):
        super().__init__(message)
        self.kind, self.retry_after = kind, retry_after


def _post(tool, arguments):
    global _blocked_until
    wait = _blocked_until - time.time()
    if wait > 0:  # 429 를 받은 뒤에는 기다리라는 시간까지 다시 부르지 않는다
        raise FelpraError("rate_limited", f"Retry after {int(wait) + 1} s", int(wait) + 1)
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
               "User-Agent": "felpra-sample/1.0"}
    if os.environ.get("FELPRA_API_KEY"):
        headers["Authorization"] = "Bearer " + os.environ["FELPRA_API_KEY"]
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                       "params": {"name": tool, "arguments": arguments}}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(MCP_URL, body, headers), timeout=20) as res:
            text = res.read().decode("utf-8")
            limits.update({k.lower(): v for k, v in res.headers.items() if k.lower().startswith("x-ratelimit")})
    except urllib.error.HTTPError as e:
        if e.code == 429:
            try:
                seconds = int(e.headers.get("Retry-After") or 60)
            except ValueError:
                seconds = 60
            _blocked_until = time.time() + seconds
            raise FelpraError("rate_limited", f"Retry after {seconds} s", seconds) from None
        raise FelpraError("unauthorized" if e.code == 401 else "http", f"HTTP {e.code}") from None
    except OSError as e:
        raise FelpraError("network", str(e)) from None
    try:
        if not text.lstrip().startswith("{"):  # 서버가 SSE 로 답한 경우 / the server may answer as SSE
            text = [line[5:] for line in text.splitlines() if line.startswith("data:")][-1]
        message = json.loads(text)
        if "error" in message:
            raise FelpraError("rpc", message["error"].get("message", "JSON-RPC error"))
        result = message["result"]
        content = result["content"][0]["text"]
        if result.get("isError"):  # 잘못된 인자도 HTTP 200 으로 온다 / bad arguments also arrive as HTTP 200
            raise FelpraError("tool", content[:300])
        data = json.loads(content)
    except (ValueError, KeyError, IndexError, TypeError) as e:
        raise FelpraError("rpc", f"Unexpected response: {e}") from None
    if data.get("error") is True:
        raise FelpraError("tool", str(data.get("reason") or "tool error")[:300])
    return data


def call(tool, arguments=None, ttl=CACHE_SECONDS):
    """도구를 부른다. 같은 요청은 ttl 초 동안 다시 보내지 않고, 실패하면 전에 받은 값을 _stale 표시와 함께 준다."""
    arguments = arguments or {}
    key = json.dumps([tool, arguments], sort_keys=True)
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
        try:
            data = _post(tool, arguments)
        except FelpraError as e:
            if hit:
                return dict(hit[1], _stale=str(e))
            raise
        _cache[key] = (time.time(), data)
        if len(_cache) > 200:
            del _cache[min(_cache, key=lambda k: _cache[k][0])]
        return data


def notice(d):
    """이용약관 03: 사람에게 보여 줄 때 이 세 필드를 지우거나 바꾸지 않는다.
    Terms, section 03: keep these three fields, unchanged, when you show the data to people."""
    return {k: d.get(k) for k in ("disclaimer", "data_classification", "_source")}


def _link(item):
    target, ev = item["target"], item["evidence"]
    lag = (f'{ev["lag_days"]}d' if ev.get("lag_days") is not None
           else f'{ev["lag_minutes"]}m' if ev.get("lag_minutes") is not None else None)
    check = ev.get("validation") or {}
    return {"id": target["id"], "name": target.get("name") or target.get("name_ko"), "relation": item["relation"],
            "kind": ev.get("kind"), "value": ev.get("value"), "lag": lag, "n": ev.get("n"), "p": ev.get("p_value"),
            "window": ev.get("window"), "as_of": ev.get("as_of"),
            "verdict": check.get("verdict") or check.get("status"), "verdict_scope": check.get("scope")}


def symbol_view(d):
    """get_symbol_context 응답에서 화면에 쓸 것만 고른다. 빈 칸은 지우지 않고 이유(gaps)와 함께 남긴다."""
    if d["resolution"]["status"] != "resolved":  # 이름이 모호하면 추측하지 않고 후보를 돌려준다
        return {"status": d["resolution"]["status"], "input": d["resolution"].get("input"),
                "candidates": [{"id": c["id"], "name": c.get("name"), "market": c.get("market")}
                               for c in d["resolution"].get("candidates") or []]}
    meta, position = d["meta"], d.get("position_map") or {}
    sections = meta.get("sections") or {}

    def total(name):  # 응답 크기 제한으로 잘린 링크가 있으면 전체 수가 받은 수보다 크다
        return max((sections.get(name) or {}).get("total") or 0, len(d.get(name) or []))

    return {
        "status": "resolved", "id": d["entity"]["id"], "name": d["entity"].get("name"), "market": d["entity"]["market"],
        "roles": [{"role": r["role"], "interval": r["interval"], "direction": r["direction"]}
                  for r in position.get("roles") or []],
        "as_of": (meta.get("data_as_of_by_section") or {}).get("position_map") or meta.get("data_as_of"),
        "basis": (meta.get("basis_by_section") or {}).get("position_map") or meta.get("basis"),
        "session_note": meta.get("session_note"), "session_note_ko": meta.get("session_note_ko"),
        "macro_regime": (d.get("self") or {}).get("global_macro_regime"),
        "upstream": [_link(i) for i in d.get("upstream") or []], "upstream_total": total("upstream"),
        "peers": [_link(i) for i in d.get("peers") or []], "peers_total": total("peers"),
        "gaps": [{"section": g["section"], "reason": g["reason"], "detail": g.get("detail")} for g in d.get("gaps") or []],
        "request_id": d.get("request_id"), "stale": d.get("_stale"), "notice": notice(d),
    }


def macro_view(d):
    """get_macro_context 응답 → 지표의 방향. 위험자산 해석이 하나로 정해지지 않으면 risk 는 None 이다."""
    own = d.get("self") or {}
    return {"id": d["entity"]["id"], "name": d["entity"].get("name"), "indicator": own.get("indicator_direction"),
            "risk": own.get("risk_implication"), "as_of": own.get("as_of") or d["meta"].get("data_as_of"),
            "stale": d.get("_stale")}


def safely(view, *args):
    """한 칸이 실패해도 화면 전체가 비지 않게 오류를 값으로 바꾼다."""
    try:
        return view(call(*args))
    except FelpraError as e:
        return {"error": e.kind, "message": str(e), "retry_after": e.retry_after}
