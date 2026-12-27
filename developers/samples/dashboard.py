"""나만의 FELPRA 대시보드 — python dashboard.py 를 실행하고 http://localhost:8787 을 여세요.
Your own FELPRA dashboard — run python dashboard.py, then open http://localhost:8787 (add ?lang=en for English).

felpra_client.py 를 같은 폴더에 두세요. 브라우저가 아니라 이 서버가 FELPRA 를 부릅니다(/mcp 는 브라우저 직접 호출용이 아닙니다).
Keep felpra_client.py in the same folder. This server calls FELPRA, not the browser (/mcp is not set up for direct browser calls).
"""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from felpra_client import limits, macro_view, safely, symbol_view

WATCHLIST = [("005930", "kr_stock"), ("NVDA", "us_stock"), ("BTC", "crypto")]
MACROS = ["vix", "bonds", "forex"]
PORT = 8787


def changes_view(d):
    full = d["full_data"]
    return {"total": full["total"], "checked_through": full.get("checked_through"), "stale": d.get("_stale"),
            "events": [{"name": e["entity"].get("name") or e["entity"]["id"], "market": e["entity"].get("market"),
                        "interval": e.get("interval"), "from": e["from"], "to": e["to"], "confirmed_at": e["confirmed_at"],
                        "held": e["base_rate"]["value"], "held_n": e["base_rate"]["n"]} for e in full["events"]]}


def board():
    # 새로 받을 때 7번 호출 × 15분 캐시 = 하루 최대 672회 / 7 calls per refresh, cached 15 min = at most 672 a day
    return {
        "macros": [dict(safely(macro_view, "get_macro_context", {"macro": m, "view": "compact"}), id=m) for m in MACROS],
        "changes": safely(changes_view, "get_regime_changes", {"hours_back": 72, "market": "all"}),
        "symbols": [dict(safely(symbol_view, "get_symbol_context", {"symbol": s, "market_id": m, "view": "compact"}), id=s)
                    for s, m in WATCHLIST],
        "remaining_today": limits.get("x-ratelimit-daily-remaining"),
    }


PAGE = r"""<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FELPRA dashboard</title><style>
:root{color-scheme:light dark;--bg:#fff;--card:#f3f7f7;--line:#d5dcde;--text:#14191b;--mute:#536065;--key:#17454f;--up:#c8281e;--down:#1f5fae}
@media(prefers-color-scheme:dark){:root{--bg:#101a1e;--card:#15222a;--line:#2d3b41;--text:#e9eeee;--mute:#a3b1b5;--key:#8fc6d1;--up:#ff7b6e;--down:#7fb2f5}}
*{box-sizing:border-box;margin:0}body{max-width:1080px;margin:auto;padding:28px 20px;background:var(--bg);color:var(--text);font:15px/1.6 system-ui,sans-serif;word-break:keep-all;overflow-wrap:anywhere}
h1{font-size:24px}h2{margin:28px 0 10px;font-size:17px}.mute,small{color:var(--mute);font-size:13px}
.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px}.card{padding:16px 18px;border-radius:6px;background:var(--card)}
.card b{font-size:17px}.big{font-size:20px;font-weight:600}table{width:100%;border-collapse:collapse}td,th{padding:8px 10px 8px 0;border-bottom:1px solid var(--line);text-align:left;font-variant-numeric:tabular-nums}
th{color:var(--mute);font-size:13px;font-weight:400}.UP{color:var(--up)}.DOWN{color:var(--down)}.scroll{overflow-x:auto}.scroll table{min-width:620px}
.gap{display:inline-block;margin:6px 6px 0 0;padding:1px 8px;border:1px dashed var(--mute);border-radius:3px;font-size:12px}footer{margin-top:28px;padding-top:14px;border-top:1px solid var(--line)}
@media(max-width:760px){.grid{grid-template-columns:minmax(0,1fr)}}</style>
<h1 id="title"></h1><p class="mute" id="sub"></p><h2 id="h1"></h2><div class="grid" id="macros"></div>
<h2 id="h2"></h2><div id="changes"></div><h2 id="h3"></h2><div class="grid" id="symbols"></div><footer class="mute" id="foot"></footer>
<script>
const en=/lang=en/.test(location.search),t=(k,e)=>en?e:k,$=i=>document.getElementById(i);document.documentElement.lang=en?'en':'ko';
const esc=s=>String(s??'—').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const when=s=>s?new Intl.DateTimeFormat(en?'en-US':'ko-KR',{timeZone:'Asia/Seoul',month:'short',day:'numeric',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(new Date(s))+' KST':'—';
const dir={UP:t('상승','Up'),DOWN:t('하락','Down'),NEUTRAL:t('중립','Neutral'),INSUFFICIENT:t('근거 부족','Insufficient')};
const role={timing:t('타이밍','Timing'),trend:t('추세','Trend'),swing:t('스윙','Swing'),regime:t('레짐','Regime')};
const ind={up:t('지표 상승','Indicator up'),down:t('지표 하락','Indicator down'),flat:t('지표 보합','Indicator flat')};
const macro={vix:t('변동성','Volatility'),bonds:t('채권·금리','Bonds and yields'),forex:t('외환·달러','FX and dollar')};
const basis={last_session:t('직전 거래일 기준','last session'),intraday:t('장중','intraday'),delayed:t('지연','delayed')};
const bad=x=>`<p>${t('불러오지 못했습니다','Could not load')}: ${esc(x.message)}</p>`,old=x=>x.stale?`<small>${t('갱신 실패 · 전에 받은 값','Refresh failed, showing the previous value')}</small>`:'';
$('title').textContent=t('내 관심 종목과 바깥 시장','My watchlist and the markets around it');$('h1').textContent=t('거시 지표','Macro indicators');
$('h2').textContent=t('최근 72시간에 확정된 레짐 변화','Regime changes confirmed in the last 72 hours');$('h3').textContent=t('관심 종목 · 위치지도','Watchlist · position map');
$('foot').textContent=t('관찰값이며 예측이나 투자 자문이 아닙니다. 상관관계는 인과관계가 아닙니다.','Observations, not forecasts or investment advice. Correlation is not causation.');
fetch('api/board').then(r=>r.json()).then(d=>{
 const first=d.symbols.find(s=>s.macro_regime),n=(d.symbols.find(s=>s.notice)||{}).notice;
 if(n)$('foot').innerHTML+=`<br>${esc(n.disclaimer)}<br>FELPRA · ${esc(n.data_classification)} · ${esc((n._source||{}).data_source)}`;
 $('sub').textContent=(first?`${t('글로벌 거시 국면','Global macro regime')} ${first.macro_regime.regime} · ${when(first.macro_regime.as_of)}`:'')+(d.remaining_today?` · ${t('오늘 남은 호출','calls left today')} ${d.remaining_today}`:'');
 $('macros').innerHTML=d.macros.map(m=>`<div class="card"><b>${macro[m.id]||esc(m.id)}</b>${m.error?bad(m):`<div class="big">${ind[m.indicator]||'—'}</div><small>${m.risk?'risk: '+esc(m.risk):t('위험자산 해석은 하나로 정해지지 않음','No single reading for risk assets')}<br>${when(m.as_of)}</small>${old(m)}`}</div>`).join('');
 const c=d.changes;$('changes').innerHTML=c.error?bad(c):!c.events.length?`<p>${t('확정된 변화가 없습니다. 정상 응답입니다.','No confirmed changes. This is a normal result.')}</p>`:
  `<div class="scroll"><table><tr><th>${t('대상','Entity')}<th>${t('변화','Change')}<th>${t('확정','Confirmed')}<th>${t('과거 같은 변화가 3일 이상 이어진 비율','Share of past same changes that held 3+ days')}</tr>${c.events.slice(0,8).map(e=>`<tr><td>${esc(e.name)} <small>${esc(e.market||'macro')}</small><td>${esc(e.from)} → ${esc(e.to)}<td>${when(e.confirmed_at)}<td>${typeof e.held==='number'?Math.round(e.held*100)+'%':t('표본 부족','Too few cases')} <small>n=${esc(e.held_n)}</small></tr>`).join('')}</table></div><p class="mute">${t('전체','Total')} ${esc(c.total)} · ${t('확인한 날짜','checked through')} ${esc(c.checked_through)}</p>${old(c)}`;
 $('symbols').innerHTML=d.symbols.map(s=>`<div class="card"><b>${esc(s.name||s.id)}</b> <small>${esc(s.id)}</small>${s.error?bad(s):s.status!=='resolved'?`<p>${t('종목을 특정하지 못했습니다','Symbol not resolved')}</p>`:`<table>${s.roles.map(r=>`<tr><td>${role[r.role]||esc(r.role)} <small>${esc(r.interval)}</small><td class="${esc(r.direction)}">${dir[r.direction]||esc(r.direction)}</tr>`).join('')}</table><small>${when(s.as_of)} · ${basis[s.basis]||esc(s.basis)}</small><br>${s.gaps.filter(g=>g.reason!=='not_applicable').map(g=>`<span class="gap" title="${esc(g.detail)}">${esc(g.section)}: ${esc(g.reason)}</span>`).join('')}${old(s)}`}</div>`).join('');
}).catch(e=>{$('sub').textContent=t('서버 응답을 읽지 못했습니다: ','Could not read the server response: ')+e.message});
</script></html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            self.reply(200, "text/html; charset=utf-8", PAGE)
        elif path == "/api/board":
            self.reply(200, "application/json; charset=utf-8", json.dumps(board(), ensure_ascii=False))
        else:
            self.reply(404, "text/plain; charset=utf-8", "not found")

    def reply(self, status, kind, text):
        body = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    print(f"http://localhost:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
