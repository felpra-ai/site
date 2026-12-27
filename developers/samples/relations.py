"""종목 하나와 바깥 시장의 관계를 한 장의 HTML 로 만듭니다.
Draws one symbol and its links to other markets as a single HTML file.

  python relations.py                       # 삼성전자 → relations.html
  python relations.py NVDA us_stock en      # 다른 종목, 영어 화면 / another symbol, in English

felpra_client.py 를 같은 폴더에 두세요. / Keep felpra_client.py in the same folder.
"""
import html
import sys

from felpra_client import FelpraError, call, macro_view, safely, symbol_view

MACROS = {"bonds": ("채권·금리", "Bonds and yields"), "forex": ("외환·달러", "FX and dollar"), "vix": ("변동성", "Volatility")}
CSS = """:root{color-scheme:light dark;--bg:#fff;--card:#f3f7f7;--line:#d5dcde;--text:#14191b;--mute:#536065;--key:#17454f;--pos:#c8281e;--neg:#1f5fae}
@media(prefers-color-scheme:dark){:root{--bg:#101a1e;--card:#15222a;--line:#2d3b41;--text:#e9eeee;--mute:#a3b1b5;--key:#8fc6d1;--pos:#ff7b6e;--neg:#7fb2f5}}
*{box-sizing:border-box;margin:0}body{max-width:1120px;margin:auto;padding:28px 20px;background:var(--bg);color:var(--text);font:15px/1.6 system-ui,sans-serif;word-break:keep-all;overflow-wrap:anywhere}
h1{font-size:24px}h2{margin-bottom:10px;font-size:16px}.mute{color:var(--mute);font-size:13px}.map{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(0,1fr) minmax(0,1fr);gap:18px;align-items:start;margin:22px 0}
.link+h2{margin-top:20px}.link{margin-bottom:10px;padding:12px 14px;border-left:3px solid var(--key);background:var(--card)}.link.def{border-left-style:double;border-left-width:6px}
.bar{position:relative;height:8px;margin:8px 0 6px;background:linear-gradient(90deg,transparent calc(50% - 1px),var(--mute) 0 calc(50% + 1px),transparent 0),var(--line)}.bar i{position:absolute;top:0;bottom:0}
.me{padding:20px;border:2px solid var(--key);border-radius:6px}.me strong{font-size:21px}.me dl{display:grid;grid-template-columns:1fr auto;gap:4px 12px;margin:12px 0}.me dd{margin:0;font-weight:600}
.gap{margin-bottom:10px;padding:12px 14px;border:1px dashed var(--mute);font-size:14px}.macro{display:flex;flex-wrap:wrap;gap:6px 26px;padding:12px 0;border-block:1px solid var(--line)}
@media(max-width:820px){.map{grid-template-columns:minmax(0,1fr)}.me{order:-1}}"""


def render(view, group, macros, en=False):
    t, e = (lambda ko, eng: eng if en else ko), lambda s: html.escape(str("—" if s is None else s))

    def link(x):
        title = f'<b>{e(x["id"])}</b> {e(x["name"] or "")}'
        if x["kind"] != "statistical":  # 업종 소속 같은 정의 — 상관계수도 표본도 없다
            weight = f' · {t("거래량 비중", "volume weight")} {x["value"]:.1%}' if x["value"] is not None else ""
            return f'<div class="link def">{title}<div class="mute">{t("정의된 소속 (통계 아님)", "Membership by definition, not a statistic")}{weight}</div></div>'
        rho = x["value"]
        half = min(abs(rho), 1) * 50
        side = f"left:50%;width:{half:.1f}%;background:var(--pos)" if rho > 0 else f"right:50%;width:{half:.1f}%;background:var(--neg)"
        p = f' · p={x["p"]:.1e}' if x["p"] is not None else ""
        scope = t(" (시장 전체 링크 묶음의 검증이며 이 링크만의 결과가 아님)", " (tested for the market's links as a set, not this link alone)") if x["verdict_scope"] else ""
        return (f'<div class="link">{title}<div class="bar"><i style="{side}"></i></div><div>ρ={rho:+.3f} · {t("시차", "lag")} {e(x["lag"])} · n={e(x["n"])}{p}</div>'
                f'<div class="mute">{t("검증", "Forward test")}: {e(x["verdict"])}{scope}</div></div>')

    def column(name, items, total):
        out = "".join(link(x) for x in items)
        if total > len(items):
            out += f'<p class="mute">{t(f"전체 {total}개 중 {len(items)}개만 받았습니다(응답 크기 제한).", f"{len(items)} of {total} received (response size limit).")}</p>'
        for g in view["gaps"]:
            if g["section"] == name and g["reason"] != "not_applicable":
                out += f'<div class="gap"><b>{t("비어 있거나 빠진 까닭", "Why something is missing")}: {e(g["reason"])}</b><br>{e(g["detail"])}</div>'
        return out or f'<p class="mute">{t("받은 연결이 없습니다.", "No links received.")}</p>'

    parents = [x for x in view["upstream"] if x["kind"] != "statistical"]  # 소속과 통계 링크를 섞지 않는다
    moved = [x for x in view["upstream"] if x["kind"] == "statistical"]
    belongs = f'<h2>{t("속한 묶음", "Belongs to")}</h2>{"".join(link(x) for x in parents)}' if parents else ""
    roles = "".join(f'<dt>{e(r["role"])} {e(r["interval"])}</dt><dd>{e(r["direction"])}</dd>' for r in view["roles"])
    strip = "".join(f'<span><b>{MACROS[k][en]}</b> {e(m.get("indicator") or m.get("message"))}</span>' for k, m in macros.items())
    regime, notice = view["macro_regime"] or {}, view["notice"]
    note = view["session_note"] if en else view["session_note_ko"]
    return f"""<!doctype html><html lang="{'en' if en else 'ko'}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(view["name"])} · FELPRA</title><style>{CSS}</style>
<h1>{e(view["name"])} {t("바깥에서 먼저 움직인 것들", "and what moved before it")}</h1><p class="mute">{e(note)}</p>
<div class="map"><section>{belongs}<h2>{t("먼저 움직인 쪽", "Moved earlier")}</h2>{column("upstream", moved, view["upstream_total"] - len(parents))}</section>
<section class="me"><strong>{e(view["name"])}</strong> <span class="mute">{e(view["id"])}</span><dl>{roles}</dl><p class="mute">{t("기준", "As of")} {e(view["as_of"])}<br>{e(view["basis"])}</p>{f'<p class="mute">{e(group)}</p>' if group else ""}</section>
<section><h2>{t("뒤따라 움직인 종목", "Moved later")}</h2>{column("peers", view["peers"], view["peers_total"])}</section></div>
<div class="macro"><span><b>{t("글로벌 거시 국면", "Global macro regime")}</b> {e(regime.get("regime"))}</span>{strip}</div>
<p class="mute" style="margin-top:14px">{t("과거 수익률의 상관관계이며 원인이나 앞으로의 방향을 뜻하지 않습니다. 투자 자문이 아닙니다.", "Correlations of past returns. They do not show cause or future direction. Not investment advice.")}<br>{e(notice["disclaimer"])}<br>FELPRA · {e(notice["data_classification"])} · {e((notice["_source"] or {}).get("data_source"))} · request_id {e(view["request_id"])}</p></html>"""


def main(symbol="005930", market="kr_stock", lang="ko"):
    en = lang == "en"
    view = symbol_view(call("get_symbol_context", {"symbol": symbol, "market_id": market}))
    if view["status"] != "resolved":
        names = ", ".join(f'{c["name"]}({c["id"]})' for c in view["candidates"])
        raise SystemExit(f"{symbol}: {names or view['status']}")
    group = None
    parent = next((x["id"] for x in view["upstream"] if x["relation"] == "member_of"), None)
    if parent:
        try:
            own = call("get_group_context", {"group": parent, "market_id": market, "view": "compact"})["self"]
            group = f'{own.get("name_ko") if not en else parent}: {own["members"]}{" members" if en else "종목"} · 1d {own["per_interval"]["1d"]["direction"]}'
        except (FelpraError, KeyError):
            pass  # 업종 정보가 없어도 관계 화면은 그린다
    macros = {m: safely(macro_view, "get_macro_context", {"macro": m, "view": "compact"}) for m in MACROS}
    with open("relations.html", "w", encoding="utf-8") as f:
        f.write(render(view, group, macros, en))
    print("relations.html")


if __name__ == "__main__":
    try:
        main(*sys.argv[1:4])
    except FelpraError as e:
        raise SystemExit(f"FELPRA: {e}")
