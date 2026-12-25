# Kite Portfolio Buddy

A simple Agentic AI web app built for Zerodha Kite portfolio analysis:
- **Multi-turn LLM loop**: Calls Gemini in a loop, carrying full conversation history (`user` -> `model` `functionCall` -> `functionResponse` -> ... -> final answer).
- **Visible reasoning chain**: Displays every iteration, tool call, arguments, and tool result in the UI.
- **3 Custom Tools**:
  1. `get_holdings_and_stats` — Fetches live Zerodha Kite holdings via `kite` CLI and deterministically computes P&L % and allocation weight %.
  2. `get_stock_sentiment` — Fetches recent news headlines and market sentiment for a stock.
  3. `render_verdict` — Outputs a structured `HOLD`, `BUY MORE`, or `SELL` verdict based on your time horizon (`short_term`, `medium_term`, `long_term`).

## Setup & Run (Python 3.9+, Zero Third-Party Dependencies)

1. Log in to Zerodha Kite via the CLI:
   ```bash
   kite auth login
   ```
2. Install into a local virtual environment:
   ```bash
   ./install.sh
   ```
3. Start the server:
   ```bash
   .venv/bin/kite-portfolio-buddy
   ```
   *(Optional: `export GEMINI_API_KEY=your_key` or enter it directly in the UI.)*
4. Open `http://localhost:3000` in your browser.

## Sample Output

See [docs/SAMPLE_RESULTS.md](./docs/SAMPLE_RESULTS.md) for a full 3-step tool-calling trace and verdict example.

### Screenshots
![Screenshot 1](./docs/images/screenshot-1.png)
![Screenshot 2](./docs/images/screenshot-2.png)
