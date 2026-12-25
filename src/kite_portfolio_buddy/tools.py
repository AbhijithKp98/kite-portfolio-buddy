"""
Custom tools for Kite Portfolio Buddy.
Three focused tools:
  1. get_holdings_and_stats - Live Kite holdings + deterministic P&L % and weight %
  2. get_stock_sentiment    - Recent news & sentiment for a stock
  3. render_verdict          - Structured HOLD / BUY MORE / SELL verdict by time horizon
"""

import json
import shutil
import subprocess

# Local sample news used by get_stock_sentiment (Kite CLI does not provide news).
# Replace or extend this with a live news/search API when ready.
STOCK_NEWS = {
    "RELIANCE": [
        {"date": "2026-12-24", "headline": "Reliance Jio expands 5G enterprise footprint across 120 cities", "sentiment": "positive"},
        {"date": "2026-12-20", "headline": "O2C margins expected to stabilize in Q3 on steady refining demand", "sentiment": "neutral"},
    ],
    "TCS": [
        {"date": "2026-12-23", "headline": "TCS wins $450M multi-year cloud transformation deal in Europe", "sentiment": "positive"},
        {"date": "2026-12-18", "headline": "IT sector faces cautious US discretionary tech spending", "sentiment": "negative"},
    ],
    "INFY": [
        {"date": "2026-12-22", "headline": "Infosys raises FY27 constant-currency revenue guidance", "sentiment": "positive"},
    ],
    "HDFCBANK": [
        {"date": "2026-12-24", "headline": "HDFC Bank deposit growth outpaces credit growth in Q3 update", "sentiment": "neutral"},
        {"date": "2026-12-19", "headline": "NIM pressure may persist for two more quarters, analysts say", "sentiment": "negative"},
    ],
    "TATAMOTORS": [
        {"date": "2026-12-25", "headline": "Tata Motors EV sales surge 34% YoY in December festive push", "sentiment": "positive"},
        {"date": "2026-12-21", "headline": "JLR reports strong wholesale volumes for Q3", "sentiment": "positive"},
    ],
    "ITC": [
        {"date": "2026-12-23", "headline": "ITC FMCG-Others segment posts steady 9% revenue growth", "sentiment": "positive"},
    ],
}

TOOL_DECLARATIONS = [
    {
        "name": "get_holdings_and_stats",
        "description": "Fetches the user's live Zerodha Kite holdings and deterministically calculates each stock's unrealized P&L % and portfolio allocation weight %.",
        "parameters": {
            "type": "OBJECT",
            "properties": {},
        },
    },
    {
        "name": "get_stock_sentiment",
        "description": "Fetches recent news headlines and market sentiment for a given NSE stock symbol.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "symbol": {
                    "type": "STRING",
                    "description": "NSE stock ticker symbol in uppercase, e.g. 'RELIANCE', 'TCS', 'TATAMOTORS'.",
                }
            },
            "required": ["symbol"],
        },
    },
    {
        "name": "render_verdict",
        "description": "Outputs a structured HOLD, BUY MORE, or SELL verdict for a stock based on the user's investment horizon, portfolio stats, and market sentiment.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "symbol": {"type": "STRING", "description": "NSE stock ticker symbol"},
                "horizon": {
                    "type": "STRING",
                    "enum": ["short_term", "medium_term", "long_term"],
                    "description": "User's intended holding period for this stock.",
                },
                "action": {
                    "type": "STRING",
                    "enum": ["HOLD", "BUY MORE", "SELL"],
                    "description": "Recommended action.",
                },
                "reason": {"type": "STRING", "description": "One-line summary of the verdict."},
                "details": {"type": "STRING", "description": "Detailed rationale combining P&L %, weight %, sentiment, and horizon."},
            },
            "required": ["symbol", "horizon", "action", "reason", "details"],
        },
    },
]


def run_kite_cli(args: list[str]) -> dict:
    """Run the `kite` CLI with `--json` and return the parsed JSON response."""
    kite_bin = shutil.which("kite") or "/Users/abhi/.local/bin/kite"
    try:
        proc = subprocess.run(
            [kite_bin, "--json", *args],
            capture_output=True,
            text=True,
            timeout=15,
        )
        output = (proc.stdout or proc.stderr or "").strip()
        if not output:
            return {"ok": False, "error": {"message": f"Empty response from kite {' '.join(args)}"}}
        parsed = json.loads(output)
        if isinstance(parsed, list):
            return {"ok": True, "data": parsed}
        return parsed
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": {"message": "Kite CLI command timed out."}}
    except Exception as e:
        return {"ok": False, "error": {"message": str(e)}}


def get_holdings_and_stats() -> dict:
    """Fetch live Kite holdings and compute P&L % and portfolio weight % for each stock."""
    res = run_kite_cli(["portfolio", "holdings"])
    if not res.get("ok"):
        err_msg = res.get("error", {}).get("message", "Failed to fetch holdings from Kite CLI.")
        return {"error": f"{err_msg} (Run `kite auth login` in your terminal.)"}

    raw_holdings = res.get("data") or []
    total_invested = 0.0
    total_current = 0.0
    rows = []

    for h in raw_holdings:
        qty = h.get("quantity", 0) + h.get("t1_quantity", 0)
        avg_price = h.get("average_price", 0.0)
        ltp = h.get("last_price", 0.0)
        if qty <= 0 or avg_price <= 0 or ltp <= 0:
            continue

        invested = qty * avg_price
        current = qty * ltp
        pnl_pct = round(((current - invested) / invested) * 100, 2)
        total_invested += invested
        total_current += current
        rows.append({
            "symbol": h.get("tradingsymbol", ""),
            "pnl_pct": pnl_pct,
            "_current": current,
        })

    if not rows:
        return {"holdings": [], "total_pnl_pct": 0.0, "note": "No active holdings found."}

    holdings = [
        {
            "symbol": r["symbol"],
            "pnl_pct": r["pnl_pct"],
            "weight_pct": round((r["_current"] / total_current) * 100, 2),
        }
        for r in rows
    ]
    total_pnl_pct = round(((total_current - total_invested) / total_invested) * 100, 2)
    return {"total_pnl_pct": total_pnl_pct, "holdings": holdings}


def get_stock_sentiment(symbol: str) -> dict:
    """Return recent news headlines and sentiment for an NSE stock symbol."""
    clean_symbol = symbol.strip().upper()
    if not clean_symbol:
        return {"error": "Missing required parameter 'symbol'."}
    news = STOCK_NEWS.get(clean_symbol)
    if not news:
        valid = ", ".join(STOCK_NEWS.keys())
        return {"error": f"No sentiment data for '{clean_symbol}'. Available sample symbols: {valid}."}
    return {"symbol": clean_symbol, "articles": news}


def execute_tool(name: str, args: dict = None) -> dict:
    """Dispatch a Gemini tool call to the corresponding Python function."""
    args = args or {}

    if name == "get_holdings_and_stats":
        return get_holdings_and_stats()

    if name == "get_stock_sentiment":
        return get_stock_sentiment(str(args.get("symbol") or ""))

    if name == "render_verdict":
        return {
            "status": "verdict_rendered",
            "symbol": str(args.get("symbol") or "").upper(),
            "horizon": args.get("horizon", "long_term"),
            "action": args.get("action", "HOLD"),
            "reason": args.get("reason", ""),
            "details": args.get("details", ""),
        }

    available = ", ".join(t["name"] for t in TOOL_DECLARATIONS)
    return {"error": f"Unknown tool '{name}'. Available tools: {available}."}
