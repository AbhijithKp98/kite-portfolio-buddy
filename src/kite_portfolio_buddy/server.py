"""HTTP server and Gemini agent loop for Kite Portfolio Buddy."""

import argparse
import json
import os
import pdb
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from kite_portfolio_buddy.tools import TOOL_DECLARATIONS, execute_tool, run_kite_cli

def _load_dotenv() -> None:
    """Load key=value pairs from `.env` into `os.environ` if not already set."""
    env_path = Path.cwd() / ".env"
    if not env_path.exists():
        env_path = Path(__file__).resolve().parent.parent.parent / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


_load_dotenv()

PORT = int(os.environ.get("PORT", 3000))
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
MAX_ITERATIONS = 8

SYSTEM_INSTRUCTION = """You are Kite Portfolio Buddy, an agentic Indian stock market & Zerodha Kite portfolio assistant.
You have 3 tools:
1. get_holdings_and_stats: fetches live Kite holdings with exact P&L % and allocation weight %.
2. get_stock_sentiment: fetches recent news & sentiment for a stock.
3. render_verdict: outputs a structured HOLD, BUY MORE, or SELL recommendation based on the user's time horizon (short_term, medium_term, long_term).
Always use get_holdings_and_stats for portfolio numbers rather than guessing.
IMPORTANT: Never mention actual rupee (₹) amounts, share quantities, or absolute portfolio values. Express all performance and allocations strictly in percentages (%)."""


def call_gemini(contents: list, api_key: str = "") -> dict:
    """Send conversation history and tool declarations to the Gemini API."""
    key = api_key or GEMINI_API_KEY
    if not key:
        raise ValueError("GEMINI_API_KEY is not set. Enter your API key in the UI or add it to .env.")

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={key}"
    payload = {
        "systemInstruction": {"parts": [{"text": SYSTEM_INSTRUCTION}]},
        "contents": contents,
        "tools": [{"functionDeclarations": TOOL_DECLARATIONS}],
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Gemini API error ({e.code}): {err_body}")


def run_agent_loop(user_query: str, api_key: str = "", debug_pdb: bool = False, verbose: bool = False) -> dict:
    """Run the multi-turn Gemini tool-calling loop and return the answer and trace."""
    contents = [{"role": "user", "parts": [{"text": user_query}]}]
    trace = []

    for iteration in range(1, MAX_ITERATIONS + 1):
        if verbose:
            print(f"\n--- Query {iteration} ---")
            if iteration == 1:
                print(f"User: {user_query}")
            else:
                print(f"Carrying {len(contents)} messages (including all past tool calls & results)")

        data = call_gemini(contents, api_key)
        candidate = (data.get("candidates") or [{}])[0]
        model_parts = candidate.get("content", {}).get("parts", [])

        # Append full model response to conversation history
        contents.append({"role": "model", "parts": model_parts})

        function_calls = [p for p in model_parts if "functionCall" in p]
        text_parts = "\n".join(p["text"] for p in model_parts if "text" in p)

        if verbose:
            print(f"--- LLM Response {iteration} ---")
            if text_parts:
                print(text_parts)
            if function_calls:
                names = ", ".join(p["functionCall"]["name"] for p in function_calls)
                print(f"Requested tool call(s): {names}")

        if not function_calls:
            trace.append({
                "iteration": iteration,
                "type": "final_answer",
                "text": text_parts or "No response generated.",
            })
            return {"finalAnswer": text_parts, "trace": trace}

        function_response_parts = []
        for part in function_calls:
            fc = part["functionCall"]
            name = fc["name"]
            args = fc.get("args", {})
            if verbose:
                print(f"\n[Tool Call] {name}({json.dumps(args)})")
            if debug_pdb:
                pdb.set_trace()
            result = execute_tool(name, args)
            if verbose:
                print(f"[Tool Result] {json.dumps(result, indent=2)}")

            trace.append({
                "iteration": iteration,
                "type": "tool_call",
                "thought": text_parts or None,
                "toolName": name,
                "args": args,
                "result": result,
            })

            function_response_parts.append({
                "functionResponse": {
                    "name": name,
                    "response": {"content": result},
                }
            })

        contents.append({"role": "user", "parts": function_response_parts})

    return {
        "finalAnswer": "Reached maximum reasoning iterations without a final answer.",
        "trace": trace,
    }


class RequestHandler(BaseHTTPRequestHandler):
    """HTTP request handler serving the UI, Kite status, and chat endpoints."""

    def _send_json(self, status: int, data: dict) -> None:
        """Write a JSON response with the given HTTP status code."""
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        """Handle GET requests for the web UI and Kite CLI connection status."""
        if self.path == "/":
            html_path = Path(__file__).parent / "public" / "index.html"
            if not html_path.exists():
                html_path = Path.cwd() / "public" / "index.html"
            content = html_path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
            return
        if self.path == "/api/kite/status":
            res = run_kite_cli(["user", "profile"])
            if res.get("ok") or ("error" not in res and res.get("user_id")):
                data = res.get("data") or res
                self._send_json(200, {
                    "loggedIn": True,
                    "userId": data.get("user_id", ""),
                    "userName": data.get("user_name", ""),
                    "email": data.get("email", ""),
                })
            else:
                self._send_json(200, {
                    "loggedIn": False,
                    "error": res.get("error", {}).get("message", "Not logged in"),
                })
            return
        self.send_error(404, "Not Found")

    def do_POST(self) -> None:
        """Handle POST requests for the `/api/chat` agent endpoint."""
        if self.path == "/api/chat":
            length = int(self.headers.get("Content-Length", 0))
            raw_body = self.rfile.read(length).decode("utf-8")
            try:
                body = json.loads(raw_body or "{}")
                query = (body.get("query") or "").strip()
                api_key = (body.get("apiKey") or "").strip()
                if not query:
                    self._send_json(400, {"error": "Please enter a question."})
                    return
                result = run_agent_loop(query, api_key)
                self._send_json(200, result)
            except Exception as e:
                self._send_json(500, {"error": str(e)})
            return
        self.send_error(404, "Not Found")


def main() -> None:
    """Start the Kite Portfolio Buddy HTTP server or run a single CLI query."""
    parser = argparse.ArgumentParser(description="Kite Portfolio Buddy")
    parser.add_argument("--cli", type=str, help="Run a single query in the terminal instead of starting the web server.")
    parser.add_argument("--pdb", action="store_true", help="Drop into pdb before each tool call.")
    args = parser.parse_args()

    if args.cli:
        output = run_agent_loop(args.cli, debug_pdb=args.pdb, verbose=True)
        print("\n=== Final Result ===")
        print(output.get("finalAnswer", ""))
        return

    server = HTTPServer(("localhost", PORT), RequestHandler)
    print(f"Kite Portfolio Buddy (Python) running at http://localhost:{PORT}")
    server.serve_forever()


if __name__ == "__main__":
    main()
