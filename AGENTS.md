# A House Divided terminal

This repository analyzes fictional companies in A House Divided. Use the
signed-in terminal and its read-only agent commands. The game controls which
financials the player's account can view.

- Ask the player to open `uv run python report.py shell --company ID` locally
  if no shell is running. Use `uv run python report.py agent bloomberg` for
  a full company view, or `agent financials`, `agent tax`, `agent market`,
  `agent portfolio`, `agent shares`, `agent bonds`, `agent history`, `agent ads OK`, or
  `agent election ID` as needed. Use `agent personal` for the player's own
  wallet, campaign funds, savings and investments. Keep these separate from
  corporate finances.
- Use normal cached reads. Run `agent refresh` before a report when a fresh
  observation matters. The game updates markets every 15 minutes, elections
  every 30 minutes and the hourly turn advances one in-game week.
- Keep session cookies out of agent input, tool output, caches and patches.
  Read only the company data the game provides to the signed-in viewer.
- Keep settled history, per-turn forecasts, sector assessments, valuation,
  and portfolio marks on their own reporting bases. Check turn and coverage.
  Treat ad size × lift as a quote comparison score. Use a trade receipt for
  fund cost basis, and in-game previews for current fees and eligibility.
- A game source checkout is optional. The terminal uses game web endpoints
  and works without a source checkout.
