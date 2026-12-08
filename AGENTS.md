# A House Divided analysis CLI

This repository analyzes fictional companies in A House Divided. Use Python
through uv and the read-only public game API. Company IDs are public. Keep
API keys in the local ignored .env or environment and out of output and patches.

- Run `uv run python report.py summary` to confirm the selected company and turn.
- Run `tax` for assessed national and regional taxes and a fixed-profit rate
  scenario, `upkeep` for production bills and build exposure, and `peers` for
  settlement margins. Substitute the command for `summary` in the example.
- Run `history` for local comparisons one and 13 turns ago, or specify
  `--since-turns`. Report missing baseline turns explicitly.
- Run `assets` for operating assets and issued debt. Use `api` to discover
  other public GET routes, then `api ROUTE --param NAME=VALUE` for raw JSON.
  Company-held securities require the company's in-game portfolio view.
- Run `budget COUNTRY` for national rates and the fiscal balance. Use the
  player's tax statement to verify their effective withholding. Run
  `fund TICKER` for the public NAV. Use receipt units and total cost for P&L.
- Run `elections COUNTRY --region REGION` for live standings and seat estimates.
  Use the player's in-game full demographic poll for support by voter group.
- Use normal cached runs by default. Use `--refresh` when asked or when a fresh
  observation is necessary. Market updates every 15 minutes, elections every
  30 minutes and the hourly turn advances the game by one in-game week.
- Check the matched site count, observed turn and page coverage. Use a bounded
  `--max-pages` or targeted `--market COUNTRY:type:page[,page]` to fill gaps.
  Market pagination is shared across companies and has a request quota.
- Keep corporate headline figures, per-turn production settlement, tax
  assessment and valuation profit on their own reporting bases. Allocated
  corporate tax costs and idle site costs are different from the Maintenance
  figure displayed in game. Assess proposed changes on incremental after-tax
  profit and cash requirements, with assumptions and missing data spelled out.
- Use the CLI and public API as the default evidence. A game source checkout
  is optional. Consult it only when the player supplies one. When a mechanic
  or setting is absent from the API, use an in-game tooltip or action preview
  if available, and label any remaining assumption. Treat tax scenarios as
  sensitivities and leave game actions to the player.
