#!/usr/bin/env python3
"""FELPRA 이용 가이드(felpra.ai/guide/) 생성기.

입력(게시되지 않는다 — Jekyll 은 밑줄로 시작하는 폴더를 내보내지 않는다):
  _guide/content.json  가이드 내용(한·영) · 연결 주소 · 확인 날짜 · 공식 문서 출처
  _guide/developers.json  개발자 화면(/developers/) 내용 — 글 형식은 content.json 과 같다
  _guide/comics.json   발행 승인된 인스타툰 회차 목록(없으면 이미지 칸을 만들지 않는다)
출력:
  guide/**/index.html  가이드 페이지(정적 HTML — 두 언어가 모두 들어 있어 JS 없이도 읽힌다)
  developers/**/index.html  개발자 화면. 예제 코드는 developers/samples/ 의 파일을 그대로 싣는다
  sitemap.xml          guide·developers 항목만 다시 쓴다(다른 항목은 그대로)
  나머지 화면          공유 머리·꼬리(oqz:tokens / boot / chrome-*)만 index.html 것으로 맞춘다. 본문은 건드리지 않는다

공유 머리·꼬리의 원본은 index.html 이다 — 거기서 고치고 이 파일을 돌리면 모든 화면이 같아진다.
올리기 전 검사가 모든 페이지의 이 블록을 글자까지 대조한다.

  python _guide/build.py          # 다시 만든다
  python _guide/build.py --check  # 다시 만들었을 때 바뀌는 파일이 있으면 1 로 끝난다(CI)
"""

from __future__ import annotations

import html
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "_guide")
OUT = os.path.join(ROOT, "guide")
LANGS = ("ko", "en")

BLOCKS = {
    "tokens": (r"/\* oqz:tokens v\d+", r"/\* /oqz:tokens \*/"),
    "boot": (r"<script>\n/\* oqz:boot v\d+", r"\n</script>"),
    "css": (r"/\* oqz:chrome-css v\d+", r"/\* /oqz:chrome-css \*/"),
    "header": (r"<!-- oqz:chrome-header v\d+", r"<!-- /oqz:chrome-header -->"),
    "footer": (r"<!-- oqz:chrome-footer v\d+", r"<!-- /oqz:chrome-footer -->"),
    "js": (r"<script>\n/\* oqz:chrome-js v\d+", r"\n</script>"),
}

# 인스타툰 매니페스트에 들어가면 안 되는 것 — 내부 관리 주소·사설망 주소(콘텐츠 스튜디오 내부 화면이 새지 않게).
_PRIVATE = re.compile(r"localhost|127\.0\.0\.1|0\.0\.0\.0|192\.168\.|10\.\d+\.\d+\.\d+|:8050|/projects/ser_", re.I)


# ── 입력 ────────────────────────────────────────────────────────────────────
def _read(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def load_content() -> dict:
    return json.loads(_read(os.path.join(SRC, "content.json")))


COMICS_DIR = os.path.join(ROOT, "guide", "comics")
GUIDE_SLUGS = ("chatgpt", "claude", "gemini", "grok", "skills")


def load_comics() -> list:
    """발행 승인된 회차만 돌려준다. 하나라도 규칙에 어긋나면 빌드를 멈춘다(조용히 건너뛰지 않는다)."""
    path = os.path.join(SRC, "comics.json")
    data = json.loads(_read(path)) if os.path.isfile(path) else {}
    eps = data.get("episodes", [])
    for ep in eps:
        problems = comic_problems(ep)
        if problems:
            raise SystemExit(f"comics.json: episode {ep.get('id')!r}: " + "; ".join(problems))
    # guide/comics/ 아래 파일은 링크가 없어도 공개된다 — 매니페스트에 없는 파일(초안일 수 있다)은 거부한다.
    listed = {pg["src"] for ep in eps for pg in ep["pages"]}
    if os.path.isdir(COMICS_DIR):
        for dirpath, _dirs, files in os.walk(COMICS_DIR):
            for name in files:
                rel = "/" + os.path.relpath(os.path.join(dirpath, name), ROOT).replace(os.sep, "/")
                if rel not in listed:
                    raise SystemExit(f"{rel}: not in comics.json — only approved episodes may sit under guide/comics/ "
                                     "(anything there is public even without a link)")
    return eps


def comic_problems(ep: dict) -> list:
    """발행 승인 회차만 사이트 레포에 들어온다 — 초안·내부 주소·사이트 밖 이미지는 빌드를 멈춘다."""
    p = []
    if ep.get("status") != "published":
        p.append("only status 'published' belongs here — drafts stay in Content Studio, never in the site repo")
    if not ep.get("approved_at"):
        p.append("approved_at is required (when the episode was approved in Content Studio)")
    if ep.get("guide") not in GUIDE_SLUGS:
        p.append(f"guide must be one of {', '.join(GUIDE_SLUGS)}")
    if ep.get("lang") not in LANGS:
        p.append("lang must be ko or en")
    if not ep.get("title"):
        p.append("title is required")
    pages = ep.get("pages") or []
    if not pages:
        p.append("no pages")
    for pg in pages:
        src = pg.get("src", "")
        if not src.startswith("/guide/comics/"):
            p.append(f"image must live under /guide/comics/: {src}")
        elif not os.path.isfile(os.path.join(ROOT, src.lstrip("/"))):
            p.append(f"image file missing: {src}")
        if not pg.get("alt"):
            p.append(f"alt text missing: {src}")
    if _PRIVATE.search(json.dumps(ep, ensure_ascii=False)):
        p.append("contains an internal/private address (localhost, LAN IP, :8050 or a studio project path)")
    return p


def chrome_blocks() -> dict:
    ref = _read(os.path.join(ROOT, "index.html"))
    return {kind: ref[slice(*cut(ref, kind, "index.html"))] for kind in BLOCKS}


def cut(text: str, kind: str, name: str) -> tuple[int, int]:
    """공유 블록이 있는 자리(시작, 끝)."""
    start, end = BLOCKS[kind]
    m = re.search(start, text)
    e = re.search(end, text[m.start():]) if m else None
    if not (m and e):
        raise SystemExit(f"{name}: shared block {kind} not found")
    return m.start(), m.start() + e.end()


def static_pages() -> list:
    """손으로 쓰는 화면(가이드가 아닌 것). 구글 소유 확인 파일은 화면이 아니다."""
    found = [f for f in sorted(os.listdir(ROOT)) if f.endswith(".html") and f != "index.html" and not f.startswith("google")]
    return found + [os.path.join(d, "index.html") for d in ("skill", "start")]


def skill_release() -> dict:
    """스킬 배포 정보는 /skill/ 페이지(felpra-skills tools/stage_site.py 가 쓰는 곳)가 정본이다."""
    src = _read(os.path.join(ROOT, "skill", "index.html"))
    rel = {}
    for key in ("version", "updated", "sha256", "tag"):
        m = re.search(r'data-skill="%s">([^<]+)<' % key, src)
        rel[key] = m.group(1).strip() if m else ""
    m = re.search(r'data-skill="pinned" href="([^"]+)"', src)
    rel["pinned"] = m.group(1) if m else ""
    return rel


# ── 문자열 도우미 ────────────────────────────────────────────────────────────
class Ctx:
    def __init__(self, content: dict):
        self.c = content
        self.site = content["site"]
        self.ui = content["ui"]

    def fmt(self, s: str) -> str:
        s = s.replace("{mcp_url}", self.site["mcp_url"])
        s = s.replace("{verified_on}", self.site["verified_on"])
        s = s.replace("{free_daily}", self.site["free_daily"])
        s = s.replace("{free_minute}", self.site["free_minute"])
        s = s.replace("{free_tools}", str(self.site["free_tools"]))
        return s

    def t(self, d, lang: str) -> str:
        if isinstance(d, dict):
            return self.fmt(d.get(lang) or d.get("en") or "")
        return self.fmt(d or "")

    def bi(self, tag: str, d, attrs: str = "") -> str:
        """두 언어를 같은 자리에 둔다(ko 먼저). 화면은 공유 CSS 가 data-lang 으로 하나만 보인다."""
        if not isinstance(d, dict):
            return f"<{tag}{attrs}>{self.fmt(d)}</{tag}>"
        return "".join(f'<{tag} data-l="{l}" lang="{l}"{attrs}>{self.t(d, l)}</{tag}>' for l in LANGS)

    def s(self, d) -> str:
        return self.bi("span", d)

    def u(self, key: str) -> str:
        return self.s(self.ui[key])

    def plain(self, d, lang: str) -> str:
        return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", self.t(d, lang)))).strip()


def esc(s: str) -> str:
    return html.escape(s, quote=True)


DEV = "developers"  # 이 이름으로 시작하는 slug 는 /guide/ 가 아니라 /developers/ 아래에 놓인다


def is_dev(slug: str) -> bool:
    return slug == DEV or slug.startswith(DEV + "/")


def page_path(slug: str) -> str:
    return f"/{slug}/" if is_dev(slug) else "/guide/" + (slug + "/" if slug else "")


def page_url(site: dict, slug: str) -> str:
    return site["base"] + page_path(slug)


# ── 블록 렌더러 ──────────────────────────────────────────────────────────────
class Renderer:
    def __init__(self, ctx: Ctx, slug: str, page: dict, comics: list, release: dict):
        self.x = ctx
        self.slug = slug
        self.page = page
        self.comics = [c for c in comics if c["guide"] == slug]
        self.release = release
        self.copy_n = 0
        self.sec_n = 0

    def _id(self, base: str) -> str:
        self.copy_n += 1
        return f"{base}{self.copy_n}"

    def copy_button(self, target: str, evt: str = "", primary: bool = False) -> str:
        cls = "btn copy-btn" + (" primary" if primary else "")
        ev = f' data-evt="{evt}"' if evt else ""
        return (f'<button class="{cls}" type="button" data-copy="{target}"{ev}>'
                f'<span class="lbl">{self.x.u("copy")}</span><span class="ok">{self.x.u("copied")}</span></button>')

    def code(self, c: dict) -> str:
        x = self.x
        cid = c.get("id") or self._id("code")
        label = x.bi("p", c["label"], ' class="cmd-label"') if c.get("label") else ""
        text = c["text"]
        evt = c.get("evt", "code_copy")
        wrap = " wrap" if c.get("wrap") else ""
        if isinstance(text, dict):
            body = "".join(
                f'<div class="cmd-wrap" data-l="{l}"><pre class="cmd{wrap}" id="{cid}-{l}">{esc(x.fmt(text[l]))}</pre>'
                f'{self.copy_button(cid + "-" + l, evt)}</div>' for l in LANGS)
        else:
            body = (f'<div class="cmd-wrap"><pre class="cmd" id="{cid}">{esc(x.fmt(text))}</pre>'
                    f'{self.copy_button(cid, evt)}</div>')
        return label + body

    def b_url(self, b: dict) -> str:
        x = self.x
        cid = self._id("mcpurl")
        hint = x.bi("p", b.get("hint") or x.ui["url_hint"], ' class="urlbox-hint"')
        return (f'<div class="urlbox"><p class="urlbox-h">{x.u("mcp_label")}</p>'
                f'<div class="urlbox-row"><code id="{cid}">{esc(x.site["mcp_url"])}</code>'
                f'{self.copy_button(cid, "mcp_copy", primary=True)}</div>{hint}</div>')

    def note(self, b: dict) -> str:
        return self.x.bi("p", b["note"], ' class="hint"') if b.get("note") else ""

    def step(self, st) -> str:
        """단계 하나 — 두 언어 문장, 또는 {text, code[], url} (url = 이 단계 안에 주소 상자)."""
        if not (isinstance(st, dict) and "text" in st):
            return f"<li>{self.x.s(st)}</li>"
        body = self.x.s(st["text"])
        body += "".join(self.code(c) for c in st.get("code", []))
        if st.get("url"):
            body += '<div class="urlbox-inline">' + self.b_url({"hint": st.get("url_hint")}) + "</div>"
        return f"<li>{body}</li>"

    def b_facts(self, b: dict) -> str:
        x = self.x
        rows = "".join(f'<div class="field"><dt>{x.s(i["k"])}</dt><dd>{x.s(i["v"])}</dd></div>' for i in b["items"])
        h = f'<h2 class="sr-only">{x.s(b["h"])}</h2>' if b.get("h") else ""
        return f'<section class="g-facts">{h}<dl class="fields">{rows}</dl></section>'

    def b_section(self, b: dict) -> str:
        x = self.x
        self.sec_n += 1
        sid = b.get("id") or f"s{self.sec_n}"
        parts = [f'<section class="g-sec" id="{sid}"><h2><span class="num">{self.sec_n:02d}</span>{x.s(b["h"])}</h2>']
        paras = b.get("p") or []
        for p in paras if isinstance(paras, list) else [paras]:
            parts.append(x.bi("p", p))
        if b.get("steps"):
            parts.append('<ol class="steps">' + "".join(self.step(st) for st in b["steps"]) + "</ol>")
        if b.get("list"):
            parts.append('<ul class="dots">' + "".join(f"<li>{x.s(i)}</li>" for i in b["list"]) + "</ul>")
        for c in b.get("code", []):
            parts.append(self.code(c))
        parts.append(self.note(b))
        parts.append("</section>")
        return "".join(parts)

    def b_question(self, b: dict) -> str:
        x = self.x
        self.sec_n += 1
        qid = self._id("q")
        h = b.get("h") or x.ui["first_question"]
        qs = "".join(f'<p class="qtext" data-l="{l}" lang="{l}" id="{qid}-{l}">{esc(x.t(b["q"], l))}</p>' for l in LANGS)
        btn = (f'<button class="btn copy-btn primary" type="button" data-copy-lang="{qid}" data-evt="question_copy">'
               f'<span class="lbl">{x.u("copy_question")}</span><span class="ok">{x.u("copied")}</span></button>')
        checks = ""
        if b.get("check"):
            checks = (f'<p class="qcheck-h">{x.u("how_to_check")}</p><ul class="dots">'
                      + "".join(f"<li>{x.s(c)}</li>" for c in b["check"]) + "</ul>")
        return (f'<section class="g-sec" id="{b.get("id", "first-question")}"><h2><span class="num">{self.sec_n:02d}</span>{x.s(h)}</h2>'
                f'<div class="qbox">{qs}<div class="qbox-act">{btn}</div></div>{checks}</section>')

    def b_faq(self, b: dict) -> str:
        x = self.x
        self.sec_n += 1
        sid = b.get("id") or f"s{self.sec_n}"
        items = []
        for it in b["items"]:
            iid = f' id="{it["id"]}"' if it.get("id") else ""
            items.append(f'<details class="faq"{iid}><summary>{x.s(it["q"])}</summary><div class="faq-a">{x.bi("p", it["a"])}</div></details>')
        h = f'<h2><span class="num">{self.sec_n:02d}</span>{x.s(b["h"])}</h2>' if b.get("h") else ""
        return f'<section class="g-sec" id="{sid}">{h}{"".join(items)}</section>'

    def b_cards(self, b: dict, pages: dict, nav: list) -> str:
        x = self.x
        cards = []
        for item in nav:
            pg = pages.get(item["slug"]) or {}
            card = pg.get("card")
            if not card:
                continue
            rows = "".join(f'<dt>{x.s(r["k"])}</dt><dd>{x.s(r["v"])}</dd>' for r in card["rows"])
            tags = "".join(f'<span class="badge {t.get("kind", "")}">{x.s(t["label"])}</span>' for t in card.get("tags", []))
            cards.append(
                f'<article class="card"><div class="card-head"><span class="mark" aria-hidden="true">{esc(card["mark"])}</span>'
                f'<h3>{esc(card["name"])}</h3></div><div class="card-tags">{tags}</div><dl>{rows}</dl>'
                f'<a class="btn primary" href="{page_path(item["slug"])}" data-evt="ai_select" data-evt-ai="{item["slug"]}">{x.u("see_guide")}</a></article>')
        self.sec_n += 1
        h = f'<h2><span class="num">{self.sec_n:02d}</span>{x.s(b["h"])}</h2>' if b.get("h") else ""
        p = x.bi("p", b["p"]) if b.get("p") else ""
        return f'<section class="g-sec" id="{b.get("id", "choose")}">{h}{p}<div class="cards">{"".join(cards)}</div>{self.note(b)}</section>'

    def b_steps3(self, b: dict) -> str:
        x = self.x
        self.sec_n += 1
        items = "".join(f'<li><span class="n">{i + 1}</span><b>{x.s(it["h"])}</b>{x.bi("p", it["p"])}</li>' for i, it in enumerate(b["items"]))
        return f'<section class="g-sec" id="{b.get("id", "how")}"><h2><span class="num">{self.sec_n:02d}</span>{x.s(b["h"])}</h2><ol class="steps3">{items}</ol></section>'

    def b_table(self, b: dict) -> str:
        x = self.x
        self.sec_n += 1
        head = "".join(f"<th scope=col>{x.s(c)}</th>" for c in b["cols"])
        rows = "".join("<tr>" + "".join((f"<th scope=row>{x.s(c)}</th>" if j == 0 else f"<td>{x.s(c)}</td>") for j, c in enumerate(r)) + "</tr>" for r in b["rows"])
        return (f'<section class="g-sec" id="{b.get("id", "compare")}"><h2><span class="num">{self.sec_n:02d}</span>{x.s(b["h"])}</h2>'
                f'<div class="tbl-wrap{" wide" if b.get("wide") else ""}"><table class="cmp"><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>'
                f'{self.note(b)}</section>')

    def link(self, it: dict, cls: str = "") -> str:
        x = self.x
        ev = f' data-evt="{it["evt"]}"' if it.get("evt") else ""
        c = f' class="{cls}"' if cls else ""
        if it.get("blog") is not None:
            href = "https://blog.felpra.ai/" + it["blog"]
            return f'<a{c} href="{href}" data-blog-path="{it["blog"]}"{ev}>'
        if it.get("ext"):
            return f'<a{c} href="{esc(it["href"])}" target="_blank" rel="noopener noreferrer"{ev}>'
        xl = " data-xlang" if it["href"].startswith("https://") else ""
        return f'<a{c} href="{esc(it["href"])}"{xl}{ev}>'

    def b_links(self, b: dict) -> str:
        x = self.x
        self.sec_n += 1
        items = "".join(
            f'<li>{self.link(it, "lnk")}<b>{x.s(it["label"])}{" ↗" if it.get("ext") else ""}</b>'
            f'{x.bi("span", it["desc"], ' class="lnk-d"') if it.get("desc") else ""}</a></li>' for it in b["items"])
        h = f'<h2><span class="num">{self.sec_n:02d}</span>{x.s(b["h"])}</h2>' if b.get("h") else ""
        p = x.bi("p", b["p"]) if b.get("p") else ""
        return f'<section class="g-sec" id="{b.get("id", "links-" + str(self.sec_n))}">{h}{p}<ul class="lnks">{items}</ul>{self.note(b)}</section>'

    def b_image(self, b: dict) -> str:
        """화면 그림 — 언어마다 따로 둔다. src 의 {l} 자리에 ko/en 이 들어간다."""
        x = self.x
        figs = "".join(
            f'<figure class="shot" data-l="{l}" lang="{l}"><img src="{esc(b["src"].replace("{l}", l))}" alt="{esc(x.plain(b["alt"], l))}" '
            f'width="{b["width"]}" height="{b["height"][l]}" loading="lazy" decoding="async"><figcaption>{x.t(b["caption"], l)}</figcaption></figure>'
            for l in LANGS)
        return f'<div class="shots{" narrow" if b.get("narrow") else ""}">{figs}</div>'

    def b_files(self, b: dict) -> str:
        """예제 파일을 접어서 싣는다 — 글이 아니라 developers/samples/ 의 실제 파일이 정본이다."""
        x = self.x
        self.sec_n += 1
        out = []
        for f in b["items"]:
            cid = self._id("file")
            href = "/developers/samples/" + f["path"]
            text = _read(os.path.join(ROOT, DEV, "samples", f["path"]))
            out.append(
                f'<details class="faq"><summary><span><code>{esc(f["path"])}</code> {x.s(f["desc"])}</span></summary><div class="faq-a">'
                f'<p><a href="{href}" download>{x.u("file_download")}</a></p>'
                f'<div class="cmd-wrap"><pre class="cmd tall" id="{cid}" tabindex="0">{esc(text)}</pre>{self.copy_button(cid, "code_copy")}</div></div></details>')
        return (f'<section class="g-sec" id="{b.get("id", "files")}"><h2><span class="num">{self.sec_n:02d}</span>{x.s(b["h"])}</h2>'
                f'{x.bi("p", b["p"]) if b.get("p") else ""}{"".join(out)}{self.note(b)}</section>')

    def b_callout(self, b: dict) -> str:
        x = self.x
        return f'<div class="callout {b.get("kind", "info")}">{x.bi("p", b["p"])}</div>'

    def b_skill_release(self, b: dict) -> str:
        x = self.x
        r = self.release
        self.sec_n += 1
        zip_url = "https://felpra.ai/skill/felpra-trading-intelligence.zip"
        return (
            f'<section class="g-sec" id="{b.get("id", "download")}"><h2><span class="num">{self.sec_n:02d}</span>{x.s(b["h"])}</h2>'
            f'<dl class="fields">'
            f'<div class="field"><dt>{x.u("skill_version")}</dt><dd><span data-skill-live="version">{esc(r["version"])}</span> · '
            f'{x.u("skill_updated")} <span data-skill-live="updated">{esc(r["updated"])}</span></dd></div>'
            f'<div class="field"><dt>{x.u("skill_file")}</dt><dd><a href="{zip_url}" download data-evt="skill_download">felpra-trading-intelligence.zip</a> '
            f'{x.u("skill_latest")}</dd></div>'
            f'<div class="field"><dt>SHA-256</dt><dd><code class="sha" data-skill-live="sha256">{esc(r["sha256"])}</code></dd></div>'
            f'<div class="field"><dt>{x.u("skill_more")}</dt><dd><a href="https://felpra.ai/skill/" data-xlang>felpra.ai/skill/</a> · '
            f'<a href="https://felpra.ai/skill/SKILL.md">SKILL.md</a></dd></div></dl>'
            f'<div class="cta-row"><a class="btn primary" href="{zip_url}" download data-evt="skill_download">{x.u("skill_download")}</a></div>'
            f'{self.note(b)}</section>')

    def b_examples(self, b: dict) -> str:
        x = self.x
        cards = []
        for i, ex in enumerate(b["items"], 1):
            qid = f"ex{i}"
            qs = "".join(f'<p class="ex-q" data-l="{l}" lang="{l}" id="{qid}-{l}">{esc(x.t(ex["q"], l))}</p>' for l in LANGS)
            other = "".join(
                f'<p class="ex-other" data-l="{l}" lang="{l}"><span class="ex-other-h">{x.t(x.ui["other_lang_q"], l)}</span> '
                f'<span lang="{o}">{esc(x.t(ex["q"], o))}</span></p>' for l, o in (("ko", "en"), ("en", "ko")))
            tools = " ".join(f"<code>{esc(tl)}</code>" for tl in ex["tools"])
            cards.append(
                f'<article class="ex" id="{ex["id"]}"><p class="ex-cat">{x.s(ex["cat"])}</p>{qs}'
                f'<div class="ex-act"><button class="btn copy-btn primary" type="button" data-copy-lang="{qid}" data-evt="example_copy" data-evt-example="{ex["id"]}">'
                f'<span class="lbl">{x.u("copy_question")}</span><span class="ok">{x.u("copied")}</span></button>'
                f'<button class="btn copy-btn" type="button" data-copy-lang="{qid}" data-copy-other="1" data-evt="example_copy" data-evt-example="{ex["id"]}">'
                f'<span class="lbl">{x.u("copy_other")}</span><span class="ok">{x.u("copied")}</span></button></div>{other}'
                f'<dl class="ex-dl"><dt>{x.u("ex_expect")}</dt><dd>{x.s(ex["expect"])}</dd>'
                f'<dt>{x.u("ex_tools")}</dt><dd>{tools}</dd>'
                f'<dt>{x.u("ex_time")}</dt><dd>{x.s(ex["time"])}</dd></dl></article>')
        self.sec_n += 1
        h = f'<h2><span class="num">{self.sec_n:02d}</span>{x.s(b["h"])}</h2>' if b.get("h") else ""
        return f'<section class="g-sec" id="{b.get("id", "examples")}">{h}<div class="ex-grid">{"".join(cards)}</div></section>'

    def b_comics(self, b: dict) -> str:
        if not self.comics:
            return ""
        x = self.x
        out = []
        for ep in self.comics:
            l = ep["lang"]
            title = x.t(ep["title"], l) if isinstance(ep["title"], dict) else ep["title"]
            n = len(ep["pages"])
            figs = "".join(
                f'<figure class="cv-page"><button class="cv-zoom" type="button" data-evt="comic_zoom" aria-label="{esc(x.t(x.ui["comic_zoom"], l))} {j + 1}">'
                f'<img src="{esc(pg["src"])}" alt="{esc(pg["alt"])}" width="{pg.get("width", 1080)}" height="{pg.get("height", 1920)}" loading="lazy" decoding="async"></button>'
                + (f'<figcaption>{esc(pg["text"])}</figcaption>' if pg.get("text") else "") + '</figure>'
                for j, pg in enumerate(ep["pages"]))
            out.append(
                f'<div class="cv" data-cv data-l="{l}" lang="{l}" data-evt-comic="{esc(ep["id"])}">'
                f'<p class="cv-title">{esc(title)}</p>'
                f'<div class="cv-track" tabindex="0" aria-roledescription="carousel" aria-label="{esc(title)}">{figs}</div>'
                f'<div class="cv-bar"><button class="btn cv-prev" type="button">{esc(x.t(x.ui["prev_page"], l))}</button>'
                f'<span class="cv-count" aria-live="polite">1 / {n}</span>'
                f'<button class="btn cv-next" type="button">{esc(x.t(x.ui["next_page"], l))}</button></div></div>')
        self.sec_n += 1
        langs = {ep["lang"] for ep in self.comics}
        # 이미지가 없는 언어에서는 이 칸 전체를 숨긴다 — 텍스트 가이드는 그대로.
        hide = "" if len(langs) == 2 else f' data-l="{langs.pop()}"'
        h = b.get("h") or x.ui["comic_h"]
        return (f'<section class="g-sec g-comic" id="comic"{hide}><h2><span class="num">{self.sec_n:02d}</span>{x.s(h)}</h2>'
                f'{"".join(out)}{x.bi("p", x.ui["comic_note"], ' class="hint"')}</section>')

    def render_blocks(self, pages: dict, nav: list) -> str:
        out = []
        for b in self.page.get("blocks", []):
            t = b["t"]
            if t == "cards":
                out.append(self.b_cards(b, pages, nav))
            else:
                out.append(getattr(self, "b_" + t)(b))
        if not any(b["t"] == "comics" for b in self.page.get("blocks", [])):
            out.append(self.b_comics({}))
        return "".join(out)


# ── 페이지 ──────────────────────────────────────────────────────────────────
CSS = """
/* 가이드 화면 — 블로그 문서 화면과 같은 모양: 제목은 세리프, 칸은 가는 선, 색은 강조색 하나 */
.g-wrap{display:grid;grid-template-columns:200px minmax(0,1fr);gap:56px;max-width:1120px;margin:0 auto;padding:104px 24px 24px;align-items:start}
.g-nav{position:sticky;top:84px}
.g-nav-h{margin:0 0 8px;color:var(--text-muted);font-size:13px;font-weight:600}
.g-nav ul{list-style:none;border-top:1px solid var(--border)}
.g-nav a{display:flex;align-items:center;min-height:40px;border-bottom:1px solid var(--border);color:var(--text-muted);font-size:14.5px;text-decoration:none;transition:color .2s}
.g-nav a:hover{color:var(--accent)}
.g-nav a[aria-current="page"]{color:var(--text);font-weight:600;box-shadow:inset 2px 0 0 var(--accent);padding-left:12px}
.g-nav .sep{height:14px}
.g-main{min-width:0;max-width:820px}
.g-crumb{margin:0 0 14px;color:var(--text-muted);font-size:13px}
.g-crumb a{color:inherit;text-decoration:underline;text-decoration-thickness:1px;text-decoration-color:var(--mid);text-underline-offset:3px}
.g-crumb a:hover{text-decoration-color:currentColor}
.section-label{margin-bottom:6px;color:var(--accent);font-size:13px;font-weight:600;line-height:1.5}
.section-title{margin-bottom:14px;font-family:var(--serif);font-size:clamp(28px,4vw,40px);font-weight:600;line-height:1.35;letter-spacing:-.01em;text-wrap:balance}
.lead{margin-bottom:12px;font-size:17px;line-height:1.8}
.g-meta{display:flex;flex-wrap:wrap;gap:8px;margin:16px 0 32px}
.badge{display:inline-flex;align-items:center;gap:5px;min-height:26px;padding:0 9px;border:1px solid var(--mid);border-radius:2px;color:var(--text-muted);font-size:13px;line-height:1.4}
.badge.ok{border-color:currentColor;color:var(--green)}
.badge.dev{border-color:currentColor;color:var(--blue)}
.badge.warn{border-style:dashed;border-color:currentColor;color:var(--text)}
.g-sec{scroll-margin-top:72px;margin:0;padding:30px 0 22px;border-top:1px solid var(--border)}
.g-sec h2{display:flex;align-items:baseline;gap:12px;margin-bottom:14px;font-family:var(--serif);font-size:21px;font-weight:600;line-height:1.5;letter-spacing:-.01em}
.g-sec h2 .num{flex-shrink:0;color:var(--text-muted);font-family:var(--font);font-size:13px;letter-spacing:0;font-variant-numeric:tabular-nums}
.g-sec p{margin-bottom:12px;font-size:16px;line-height:1.8}
.g-sec a,.g-facts a,.faq-a a,.g-disc a{color:var(--accent);text-decoration:underline;text-decoration-thickness:1px;text-decoration-color:var(--mid);text-underline-offset:4px}
.g-sec a:hover,.g-facts a:hover,.faq-a a:hover,.g-disc a:hover{text-decoration-color:currentColor}
.g-sec b,.g-sec strong{font-weight:600}
ol.steps{margin:0 0 14px 22px}
ol.steps>li{margin-bottom:12px;padding-left:4px;font-size:16px;line-height:1.8}
ol.steps>li::marker{color:var(--accent);font-weight:600}
ul.dots{list-style:none;margin:0 0 14px}
ul.dots li{position:relative;margin-bottom:8px;padding-left:18px;font-size:16px;line-height:1.8}
ul.dots li::before{content:'';position:absolute;left:2px;top:.8em;width:5px;height:5px;border-radius:50%;background:var(--accent)}
.hint{color:var(--text-muted);font-size:14px !important;line-height:1.75 !important}
code{padding:1px 5px;border-radius:3px;background:var(--panel-bg);font-family:var(--mono);font-size:.86em;word-break:break-word}
code.sha{word-break:break-all}
.fields{margin:4px 0 20px;border-top:1px solid var(--text)}
.field{display:grid;grid-template-columns:150px minmax(0,1fr);gap:20px;padding:12px 0;border-bottom:1px solid var(--border)}
.field dt{font-size:15px;font-weight:600;line-height:1.7}
.field dd{font-size:15px;line-height:1.75}
.g-facts{margin:0 0 36px}
.sr-only,.sr-status{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;min-height:44px;padding:0 16px;border:1px solid var(--mid);border-radius:4px;background:transparent;color:var(--text);font-family:var(--font);font-size:14px;font-weight:500;text-decoration:none !important;cursor:pointer;transition:border-color .2s,color .2s}
.g-sec a.btn{color:var(--text)}
.btn:hover{border-color:currentColor}
.btn.primary,.g-sec a.btn.primary{border-color:var(--accent);background:var(--accent);color:var(--bg);font-weight:600}
.g-main a:focus-visible,.g-main button:focus-visible,.g-nav a:focus-visible,.cv-track:focus-visible,details.faq summary:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
.copy-btn .ok{display:none}
.copy-btn.done .lbl{display:none}
.copy-btn.done .ok{display:inline}
.copy-btn.done{border-color:currentColor;background:transparent;color:var(--green)}
.urlbox{margin:0 0 32px;padding:18px 20px;border-left:3px solid var(--accent);background:var(--card-bg)}
.urlbox-inline .urlbox{margin:10px 0 4px}
.urlbox-h{margin:0 0 8px !important;font-size:14px !important;font-weight:600 !important}
.urlbox-row{display:flex;flex-wrap:wrap;align-items:center;gap:10px}
.urlbox-row code{padding:9px 12px;border-radius:4px;background:var(--bg);border:1px solid var(--border);font-size:16px;user-select:all}
.urlbox-hint{margin:10px 0 0 !important;color:var(--text-muted);font-size:14px !important;line-height:1.7 !important}
.cmd-label{margin:8px 0 4px !important;color:var(--text-muted);font-size:14px !important;font-weight:500 !important}
.cmd-wrap{position:relative;margin:6px 0 14px}
.cmd{display:block;padding:12px 96px 12px 14px;border-radius:4px;background:var(--card-bg);font-family:var(--mono);font-size:13px;line-height:1.75;overflow-x:auto;white-space:pre}
.cmd-wrap .copy-btn{position:absolute;top:5px;right:5px;min-height:36px;padding:0 12px;background:var(--bg);font-size:13px}
.qbox{margin:0 0 14px;padding:16px 20px;border-left:3px solid var(--accent);background:var(--card-bg)}
.qtext{margin:0 0 12px !important;font-size:17px !important;font-weight:600 !important;line-height:1.6 !important}
.qcheck-h{margin:0 0 6px !important;font-size:14px !important;font-weight:600 !important}
.callout{margin:0 0 28px;padding:14px 18px;background:var(--card-bg)}
.callout p{margin:0;font-size:15px;line-height:1.75}
.callout.warn{border-left:3px solid var(--up)}
.callout.warn p::before{content:'! ';color:var(--up);font-weight:600}
details.faq{scroll-margin-top:72px;border-bottom:1px solid var(--border)}
details.faq:first-of-type{border-top:1px solid var(--text)}
details.faq summary{display:flex;align-items:center;justify-content:space-between;gap:12px;min-height:52px;padding:12px 0;font-size:16px;font-weight:600;line-height:1.55;cursor:pointer;list-style:none}
details.faq summary::-webkit-details-marker{display:none}
details.faq summary::after{content:'+';flex-shrink:0;color:var(--accent);font-size:20px;font-weight:400}
details.faq[open] summary::after{content:'\\2212'}
.faq-a{padding:0 0 10px}
.faq-a p{margin-bottom:10px;font-size:15.5px;line-height:1.8}
.cards{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;margin:0 0 12px}
.card{display:flex;flex-direction:column;gap:12px;padding:20px;border:1px solid var(--border);border-radius:6px}
.card-head{display:flex;align-items:center;gap:12px}
.card h3{font-size:19px;font-weight:600}
.mark{display:inline-flex;align-items:center;justify-content:center;width:40px;height:40px;border-radius:4px;background:var(--panel-bg);color:var(--accent);font-size:13px;font-weight:600}
.card-tags{display:flex;flex-wrap:wrap;gap:6px}
.card dl{display:grid;grid-template-columns:auto minmax(0,1fr);gap:6px 14px;font-size:14px;line-height:1.7}
.card dt{color:var(--text-muted);white-space:nowrap}
.card .btn{margin-top:auto;align-self:flex-start}
.steps3{list-style:none;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:24px;border-top:1px solid var(--text)}
.steps3 li{padding:16px 0 4px}
.steps3 .n{display:block;margin-bottom:4px;color:var(--accent);font-size:14px;font-weight:600}
.steps3 b{display:block;margin-bottom:4px;font-size:16px}
.steps3 p{margin:0 !important;font-size:15px !important;line-height:1.75 !important}
.tbl-wrap{margin:0 0 12px;border-top:1px solid var(--text);overflow-x:auto}
table.cmp{width:100%;border-collapse:collapse;font-size:15px;line-height:1.7}
table.cmp th,table.cmp td{padding:11px 18px 11px 0;border-bottom:1px solid var(--border);text-align:left;vertical-align:top}
table.cmp thead th{color:var(--text-muted);font-size:13px;font-weight:400}
table.cmp tbody th{font-weight:600;white-space:nowrap}
.lnks{list-style:none;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 28px;margin:0 0 12px;border-top:1px solid var(--text)}
.lnks a.lnk{display:flex;flex-direction:column;gap:2px;height:100%;padding:14px 0;border-bottom:1px solid var(--border);color:var(--text);text-decoration:none !important}
.lnks a.lnk b{font-size:16px;text-decoration:underline;text-decoration-thickness:1px;text-decoration-color:var(--mid);text-underline-offset:4px}
.lnks a.lnk:hover b{text-decoration-color:currentColor}
.lnk-d{color:var(--text-muted);font-size:14px;line-height:1.7}
.cta-row{display:flex;flex-wrap:wrap;gap:10px;margin:4px 0 12px}
.ex-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
.ex{scroll-margin-top:72px;display:flex;flex-direction:column;padding:18px 20px;border:1px solid var(--border);border-radius:6px}
.ex-cat{margin:0 0 4px !important;color:var(--accent);font-size:13px !important;font-weight:600 !important}
.ex-q{margin:0 0 12px !important;font-size:17px !important;font-weight:600 !important;line-height:1.6 !important}
.ex-act{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 8px}
.ex-act .btn{padding:0 14px}
.ex-other{margin:0 0 12px !important;color:var(--text-muted);font-size:14px !important;line-height:1.65 !important}
.ex-other-h{color:var(--text)}
.ex-dl{display:grid;grid-template-columns:auto minmax(0,1fr);gap:6px 14px;margin-top:auto;padding-top:12px;border-top:1px solid var(--border);font-size:14px;line-height:1.7}
.ex-dl dt{color:var(--text-muted);white-space:nowrap}
.g-pn{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;margin:20px 0 40px}
.g-pn a{display:flex;flex-direction:column;gap:2px;padding:14px 18px;border:1px solid var(--border);border-radius:6px;color:var(--text);text-decoration:none;transition:border-color .2s}
.g-pn a:hover{border-color:var(--accent)}
.g-pn a.next{grid-column:2;text-align:right}
.g-pn small{color:var(--text-muted);font-size:13px}
.g-pn b{font-size:16px;font-weight:600}
.g-src{margin-bottom:20px;padding-top:20px;border-top:1px solid var(--border)}
.g-src h2{margin-bottom:10px;font-size:15px;font-weight:600}
.g-src ul{list-style:none}
.g-src li{margin-bottom:4px;color:var(--text-muted);font-size:14px;line-height:1.75}
.g-src a{color:var(--text);text-decoration:underline;text-decoration-thickness:1px;text-decoration-color:var(--mid);text-underline-offset:3px}
.g-src a:hover{text-decoration-color:currentColor}
.g-disc{color:var(--text-muted);font-size:14px;line-height:1.75}
.cv{margin:0 0 14px;padding:14px;border:1px solid var(--border);border-radius:6px}
.cv-title{margin:0 0 10px !important;font-size:15px !important;font-weight:600 !important}
.cv-track{display:flex;gap:12px;overflow-x:auto;scroll-snap-type:x mandatory;scrollbar-width:none;-webkit-overflow-scrolling:touch;border-radius:4px}
.cv-track::-webkit-scrollbar{display:none}
.cv-page{flex:0 0 100%;scroll-snap-align:center;display:flex;flex-direction:column;align-items:center;margin:0}
.cv-page figcaption{margin-top:8px;color:var(--text-muted);font-size:14px;line-height:1.7;white-space:pre-line}
.cv-zoom{display:block;width:min(100%,380px);padding:0;border:0;background:transparent;cursor:zoom-in}
.cv-zoom img{display:block;width:100%;height:auto;border-radius:4px;background:var(--card-bg)}
.cv-bar{display:flex;align-items:center;justify-content:center;gap:14px;margin-top:10px}
.cv-count{min-width:56px;color:var(--text-muted);font-size:14px;text-align:center}
.cv-dialog{max-width:96vw;max-height:96vh;padding:0;border:0;background:transparent}
.cv-dialog::backdrop{background:rgba(0,0,0,.82)}
.cv-dialog img{display:block;width:auto;max-width:96vw;height:auto;max-height:88vh;border-radius:4px}
.cv-dialog .btn{display:flex;margin:10px auto 0;background:var(--bg)}
.shots{margin:0 0 28px}
.shot img{display:block;width:100%;height:auto;border:1px solid var(--border);border-radius:4px}
.shots.narrow .shot{max-width:380px}
.shot figcaption{margin-top:8px;color:var(--text-muted);font-size:14px;line-height:1.7}
.cmd.tall{max-height:520px;overflow:auto}
.cmd.wrap{padding:52px 16px 16px;white-space:pre-wrap;overflow-wrap:anywhere}
@media(max-width:960px){
  .g-wrap{grid-template-columns:minmax(0,1fr);gap:0;padding:72px 20px 16px}
  .g-nav{position:static;margin:0 -20px 24px;border-bottom:1px solid var(--border);overflow-x:auto;scrollbar-width:none}
  .g-nav::-webkit-scrollbar{display:none}
  .g-nav-h,.g-nav .sep{display:none}
  .g-nav ul{display:flex;gap:20px;width:max-content;padding:0 20px;border:0}
  .g-nav a{min-height:44px;border:0;white-space:nowrap}
  .g-nav a[aria-current="page"]{padding-left:0;box-shadow:inset 0 -2px 0 var(--accent)}
}
@media(max-width:768px){
  .tbl-wrap.wide table{min-width:660px}
  .cards,.ex-grid,.steps3,.lnks{grid-template-columns:minmax(0,1fr)}
  .steps3{gap:0}
  .steps3 li{padding:14px 0;border-bottom:1px solid var(--border)}
  .field{grid-template-columns:minmax(0,1fr);gap:2px}
  .urlbox-row code{width:100%;font-size:14px}
  .urlbox-row .btn{width:100%}
  .cmd{padding-top:16px;padding-bottom:16px}
  .cmd-wrap .copy-btn{min-height:44px}
  .g-pn{grid-template-columns:minmax(0,1fr)}
  .g-pn a.next{grid-column:1}
}
""".strip("\n")

SCRIPT = r"""
<script>
/* FELPRA guide page script (generated by _guide/build.py). */
var GUIDE = %(meta)s;

/* Event hooks: named points for future measurement. Nothing is sent anywhere —
   the privacy policy (felpra.ai/privacy, section 08) says the site uses no analytics or tracking scripts.
   Events are kept in this tab only (window.felpraGuideEvents) and dispatched as 'felpra:guide' DOM events. */
window.felpraGuideEvents = [];
function guideEvent(name, data) {
  var ev = { name: name, page: GUIDE.slug, lang: document.documentElement.getAttribute('data-lang'), at: Date.now() };
  if (data) for (var k in data) ev[k] = data[k];
  window.felpraGuideEvents.push(ev);
  try { document.dispatchEvent(new CustomEvent('felpra:guide', { detail: ev })); } catch (e) {}
}

function setLang(lang) {
  var root = document.documentElement;
  root.setAttribute('data-lang', lang);
  root.lang = lang;
  try { localStorage.setItem('oqz-lang', lang); } catch (e) {}
  document.title = GUIDE.titles[lang];
}
setLang(document.documentElement.getAttribute('data-lang') === 'en' ? 'en' : 'ko');
guideEvent('guide_view');
(function () {
  var a = document.querySelectorAll('.oqz-header a[href^="https://felpra.ai' + GUIDE.root + '"]');
  for (var i = 0; i < a.length; i++) a[i].setAttribute('aria-current', 'page');
})();

document.addEventListener('click', function (e) {
  var el = e.target.closest ? e.target.closest('[data-evt]') : null;
  if (!el || el.tagName === 'BUTTON') return;
  var d = {};
  if (el.getAttribute('data-evt-ai')) d.ai = el.getAttribute('data-evt-ai');
  guideEvent(el.getAttribute('data-evt'), d);
});

/* Copy buttons. data-copy = element id; data-copy-lang = id prefix (+ -ko / -en), current language unless data-copy-other. */
(function () {
  function legacyCopy(text) {
    return new Promise(function (resolve, reject) {
      var ta = document.createElement('textarea');
      ta.value = text; ta.setAttribute('readonly', ''); ta.style.position = 'fixed'; ta.style.top = '0'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select();
      var ok = false;
      try { ok = document.execCommand('copy'); } catch (err) {}
      document.body.removeChild(ta);
      if (ok) resolve(); else reject();
    });
  }
  /* Clipboard API first; if the browser refuses (permission, insecure context), fall back to execCommand. */
  function writeText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText && window.isSecureContext) {
      return navigator.clipboard.writeText(text).catch(function () { return legacyCopy(text); });
    }
    return legacyCopy(text);
  }
  function announce(btn, ok) {
    var live = document.getElementById('copyStatus');
    var lang = document.documentElement.getAttribute('data-lang') === 'en' ? 'en' : 'ko';
    if (live) live.textContent = GUIDE.copyMsg[ok ? 'ok' : 'fail'][lang];
    if (!ok) return;
    btn.classList.add('done');
    setTimeout(function () { btn.classList.remove('done'); }, 1600);
  }
  var buttons = document.querySelectorAll('button[data-copy], button[data-copy-lang]');
  for (var i = 0; i < buttons.length; i++) {
    buttons[i].addEventListener('click', function () {
      var btn = this, id = btn.getAttribute('data-copy');
      if (!id) {
        var lang = document.documentElement.getAttribute('data-lang') === 'en' ? 'en' : 'ko';
        if (btn.getAttribute('data-copy-other')) lang = lang === 'en' ? 'ko' : 'en';
        id = btn.getAttribute('data-copy-lang') + '-' + lang;
      }
      var el = document.getElementById(id);
      if (!el) return;
      writeText(el.textContent.trim()).then(function () { announce(btn, true); }, function () { announce(btn, false); });
      var d = {};
      if (btn.getAttribute('data-evt-example')) d.example = btn.getAttribute('data-evt-example');
      if (btn.getAttribute('data-evt')) guideEvent(btn.getAttribute('data-evt'), d);
    });
  }
})();

/* Skill release: /skill/ is the source of truth (felpra-skills stage_site.py writes it). The values built into
   this page are a fallback; the live ones replace them when the page loads. */
(function () {
  var slots = document.querySelectorAll('[data-skill-live]');
  if (!slots.length || !window.fetch || !window.DOMParser) return;
  fetch('/skill/', { credentials: 'omit' }).then(function (r) { return r.ok ? r.text() : null; }).then(function (text) {
    if (!text) return;
    var doc = new DOMParser().parseFromString(text, 'text/html');
    for (var i = 0; i < slots.length; i++) {
      var src = doc.querySelector('[data-skill="' + slots[i].getAttribute('data-skill-live') + '"]');
      if (src && src.textContent.trim()) slots[i].textContent = src.textContent.trim();
    }
  }).catch(function () {});
})();

/* Instagram comic viewer: swipe (scroll-snap), previous/next buttons, page count, tap to zoom. */
(function () {
  var viewers = document.querySelectorAll('[data-cv]');
  if (!viewers.length) return;
  var dialog = document.createElement('dialog');
  dialog.className = 'cv-dialog';
  dialog.innerHTML = '<img alt=""><button class="btn" type="button"></button>';
  document.body.appendChild(dialog);
  var dImg = dialog.querySelector('img'), dBtn = dialog.querySelector('button');
  dBtn.addEventListener('click', function () { dialog.close(); });
  dialog.addEventListener('click', function (e) { if (e.target === dialog) dialog.close(); });
  for (var v = 0; v < viewers.length; v++) (function (cv) {
    var track = cv.querySelector('.cv-track'), pages = cv.querySelectorAll('.cv-page');
    var count = cv.querySelector('.cv-count'), n = pages.length, seen = false;
    function current() { return Math.round(track.scrollLeft / Math.max(1, track.clientWidth)); }
    function go(i) {
      i = Math.max(0, Math.min(n - 1, i));
      track.scrollTo({ left: i * (track.scrollWidth / n), behavior: 'smooth' });
    }
    function update() {
      count.textContent = (current() + 1) + ' / ' + n;
      if (!seen) { seen = true; guideEvent('comic_view', { comic: cv.getAttribute('data-evt-comic') }); }
    }
    track.addEventListener('scroll', function () { window.requestAnimationFrame(function () { count.textContent = (current() + 1) + ' / ' + n; }); }, { passive: true });
    cv.querySelector('.cv-prev').addEventListener('click', function () { go(current() - 1); update(); });
    cv.querySelector('.cv-next').addEventListener('click', function () { go(current() + 1); update(); });
    track.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowRight') { e.preventDefault(); go(current() + 1); update(); }
      if (e.key === 'ArrowLeft') { e.preventDefault(); go(current() - 1); update(); }
    });
    var zooms = cv.querySelectorAll('.cv-zoom');
    for (var z = 0; z < zooms.length; z++) zooms[z].addEventListener('click', function () {
      var img = this.querySelector('img');
      var lang = document.documentElement.getAttribute('data-lang') === 'en' ? 'en' : 'ko';
      dImg.src = img.currentSrc || img.src; dImg.alt = img.alt; dBtn.textContent = GUIDE.close[lang];
      if (dialog.showModal) dialog.showModal(); else window.open(dImg.src, '_self');
      update();
    });
  })(viewers[v]);
})();
</script>
""".strip("\n")


def json_ld(x: Ctx, slug: str, page: dict, nav_labels: dict) -> str:
    site = x.site
    url = page_url(site, slug)
    crumbs = [{"@type": "ListItem", "position": 1, "name": "FELPRA", "item": site["base"] + "/"},
              {"@type": "ListItem", "position": 2, "name": x.plain(x.ui["dev_menu" if is_dev(slug) else "guide_menu"], "ko"),
               "item": page_url(site, DEV if is_dev(slug) else "")}]
    if slug not in ("", DEV):
        crumbs.append({"@type": "ListItem", "position": 3, "name": x.plain(nav_labels[slug], "ko"), "item": url})
    graph = [{"@type": "BreadcrumbList", "itemListElement": crumbs}]
    base = {
        "@id": url + "#page", "url": url, "name": x.plain(page["seo_title"], "ko"),
        "alternateName": x.plain(page["seo_title"], "en"),
        "description": x.plain(page["description"], "ko"), "inLanguage": ["ko", "en"],
        "dateModified": page.get("verified", {}).get("docs") or page.get("updated") or site["verified_on"],
        "isPartOf": {"@type": "WebSite", "name": "FELPRA", "url": site["base"] + "/"},
        "publisher": {"@type": "Organization", "name": "FELPRA", "url": site["base"] + "/",
                      "logo": site["base"] + "/images/opt/logo-128.webp"},
    }
    kind = page.get("schema", "article")
    if kind == "faq":
        qa = []
        for b in page.get("blocks", []):
            if b["t"] == "faq":
                for it in b["items"]:
                    qa.append({"@type": "Question", "name": x.plain(it["q"], "ko"),
                               "acceptedAnswer": {"@type": "Answer", "text": x.plain(it["a"], "ko")}})
        graph.append(dict(base, **{"@type": "FAQPage", "mainEntity": qa}))
    elif kind == "howto":
        steps = []
        for b in page.get("blocks", []):
            if b["t"] == "section" and b.get("steps") and b.get("howto"):
                for st in b["steps"]:
                    text = st["text"] if isinstance(st, dict) and "text" in st else st
                    steps.append({"@type": "HowToStep", "text": x.plain(text, "ko")})
        graph.append(dict(base, **{"@type": "HowTo", "step": steps,
                                   "tool": [{"@type": "HowToTool", "name": "FELPRA MCP " + site["mcp_url"]}],
                                   "estimatedCost": {"@type": "MonetaryAmount", "currency": "KRW", "value": "0"}}))
    elif kind == "collection":
        graph.append(dict(base, **{"@type": "CollectionPage"}))
    else:
        graph.append(dict(base, **{"@type": "TechArticle", "headline": x.plain(page["h1"], "ko")}))
    data = {"@context": "https://schema.org", "@graph": graph}
    return '<script type="application/ld+json">\n' + json.dumps(data, ensure_ascii=False, indent=1).replace("</", "<\\/") + "\n</script>"


def render_page(x: Ctx, slug: str, pages: dict, nav: list, chrome: dict, comics: list, release: dict) -> str:
    page = pages[slug]
    site = x.site
    url = page_url(site, slug)
    nav_labels = {n["slug"]: n["label"] for n in nav}
    root = DEV if is_dev(slug) else ""
    menu = "dev_menu" if root else "guide_menu"
    r = Renderer(x, slug, page, comics, release)
    body = r.render_blocks(pages, nav)

    titles = {l: x.plain(page["seo_title"], l) + (" — FELPRA" if slug != root else "") for l in LANGS}
    desc = x.plain(page["description"], "ko") + " " + x.plain(page["description"], "en")

    # 가이드 메뉴 — 페이지가 있는 것만(인스타툰은 발행 회차가 생겨야 나타난다).
    items, group = [], None
    for n in nav:
        if n["slug"] not in pages:
            continue
        if n.get("group") != group:  # 묶음이 바뀌는 자리에 구분선(묶음 첫 항목이 없어도 다음 항목 앞에 그린다)
            if group is not None or n.get("group"):
                items.append('<li class="sep" aria-hidden="true"></li>')
            group = n.get("group")
        cur = ' aria-current="page"' if n["slug"] == slug else ""
        items.append(f'<li><a href="{page_path(n["slug"])}"{cur}>{x.s(n["label"])}</a></li>')
    gnav = f'<nav class="g-nav" aria-label="FELPRA {"developers" if root else "guide"}"><p class="g-nav-h">{x.u(menu)}</p><ul>{"".join(items)}</ul></nav>'

    crumb = f'<a href="https://felpra.ai/" data-xlang>FELPRA</a> › '
    crumb += (f'<a href="{page_path(root)}">{x.u(menu)}</a> › {x.s(nav_labels[slug])}' if slug != root else x.u(menu))

    ver = page.get("verified") or {}
    badges = []
    if ver.get("docs"):
        badges.append(f'<span class="badge">{x.u("docs_checked")} {esc(ver["docs"])}</span>')
    if "live" in ver:
        if ver["live"]:
            badges.append(f'<span class="badge ok">{x.s(ver["live"]["note"])} {esc(ver["live"]["date"])}</span>')
        else:
            badges.append(f'<span class="badge warn">{x.u("not_live")}</span>')
    for t in page.get("badges", []):
        badges.append(f'<span class="badge {t.get("kind", "")}">{x.s(t["label"])}</span>')
    meta = f'<div class="g-meta">{"".join(badges)}</div>' if badges else ""

    # 이전·다음 가이드
    order = [n["slug"] for n in nav if n["slug"] in pages and not n.get("no_pn")]
    pn = ""
    if slug in order:
        i = order.index(slug)
        prev_s = order[i - 1] if i > 0 else None
        next_s = order[i + 1] if i + 1 < len(order) else None
        if prev_s is not None:
            pn += f'<a class="prev" href="{page_path(prev_s)}"><small>{x.u("prev")}</small><b>{x.s(nav_labels[prev_s])}</b></a>'
        if next_s is not None:
            pn += f'<a class="next" href="{page_path(next_s)}"><small>{x.u("next")}</small><b>{x.s(nav_labels[next_s])}</b></a>'
        pn = f'<nav class="g-pn" aria-label="Guide pages">{pn}</nav>' if pn else ""

    src = ""
    if page.get("sources"):
        lis = "".join(
            f'<li><a href="{esc(s["url"])}" target="_blank" rel="noopener noreferrer">{x.s(s["title"])} ↗</a> · {x.u("checked_on")} {esc(s.get("checked", site["verified_on"]))}</li>'
            for s in page["sources"])
        src = f'<section class="g-src"><h2>{x.u("sources")}</h2><ul>{lis}</ul>{x.bi("p", x.ui["sources_note"], ' class="hint"')}</section>'

    disc = x.bi("p", x.ui["disclaimer"], ' class="g-disc"')
    label = x.bi("div", page["label"], ' class="section-label"') if page.get("label") else ""
    lead = "".join(x.bi("p", p, ' class="lead"') for p in (page["lead"] if isinstance(page["lead"], list) else [page["lead"]]))

    meta_js = json.dumps({
        "slug": slug or "start", "root": page_path(root), "titles": titles,
        "copyMsg": {"ok": {l: x.plain(x.ui["copied_status"], l) for l in LANGS},
                    "fail": {l: x.plain(x.ui["copy_failed"], l) for l in LANGS}},
        "close": {l: x.plain(x.ui["close"], l) for l in LANGS},
    }, ensure_ascii=False)

    og_type = "website" if slug == root else "article"
    script = SCRIPT % {"meta": meta_js}
    head = f"""<!DOCTYPE html>
<html lang="ko" data-lang="ko" data-theme="dark">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{esc(titles["ko"])}</title>
<meta name="description" content="{esc(desc)}">
<meta name="robots" content="index,follow">
<link rel="canonical" href="{url}">
<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="FELPRA">
<meta property="og:url" content="{url}">
<meta property="og:title" content="{esc(titles["ko"])}">
<meta property="og:description" content="{esc(x.plain(page["description"], "ko"))}">
<meta property="og:image" content="https://felpra.ai/images/opt/og-image.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:locale" content="ko_KR">
<meta property="og:locale:alternate" content="en_US">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(titles["ko"])}">
<meta name="twitter:description" content="{esc(x.plain(page["description"], "ko"))}">
<meta name="twitter:image" content="https://felpra.ai/images/opt/og-image.png">
<link rel="icon" href="https://felpra.ai/images/opt/favicon-64.png" type="image/png">
<link rel="apple-touch-icon" href="https://felpra.ai/images/opt/apple-touch-icon.png">
<link rel="preconnect" href="https://fonts.bunny.net" crossorigin>
<link href="https://felpra.ai/fonts.css" rel="stylesheet">
<!--
  felpra.ai{page_path(slug)}: GENERATED by _guide/build.py from _guide/{"developers" if root else "content"}.json — edit the JSON, then rebuild.
  Both languages are in the HTML (data-l="ko" / data-l="en"); the shared oqz:boot script picks one (without
  JavaScript the page shows Korean, its static default). Shares the oqz:tokens / oqz:boot / oqz:chrome blocks with every page.
-->
{json_ld(x, slug, page, nav_labels)}
<style>
{chrome["tokens"]}

{CSS}

{chrome["css"]}
</style>
{chrome["boot"]}
</head>
<body>

{chrome["header"]}

<!--email_off-->
<div class="g-wrap">
{gnav}
<main class="g-main" id="main">
<p class="g-crumb">{crumb}</p>
{label}
<h1 class="section-title">{x.s(page["h1"])}</h1>
{lead}
{meta}
{body}
{pn}
{src}
{disc}
<p class="sr-status" id="copyStatus" role="status" aria-live="polite"></p>
</main>
</div>
<!--/email_off-->

{chrome["footer"]}

{chrome["js"]}

{script}
</body>
</html>
"""
    return head


def instagram_page(content: dict, comics: list) -> dict | None:
    """발행 승인된 회차가 하나라도 있을 때만 인스타툰 모음 페이지를 만든다(빈 페이지 금지)."""
    if not comics:
        return None
    tpl = content.get("instagram_page")
    if not tpl:
        return None
    page = json.loads(json.dumps(tpl))
    page["blocks"] = [{"t": "comics"}] + page.get("blocks", [])
    return page


def build(check: bool = False) -> int:
    content = load_content()
    comics = load_comics()
    x = Ctx(content)
    chrome = chrome_blocks()
    release = skill_release()
    pages = dict(content["pages"])
    ig = instagram_page(content, comics)
    if ig:
        pages["instagram"] = ig
    nav = content["nav"]
    outputs = {}
    for slug in pages:
        if slug == "instagram":
            # 모음 페이지의 이미지 칸 = 모든 회차
            all_eps = [dict(ep, guide="instagram") for ep in comics]
            outputs[slug] = render_page(x, slug, pages, nav, chrome, all_eps, release)
        else:
            outputs[slug] = render_page(x, slug, pages, nav, chrome, comics, release)

    # 개발자 화면: 내용만 다른 파일에 있고 만드는 법은 같다.
    dev = json.loads(_read(os.path.join(SRC, "developers.json")))
    x.ui = {**x.ui, **dev["ui"]}
    for page in dev["pages"].values():
        page["updated"] = dev["updated"]
    for slug in dev["pages"]:
        outputs[slug] = render_page(x, slug, dev["pages"], dev["nav"], chrome, [], release)

    changed = []
    # 피클 미니앱 폴더는 통째로 옮겨 쓰므로 공통 클라이언트의 사본을 둔다.
    client, copy = (os.path.join(ROOT, DEV, "samples", *p) for p in (("felpra_client.py",), ("pickle-mini-app", "felpra_client.py")))
    if not os.path.isfile(copy) or _read(copy) != _read(client):
        changed.append(os.path.relpath(copy, ROOT))
        if not check:
            with open(copy, "w", encoding="utf-8", newline="\n") as f:
                f.write(_read(client))
    for slug, text in outputs.items():
        path = os.path.join(ROOT, *page_path(slug).strip("/").split("/"), "index.html")
        old = _read(path) if os.path.isfile(path) else None
        if old != text:
            changed.append(os.path.relpath(path, ROOT))
            if not check:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8", newline="\n") as f:
                    f.write(text)

    for name in static_pages():
        path = os.path.join(ROOT, name)
        old = text = _read(path)
        for kind, block in chrome.items():
            a, b = cut(text, kind, name)
            text = text[:a] + block + text[b:]
        if old != text:
            changed.append(name + " (shared blocks)")
            if not check:
                with open(path, "w", encoding="utf-8", newline="\n") as f:
                    f.write(text)

    # 만들지 않게 된 페이지(예: 인스타툰 회차가 모두 내려간 경우)는 지운다.
    if os.path.isdir(OUT):
        for name in sorted(os.listdir(OUT)):
            p = os.path.join(OUT, name, "index.html")
            if name != "comics" and os.path.isfile(p) and name not in pages:
                changed.append(os.path.relpath(p, ROOT) + " (removed)")
                if not check:
                    os.remove(p)
                    if not os.listdir(os.path.dirname(p)):
                        os.rmdir(os.path.dirname(p))

    # sitemap: guide·developers 항목만 다시 쓴다.
    sm_path = os.path.join(ROOT, "sitemap.xml")
    sm = _read(sm_path)
    sm_new = re.sub(r"  <url><loc>https://felpra\.ai/(?:guide|developers)/[^<]*</loc><lastmod>[^<]*</lastmod></url>\n", "", sm)
    lines = "".join(
        f"  <url><loc>{page_url(x.site, s)}</loc><lastmod>{(pages[s].get('verified') or {}).get('docs') or x.site['verified_on']}</lastmod></url>\n"
        for s in [n["slug"] for n in nav if n["slug"] in pages])
    lines += "".join(f"  <url><loc>{page_url(x.site, n['slug'])}</loc><lastmod>{dev['updated']}</lastmod></url>\n" for n in dev["nav"])
    sm_new = sm_new.replace("</urlset>", lines + "</urlset>")
    if sm_new != sm:
        changed.append("sitemap.xml")
        if not check:
            with open(sm_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(sm_new)

    for c in changed:
        print(("would change: " if check else "wrote: ") + c)
    if check and changed:
        print("pages are out of date — run: python _guide/build.py", file=sys.stderr)
        return 1
    if not changed:
        print("pages up to date")
    return 0


if __name__ == "__main__":
    sys.exit(build(check="--check" in sys.argv))
