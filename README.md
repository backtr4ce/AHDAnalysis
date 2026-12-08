# A House Divided company analysis

A read-only CLI for the fictional economy in A House Divided. Each player uses
their own public API key and company ID. The CLI needs uv, curl and Python 3.14
(which uv can install). The public API supplies the data for every subcommand.
A checkout of the game's source code is optional.

Copy `.env.example` to `.env` and set `AHD_API_KEY` and `AHD_COMPANY`.
Use the number at the end of the company page URL, or its exact name.
`AHD_CHARACTER` is optional. Override the company with `--company`.

| Command after `uv run python report.py` | What it shows |
| --- | --- |
| `summary` | Company financials and sites, with no market lookup |
| `report` | Company, site assessments, valuation history and market peers |
| `tax --target-tax 25` | Current assessments and a hypothetical 25% combined tax rate on the same profit |
| `upkeep` | Input, payroll and site bills, utilization, binding inputs and construction in progress |
| `peers` | Same-turn settlement margin comparisons with market page coverage |
| `history` | Local revenue, operating costs and logged Maintenance versus 1 and 13 turns ago |
| `assets` | Corporate cash, issued debt, plant counts, capacity book and booked construction |
| `budget US` | National revenue, spending, surplus, treasury balance and tax rates |
| `fund GLBHLT` | Latest public fund NAV and optional position estimate |
| `elections US --region OK` | Active races, candidate votes, vote shares and projected seats when available |
| `api [endpoint]` | List documented public GET routes, or retrieve one route as JSON |

```sh
uv run python report.py summary --company 123
uv run python report.py tax --target-tax 25
uv run python report.py upkeep --refresh
uv run python report.py peers --market CA:technology:1,2,3
uv run python report.py history --since-turns 4 --since-turns 13
uv run python report.py assets
uv run python report.py budget US
uv run python report.py fund GLBHLT --units 100 --cost-basis 255000
uv run python report.py elections US --region OK
uv run python report.py api
uv run python report.py api corporation/shares/history --param id=123
uv run python report.py api country/US/budget
```

Market discovery starts with the company's operating regions and industries.
It stops at the page cap (12 by default), when all owned sites are found, or
when the API quota reserve is reached. Use `--max-pages` to scan farther or
repeat `--market` to target known pages. A partial scan is a sample of peers.
An optional ignored `data/markets.json` file maps company IDs to preferred
starting pages, for example `{"123": ["CA:technology:1,3"]}`.

The generic API command reads the live public OpenAPI catalog using the same
cache and rate limit handling as the reports. It only needs `AHD_API_KEY`.
Replace path placeholders with actual values and use one `--param NAME=VALUE`
per query option. Company-held securities are visible in the game's CEO
Office under **Open portfolio**. The public corporation response exposes
issued bonds and ownership of its own shares.

The fund estimate uses the public NAV and the units and total cost you enter.
Use a cost basis in the NAV currency. It measures unrealized gains before any
redemption charges or tax. The national budget does not include your personal
tax receipts. Use the game's personal tax statement for actual withholding.

To see support by voter group, select the state in **Actions → Demographic
poll → Full poll**. The public election API provides the race tally and seat
projection. The current game screen shows the per-group breakdown only in
the full poll.

## Cache and timing

The game updates its market every 15 minutes, updates elections every 30
minutes, and advances one in-game week every real-world hour. Dynamic responses
are reused for 15 minutes after fetch. Election endpoints are cached for 30
minutes, the corporation directory for a day, and geographic directories and
API metadata for seven days. `--refresh` bypasses freshness checks and still
respects API limits. `--offline` reads saved responses with zero API calls.
Credentials, cached responses and local observations are ignored by Git.

Use `summary --maintenance AMOUNT` to record the Financials tab's Maintenance
field. Compare observations from the same UI line and reporting period. The
upkeep model shows production receipt costs and build exposure. It does not
reconstruct the game's Maintenance line. Tax scenarios hold the assessed
profit base fixed and exclude effects such as changes in sales, operating costs
and transfer fees.

History starts when you run the CLI. One turn is one game week, so the default
13-turn comparison spans roughly one quarter. Exact baseline turns are required
for a comparison. The public API also supplies recent sector valuation-profit
history in `report`, separately from the local company observations.

For decisions such as canceling a build or changing corporate structure, use
the in-game preview for the current fees, refund, and eligibility. Public
reports show observed figures and can help you decide which previews to check.

For AI-assisted analysis, share this repo's [AGENTS.md](AGENTS.md) with your
assistant. A starting prompt is “Analyze my configured company's upkeep and
taxes. Report the turn, data coverage, and the changes most likely to improve
after-tax profit.”
