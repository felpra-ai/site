"""FELPRA 보조 분석 — 피클 미니앱 백엔드. FELPRA 호출은 모두 여기서 하고 15분 동안 다시 쓴다.
FELPRA companion view — backend of a Pickle mini app. Every FELPRA call happens here and is cached for 15 minutes.
"""
import os

from flask import Flask, jsonify, request, send_from_directory

from felpra_client import macro_view, safely, symbol_view

HERE = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, static_folder=None, root_path=HERE)


def brief_view(d):
    regime = d["full_data"]["macro_regime"]
    return {"regime": regime["regime"], "as_of": regime["as_of"], "stale": bool(regime.get("stale") or d.get("_stale"))}


@app.get("/")
def page():
    return send_from_directory(HERE, "index.html")


@app.get("/api/today")
def today():
    return jsonify(brief=safely(brief_view, "get_daily_brief", {"view": "compact"}),
                   macros=[dict(safely(macro_view, "get_macro_context", {"macro": m, "view": "compact"}), id=m)
                           for m in ("bonds", "forex", "vix")])


@app.get("/api/symbol")
def symbol():
    query = (request.args.get("q") or "").strip()[:40]
    if not query:
        return jsonify(error="empty", message="q is required"), 400
    arguments = {"symbol": query}
    if request.args.get("market") in ("kr_stock", "us_stock", "crypto"):
        arguments["market_id"] = request.args["market"]
    return jsonify(safely(symbol_view, "get_symbol_context", arguments))


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "8788")))
