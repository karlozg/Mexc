"""MEXC X2 experimental paper trading. Never submits real orders."""
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from html import escape
import requests

ROOT = Path(__file__).parent
DATA = ROOT / "data"
DASH = ROOT / "dashboard"
DATA.mkdir(exist_ok=True)
DASH.mkdir(exist_ok=True)
STATE = DATA / "state.json"
HISTORY = DATA / "history.json"
CANDIDATES = ("BTC", "ETH", "SOL", "XRP", "DOGE", "BNB", "ADA", "LINK", "AVAX", "LTC")
COST_PER_SIDE = 0.002  # 0.1% fee plus 0.1% assumed slippage

def read(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default

def snapshot():
    response = requests.get("https://api.mexc.com/api/v3/ticker/24hr", timeout=20)
    response.raise_for_status()
    all_rows = {r.get("symbol"): r for r in response.json() if isinstance(r, dict)}
    rows = []
    for coin in CANDIDATES:
        row = all_rows.get(coin + "USDT")
        if not row:
            continue
        try:
            price = float(row["lastPrice"])
            volume = float(row["quoteVolume"])
            change = float(row["priceChangePercent"])
            if price > 0 and volume > 0:
                rows.append(dict(coin=coin, price=price, volume=volume, change=change))
        except (ValueError, KeyError, TypeError):
            continue
    return sorted(rows, key=lambda x: x["volume"], reverse=True)[:10]

def analyze(rows):
    key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not key:
        return None, "DeepSeek secret not configured"
    try:
        response = requests.post(
            "https://api.deepseek.com/chat/completions",
            headers={"Authorization": "Bearer " + key},
            json={
                "model": "deepseek-chat",
                "temperature": 0.1,
                "max_tokens": 220,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": 'Analyze ONLY the supplied market snapshot. No fabricated news. Reply with JSON: {"coin":"BTC","confidence":0.5,"reason":"brief","risk":"brief"}. coin must be one supplied coin or CASH. confidence 0..1.'},
                    {"role": "user", "content": json.dumps(rows, separators=(",", ":"))}
                ]
            },
            timeout=40
        )
        response.raise_for_status()
        result = json.loads(response.json()["choices"][0]["message"]["content"])
        if result.get("coin") not in [r["coin"] for r in rows] + ["CASH"]:
            return None, "Invalid AI coin selection"
        result["confidence"] = max(0, min(1, float(result.get("confidence", 0))))
        return result, "DeepSeek market snapshot analysis"
    except (requests.RequestException, KeyError, TypeError, ValueError) as error:
        return None, "DeepSeek error: " + type(error).__name__

def simulate(state, rows, ai):
    prices = {r["coin"]: r["price"] for r in rows}
    current = state["coin"]
    top = max(rows, key=lambda r: r["change"])
    target = top["coin"] if top["change"] > 1 else None
    if ai and ai["confidence"] >= 0.7:
        target = None if ai["coin"] == "CASH" else ai["coin"]
    if current and current not in prices:
        return "HOLD (missing price)"
    # Avoid churn on weak 24-hour price signals. This is a heuristic, not expected edge.
    if target and next(r for r in rows if r["coin"] == target)["change"] < 0.6:
        target = current
    if target == current:
        return "HOLD"
    actions = []
    if current:
        state["cash"] += state["quantity"] * prices[current] * (1 - COST_PER_SIDE)
        state["quantity"] = 0
        state["coin"] = None
        state["trades"] += 1
        actions.append("SELL " + current)
    if target and state["cash"] > 0:
        state["quantity"] = state["cash"] * (1 - COST_PER_SIDE) / prices[target]
        state["cash"] = 0
        state["coin"] = target
        state["trades"] += 1
        actions.append("BUY " + target)
    return " / ".join(actions) or "HOLD"

def render(state, history, rows):
    value = state.get("equity", 1000)
    recent = "".join("<tr><td>" + escape(str(h.get("time", ""))[:19]) +
                     "</td><td>" + escape(str(h.get("action", ""))) +
                     "</td><td>" + escape(str(h.get("equity", ""))) + "</td></tr>"
                     for h in reversed(history[-30:]))
    markets = "".join("<tr><td>" + escape(r["coin"]) + "/USDT</td><td>" +
                      escape(str(r["price"])) + "</td><td>" +
                      escape(str(round(r["change"], 2))) + "%</td></tr>" for r in rows)
    page = """<!doctype html><html lang="hr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>MEXC X2</title><style>body{font:16px system-ui;background:#111827;color:#eee;max-width:950px;margin:auto;padding:20px}
section{background:#1f2937;padding:18px;border-radius:12px;margin:12px 0}table{width:100%;border-collapse:collapse}
td,th{padding:8px;text-align:left;border-bottom:1px solid #475569}h1{color:#7ee7c1}</style>
<h1>MEXC X2 — Virtual portfolio</h1><p>SIMULATION ONLY. Not real trades. Scheduled updates may be delayed.</p>"""
    page += "<section><h2>" + escape(str(round(value, 3))) + " USDT</h2><p>Position: " + escape(str(state.get("coin") or "CASH"))
    page += " | Return: " + escape(str(round((value / 1000 - 1) * 100, 2))) + "% | Trades: " + escape(str(state.get("trades", 0))) + "</p>"
    page += "<p>Updated UTC: " + escape(str(state.get("updated", "never"))) + "</p></section>"
    page += "<section><h3>AI analysis</h3><p>" + escape(str(state.get("ai_status", "not run"))) + "</p><p>" + escape(str((state.get("ai") or {}).get("reason", ""))) + "</p></section>"
    page += "<section><h3>Markets</h3><table><tr><th>Pair</th><th>Price</th><th>24h change</th></tr>" + markets + "</table></section>"
    page += "<section><h3>Decision history</h3><table><tr><th>UTC</th><th>Action</th><th>Equity</th></tr>" + recent + "</table></section>"
    page += "<p>Costs: 0.1% assumed fee and 0.1% assumed slippage per side. Experimental strategy; no guaranteed returns.</p></html>"
    (DASH / "index.html").write_text(page, encoding="utf-8")

def main():
    now = datetime.now(timezone.utc).isoformat()
    state = read(STATE, {"cash": 1000.0, "coin": None, "quantity": 0.0, "trades": 0})
    history = read(HISTORY, [])
    rows = []
    try:
        rows = snapshot()
        if not rows:
            raise RuntimeError("No valid MEXC ticker rows")
        ai, status = analyze(rows)
        action = simulate(state, rows, ai)
        prices = {r["coin"]: r["price"] for r in rows}
        state["equity"] = round(state["cash"] + state["quantity"] * prices.get(state["coin"], 0), 6)
        state.update(updated=now, ai=ai, ai_status=status, last_action=action)
        history.append(dict(time=now, action=action, equity=state["equity"], coin=state["coin"]))
    except (requests.RequestException, RuntimeError, ValueError, KeyError) as error:
        history.append(dict(time=now, action="NO TRADE: " + str(error)[:120], equity=state.get("equity", 1000)))
    STATE.write_text(json.dumps(state, indent=2), encoding="utf-8")
    HISTORY.write_text(json.dumps(history[-1000:], indent=2), encoding="utf-8")
    render(state, history, rows)
    print(json.dumps({"equity": state.get("equity", 1000), "status": state.get("ai_status", "market unavailable")}))

if __name__ == "__main__":
    main()
