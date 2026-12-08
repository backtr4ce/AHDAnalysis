# A House Divided terminal

A read-only company terminal for the fictional game A House Divided. Requires
uv, Python 3.14, curl and a Unix system. Start with the ID from the company
page:

```sh
uv run python report.py shell --company 1690
```

Enter the value of the live game's `auth-token-ahd-production` session cookie
at the hidden prompt. The shell holds it in memory until you exit. The
terminal uses the game's signed-in web endpoints, with access determined by
the game. It does not read `.env`, use the public v1 API, or save cookies or
responses to disk. Use `--cookie-name` for a differently named session cookie.

## Shell commands

Enter these commands at the `ahd[1690]>` prompt.

| Command | Output |
| --- | --- |
| `bloomberg` | Overview, financials, sites and tax, market data, investments, shares, and history |
| `overview` | Quote, cap, public float, credit rating, operating strengths and largest shareholders |
| `financials` | Forecast per turn, country statements, balance sheet, and the CEO Maintenance line |
| `sectors` | Site revenue, profit, staffing, production targets and booked construction |
| `tax` | Recorded site assessments, national and regional charges, and post-tax result |
| `market` | Sector market share, rankings and commodity flows |
| `market 16afb2` | One site's earned-revenue market share, competitors and split exposure. Use the site ID from `sectors` |
| `portfolio` | Securities the company holds, including available gains and current fund marks |
| `shares` | Bid, ask, and eight recent trades and share issues |
| `bonds` | Issued bond face values, coupon rates, maturity turns, and status |
| `history` | Settled snapshots from the latest turn, one turn prior, and 12 turns earlier |
| `ads OK` | Fresh signed-in targeted-ad quotes for Oklahoma |
| `election ID` | Fresh votes, shares, projected seats, and the rule for U.S. House and Senate races |
| `personal` | Signed-in player's wallet, savings, campaign funds and personal investments |
| `raw overview` | Company response as JSON. Also supports `portfolio`, `market`, `history` and `shares` |
| `use 123` | Select another company |
| `refresh` | Clear the in-memory report cache before running another command |
| `exit` | Close the session |

The shell reuses company data for 15 minutes after each request. Ad quotes
are always fresh. The game runs market ticks every 15 minutes and elections
every 30 minutes. An hourly turn advances one in-game week, and the company's
reporting quarter is 12 turns. Forecasts are shown per turn. History is the
game's settled record. Company fund rows show units and current value. Use a
purchase receipt for fund cost basis. For demographic support, use the
game's **Actions → Demographic poll → Full poll** screen.

## Agent mode

Leave the signed-in shell open. In another terminal on the same computer and
under the same OS user, run:

```sh
uv run python report.py agent bloomberg
uv run python report.py agent financials
uv run python report.py agent --company 1690 market 16afb2
uv run python report.py agent refresh
```

Agent mode sends the read command over an owner-only local Unix socket.
It uses the open shell's session and company selection by default. The
`--company` override lasts for one command. Agent mode never receives the
cookie. Closing the shell stops agent access. Restart the shell after a
client update to load changed commands.
