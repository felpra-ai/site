"""FELPRA 이용 가이드 점검 — 공식 문서 링크·연결 주소·도구 이름이 그대로인지 본다.

    python _guide/check.py                 # 사람이 읽는 보고(종료 코드 0 = 그대로, 1 = 사람이 볼 것 있음)
    python _guide/check.py --report out.md # 같은 보고를 파일로도 남긴다(주간 GitHub Actions 가 이슈 본문으로 쓴다)
    python _guide/check.py --offline       # 네트워크 없이 할 수 있는 것만(생성 페이지 최신 여부·내부 주소 유출)

판정은 셋이다.
  ok      — 페이지가 열리고, 기대 문구가 그대로 있다.
  review  — 사람이 다시 읽어야 한다: 기대 문구가 사라졌거나, 주소가 다른 곳으로 옮겨졌거나, 도구 목록이 바뀌었다.
            자동으로 가이드를 고치지 않는다 — 공식 문서를 다시 읽고 content.json 을 고친 뒤 checked 날짜를 바꾼다.
  unknown — 사이트가 자동 요청을 막았다(403·429 등). 고장이 아니라 '자동으로는 모름' 이다. 손으로 연다.
종료 코드는 review 가 하나라도 있으면 1 이다(unknown 만 있으면 0 — 매주 같은 사이트가 막는 것으로 빨강이 되지 않게).

이 점검은 '주소 복사 = 연결 성공' 으로 세지 않는다. 연결 수·호출 수는 api.felpra.ai 쪽 원장이 따로 관리한다.
요청에는 사람·계정 정보를 싣지 않는다(일반 이름의 User-Agent 하나).
"""

from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "_guide"
OUT = ROOT / "guide"
UA = "FELPRA-guide-check/1.0 (+https://felpra.ai/guide/)"
TIMEOUT = 25
BLOCKED = {401, 403, 405, 406, 429, 451, 503}
PRIVATE = re.compile(r"localhost|127\.0\.0\.1|0\.0\.0\.0|192\.168\.\d|(?<![\d.])10\.\d+\.\d+\.\d+|:8050\b|/projects/ser_", re.I)


@dataclass
class Result:
    kind: str          # source / link / mcp / skill / build / privacy
    target: str
    verdict: str       # ok / review / unknown
    detail: str = ""
    extra: list = field(default_factory=list)


def fetch(url: str, *, method: str = "GET", body: bytes | None = None, headers: dict | None = None):
    req = urllib.request.Request(url, data=body, method=method, headers={"User-Agent": UA, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            raw = r.read(2_000_000)
            return r.status, r.geturl(), raw.decode(r.headers.get_content_charset() or "utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, url, ""
    except Exception as e:  # 네트워크 오류는 '모름' 으로 본다 — 고장 판정은 사람이 다시 열어 본 뒤에.
        return None, url, f"{type(e).__name__}: {e}"


def page_title(text: str) -> str:
    m = re.search(r"<title[^>]*>(.*?)</title>", text, re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(m.group(1))).strip() if m else ""


def same_place(a: str, b: str) -> bool:
    norm = lambda u: re.sub(r"[?#].*$", "", u).rstrip("/").lower()
    return norm(a) == norm(b)


def check_source(s: dict) -> Result:
    url = s["url"]
    status, final, text = fetch(url)
    if status is None:
        return Result("source", url, "unknown", text)
    if status in BLOCKED:
        return Result("source", url, "unknown", f"HTTP {status} — 자동 요청 차단. 손으로 열어 확인")
    if status >= 400:
        return Result("source", url, "review", f"HTTP {status} — 문서가 없어졌거나 옮겨졌다")
    missing = [p for p in s.get("expect", []) if p.lower() not in text.lower()]
    notes = [f"제목: {page_title(text) or '(없음)'}"]
    if not same_place(url, final):
        notes.append(f"옮겨짐 → {final}")
    if missing:
        return Result("source", url, "review", "기대 문구 사라짐: " + ", ".join(missing), notes)
    if not same_place(url, final) and not s.get("redirect_ok"):
        return Result("source", url, "review", "다른 주소로 옮겨졌다 — 새 주소가 같은 문서인지 확인", notes)
    return Result("source", url, "ok", "", notes)


def check_link(url: str) -> Result:
    status, final, text = fetch(url)
    if status is None:
        return Result("link", url, "unknown", text)
    if status in BLOCKED:
        return Result("link", url, "unknown", f"HTTP {status}")
    if status >= 400:
        return Result("link", url, "review", f"HTTP {status}")
    return Result("link", url, "ok", "" if same_place(url, final) else f"→ {final}")


def mcp_tools(mcp_url: str):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}).encode()
    status, _, text = fetch(mcp_url, method="POST", body=body, headers={
        "Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
    if status != 200:
        return status, None, text
    payload = text
    if not text.lstrip().startswith("{"):  # SSE 로 왔으면 data: 줄을 모은다
        payload = "".join(l[5:].strip() for l in text.splitlines() if l.startswith("data:"))
    try:
        tools = json.loads(payload)["result"]["tools"]
    except Exception as e:
        return status, None, f"응답 해석 실패: {e}"
    return status, [t["name"] for t in tools], ""


def walk(o):
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from walk(v)


def check_mcp(content: dict) -> list[Result]:
    site = content["site"]
    status, names, err = mcp_tools(site["mcp_url"])
    if names is None:
        verdict = "unknown" if status in BLOCKED or status is None else "review"
        return [Result("mcp", site["mcp_url"], verdict, f"tools/list 실패 HTTP {status} {err}".strip())]
    out = []
    want = int(site["free_tools"])
    if len(names) != want:
        out.append(Result("mcp", site["mcp_url"], "review",
                          f"무료 도구 수가 바뀜: 가이드 {want}개 / 지금 {len(names)}개 — content.json site.free_tools 와 FAQ 문구를 본다",
                          [", ".join(sorted(names))]))
    else:
        out.append(Result("mcp", site["mcp_url"], "ok", f"무료 도구 {len(names)}개"))
    used = sorted({t for d in walk(content) for t in (d.get("tools") or []) if isinstance(t, str)})
    gone = [t for t in used if t not in names]
    out.append(Result("mcp", "질문 예시가 쓰는 도구", "review" if gone else "ok",
                      ("무료 목록에 없음: " + ", ".join(gone)) if gone else f"{len(used)}개 모두 무료 목록에 있음"))
    return out


def check_skill() -> list[Result]:
    local = (ROOT / "skill" / "index.html").read_text(encoding="utf-8")
    m = re.search(r'data-skill="version"[^>]*>([^<]+)<', local)
    ver = m.group(1).strip() if m else "?"
    status, _, text = fetch("https://felpra.ai/skill/")
    out = []
    if status != 200:
        out.append(Result("skill", "https://felpra.ai/skill/", "unknown", f"HTTP {status}"))
    else:
        m2 = re.search(r'data-skill="version"[^>]*>([^<]+)<', text)
        live = m2.group(1).strip() if m2 else "?"
        out.append(Result("skill", "https://felpra.ai/skill/", "ok" if live == ver else "review",
                          f"레포 {ver} / 게시 {live}" + ("" if live == ver else " — 배포 전이면 정상, 배포 뒤면 확인")))
    out.append(check_link("https://felpra.ai/skill/felpra-trading-intelligence.zip"))
    out[-1].kind = "skill"
    return out


def check_build() -> list[Result]:
    r = subprocess.run([sys.executable, str(SRC / "build.py"), "--check"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    out = [Result("build", "guide/ 생성 페이지", "ok" if r.returncode == 0 else "review",
                  "" if r.returncode == 0 else (r.stderr or r.stdout).strip()[-400:])]
    leaks = []
    for p in sorted(OUT.rglob("*")):
        if p.is_file() and p.suffix in {".html", ".json", ".txt", ".svg"}:
            for m in PRIVATE.finditer(p.read_text(encoding="utf-8", errors="replace")):
                leaks.append(f"{p.relative_to(ROOT).as_posix()}: {m.group(0)}")
    # 개발자 화면은 예제가 여는 localhost 주소를 안내하므로 그 말만 빼고 본다.
    for p in sorted((ROOT / "developers").rglob("*")):
        if p.is_file() and p.suffix in {".html", ".py", ".txt"}:
            for m in PRIVATE.finditer(p.read_text(encoding="utf-8", errors="replace")):
                if m.group(0).lower() not in {"localhost", "127.0.0.1"}:
                    leaks.append(f"{p.relative_to(ROOT).as_posix()}: {m.group(0)}")
    out.append(Result("privacy", "guide/·developers/ 안 내부 주소", "review" if leaks else "ok",
                      "내부 주소가 공개 페이지에 있다" if leaks else "", leaks[:20]))
    return out


def report(results: list[Result]) -> str:
    mark = {"ok": "✅", "review": "🔎", "unknown": "❔"}
    lines = ["# FELPRA 이용 가이드 점검", ""]
    counts = {k: sum(r.verdict == k for r in results) for k in mark}
    lines.append(f"ok {counts['ok']} · review {counts['review']} · unknown {counts['unknown']}")
    lines.append("")
    lines.append("review = 공식 문서를 다시 읽고 `_guide/content.json` 을 고친 뒤 `python _guide/build.py`. "
                 "unknown = 자동 요청이 막힌 것 — 손으로 열어 본다.")
    lines.append("")
    for r in sorted(results, key=lambda r: ({"review": 0, "unknown": 1, "ok": 2}[r.verdict], r.kind)):
        lines.append(f"- {mark[r.verdict]} **{r.kind}** {r.target}" + (f" — {r.detail}" if r.detail else ""))
        for e in r.extra:
            lines.append(f"  - {e}")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report")
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args()
    content = json.loads((SRC / "content.json").read_text(encoding="utf-8"))
    results = check_build()
    if not a.offline:
        seen = set()
        for page in content["pages"].values():
            for s in page.get("sources", []):
                if s["url"] not in seen:
                    seen.add(s["url"])
                    results.append(check_source(s))
        links = {u for d in walk(content) for k, u in d.items()
                 if k in {"href", "url"} and isinstance(u, str) and u.startswith("https://") and u not in seen}
        for u in sorted(links | {"https://felpra.ai/pricing", "https://felpra.ai/keys",
                                 "https://blog.felpra.ai/", "https://github.com/felpra-ai/felpra-skills"}):
            if u.rstrip("/").endswith("/mcp"):
                continue  # MCP 주소는 브라우저 GET 이 안내 페이지라 아래 tools/list 로 본다
            results.append(check_link(u))
        results += check_mcp(content)
        results += check_skill()
    text = report(results)
    sys.stdout.write(text)
    if a.report:
        Path(a.report).write_text(text, encoding="utf-8")
    return 1 if any(r.verdict == "review" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
