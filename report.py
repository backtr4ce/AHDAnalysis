"""Company financials, sector tax assessments and market comparisons."""

import argparse
from collections import Counter, defaultdict
from datetime import UTC, datetime
import math
from pathlib import Path
import json
import re
from statistics import median
import sys

from ahd_api import APIError, CACHE, Client, settings, write_json


def show_api(client, endpoint, arguments):
    prefix = "/api/public/v1/"
    paths = client.get("openapi.json")["paths"]
    routes = {path.removeprefix(prefix): methods["get"] for path, methods in paths.items()
              if path.startswith(prefix) and "get" in methods}
    if endpoint is None:
        if arguments:
            raise APIError("--param requires an API endpoint.")
        for route, operation in sorted(routes.items()):
            print(f"{route:<32} {operation.get('summary', '')}")
        return
    if any(not re.fullmatch(r"[a-zA-Z0-9_-]+(?:\.[a-zA-Z0-9_-]+)*", part)
           for part in endpoint.split("/")):
        raise APIError("Use an endpoint path such as market or character/237.")
    parts = endpoint.split("/")
    matches = [route for route in routes if len(route.split("/")) == len(parts)
               and all(template.startswith("{") or template == part
                       for template, part in zip(route.split("/"), parts))]
    if not matches:
        raise APIError(f"Unknown public endpoint: {endpoint}. Run the api command to list routes.")
    route = endpoint if endpoint in routes else matches[0]
    query = {p["name"]: p for p in routes[route].get("parameters", []) if p["in"] == "query"}
    params = {}
    for arg in arguments:
        name, equal, value = arg.partition("=")
        if not equal or name not in query or name in params:
            raise APIError(f"Invalid query option for {route}: {name}. Expected unique NAME=VALUE options.")
        params[name] = value
    missing = [name for name, p in query.items() if p.get("required") and name not in params]
    if missing:
        raise APIError("Missing required query options: " + ", ".join(missing))
    print(json.dumps(client.get(endpoint, **params), ensure_ascii=False, indent=2))


def show_budget(client, country):
    if not re.fullmatch(r"[A-Za-z]{2,3}", country):
        raise APIError("Use a country code such as US.")
    budget = client.get(f"country/{country.upper()}/budget")
    revenue = budget["revenue"]["total"]
    print(f"{budget['countryName']} · fiscal {budget['fiscalYear']} · {budget['currencyCode']}")
    table(("Measure", "Amount"), [
        (label, number(value)) for label, value in (
            ("Revenue", revenue), ("Spending", budget["spending"]["total"]),
            ("Surplus / deficit", budget["balance"]), ("Treasury balance", budget.get("treasuryBalance")),
        )
    ])
    if budget.get("balancePctGdp") is not None:
        print(f"Balance / GDP: {budget['balancePctGdp']:.2f}%")
    sources = budget["revenue"].get("bySource") or {}
    income = sources.get("incomeTax")
    if income is not None:
        print(f"Income tax revenue: {number(income)}"
              + (f" ({percent(income / revenue)} of revenue)" if revenue else ""))
    rates = budget.get("taxRates") or {}
    print("National tax rates")
    table(("Tax", "Rate"), [(label, percent(value / 100)) for key, label in (
        ("incomeTaxLow", "Income · low"), ("incomeTaxMiddle", "Income · middle"),
        ("incomeTaxHigh", "Income · high"), ("domesticCorporateTax", "Corporate · domestic"),
        ("foreignCorporateTax", "Corporate · foreign"),
    ) if (value := rates.get(key)) is not None])


def show_fund(client, identifier, units, cost_basis):
    catalog = client.get("funds").get("funds", [])
    if identifier is None:
        table(("Ticker", "Fund", "Slug"), [
            (f.get("tickerSymbol") or "—", f["name"], f["slug"]) for f in catalog
        ])
        return
    needle = identifier.casefold()
    fund = next((f for f in catalog if needle in (
        f["slug"].casefold(), (f.get("tickerSymbol") or "").casefold(), f["name"].casefold()
    )), None)
    if fund is None:
        raise APIError("Unknown fund. Run fund without an identifier to list available funds.")
    nav = fund.get("quotedNav")
    print(f"{fund['name']} ({fund.get('tickerSymbol') or fund['slug']}) · {fund['status']}")
    print(f"Quoted NAV: {fund.get('anchorCurrencyCode') or 'anchor units'} "
          + ("—" if nav is None else f"{nav:,.2f}"))
    if fund.get("updatedAt"):
        print(f"Updated: {fund['updatedAt']}")
    if units is not None and nav is not None:
        value = units * nav
        print(f"Estimated value of {units:g} units: {value:,.2f}")
        if cost_basis is not None:
            pnl = value - cost_basis
            print(f"Estimated unrealized P&L: {pnl:+,.2f} ({pnl / cost_basis:+.2%})")
        print("Position inputs are supplied by you. Use the NAV currency for cost basis.")


def show_elections(client, country, region):
    if not re.fullmatch(r"[A-Za-z]{2,3}", country):
        raise APIError("Use a country code such as US.")
    params = {"country": country.upper(), "results": "true"}
    if region:
        params["state"] = region.upper()
    races = client.get("elections", **params).get("elections", [])
    active = [race for race in races if race.get("status") == "active"]
    if not active:
        print("No active elections in this filter.")
    for race in sorted(active, key=lambda row: row.get("phaseEndTime") or ""):
        state = race.get("stateName") or race.get("state") or params["country"]
        print(f"\n{state} · {race['electionType']} · {race['phase']}")
        if race.get("phaseEndTime"):
            print(f"Phase ends: {race['phaseEndTime']}")
        results = race.get("results") or {}
        if not results.get("candidates"):
            print("No public vote tally for this phase.")
            continue
        seats = results.get("seatsEstimate") or {}
        rows = []
        for candidate in sorted(results["candidates"], key=lambda row: row.get("votes", 0), reverse=True):
            share = candidate.get("sharePct")
            rows.append((candidate.get("characterName") or "Unknown candidate",
                         number(candidate.get("votes")), "—" if share is None else f"{share:.2f}%",
                         number(seats.get(candidate.get("id")))))
        table(("Candidate", "Votes", "Share", "Projected seats"), rows)
    print("\nFor support by voter group, open Actions → Demographic poll → Full poll in the game.")


def number(value):
    return "—" if value is None else f"{value:,.0f}"


def percent(value):
    return "—" if value is None else f"{value:.1%}"


def table(headers, rows):
    cells = [headers, *rows]
    widths = [max(map(len, column)) for column in zip(*cells)]
    for row in cells:
        print("  ".join(cell.rjust(width) if i else cell.ljust(width)
                        for i, (cell, width) in enumerate(zip(row, widths))).rstrip())


def identity(row):
    return row.get("stateId"), row.get("sectorType")


def tax_metrics(row, turn):
    assessment = row.get("corporateTaxAssessment") or {}
    national, regional, base = (assessment.get(k) for k in ("national", "regional", "taxableProfit"))
    if assessment.get("turn") != turn or None in (national, regional, base):
        return None
    return national, regional, base, base - national - regional


def market_spec(value):
    try:
        country, sector, pages = value.split(":")
        page_numbers = [int(p) for p in pages.split(",")]
        if not country.isalpha() or not sector.replace("_", "").isalpha() or min(page_numbers) < 1:
            raise ValueError
        return country.upper(), sector.lower(), page_numbers
    except ValueError:
        raise argparse.ArgumentTypeError("Use COUNTRY:sector:page[,page]") from None


def fetch_markets(client, specs, limit, company=None):
    markets = defaultdict(dict)
    coverage = defaultdict(set)
    totals = {}
    seen = set()
    def load(key, page):
        request = (*key, page)
        if request in seen:
            return True
        if len(seen) >= limit:
            print(f"Market page cap reached ({limit}).", file=sys.stderr)
            return False
        seen.add(request)
        try:
            data = client.get("market", type=key[1], country=key[0], view="share", page=page)
        except APIError as error:
            print(error, file=sys.stderr)
            return not any(reason in str(error) for reason in (
                "HTTP 429", "HTTP 401", "Market quota reserve"
            ))
        totals[key] = data.get("totalPages")
        coverage[key].add(data.get("page", page))
        for row in data.get("companies", []):
            if row.get("_id"):
                markets[key][row["_id"]] = row
        return True

    for country, sector, pages in specs:
        for page in pages:
            if not load((country, sector), page):
                return markets, coverage, totals
    if company is not None:
        expected = Counter(identity(row) for row in company["sectors"])
        for page in range(1, max((n or 0 for n in totals.values()), default=0) + 1):
            owned = Counter(identity(row) for market in markets.values() for row in market.values()
                            if row.get("corporationId") == company["id"])
            if owned >= expected:
                break
            for key, total in tuple(totals.items()):
                if page <= (total or 0) and not load(key, page):
                    return markets, coverage, totals
    return markets, coverage, totals


def show_company(company, character, turn):
    finance, balance = company["financials"], company["balanceSheet"]
    revenue = finance.get("totalRevenue")
    income = finance.get("operatingIncome")
    print(f"{company['name']} · {company.get('countryId')} · turn {turn}")
    print("Company API figures · reported basis")
    for label, value in (
        ("Revenue", revenue), ("Operating costs", finance.get("operatingCosts")),
        ("Operating income", income), ("Corporate cash", balance.get("cashOnHand")),
        ("Debt", balance.get("totalDebt")), ("Market cap", balance.get("marketCapitalization")),
    ):
        print(f"  {label:20} {number(value):>14}")
    if revenue and income is not None:
        print(f"  {'Operating margin':20} {percent(income / revenue):>14}")
    dividend = finance.get("dividendRate")
    if dividend is not None:
        print(f"  {'Dividend rate':20} {dividend:>13g}%")
    for bond in company.get("bonds", []):
        print(f"  Bond {bond['id'][-8:]} · issued {number(bond.get('totalIssued'))} · "
              f"coupon field {bond.get('couponRate')} · turns remaining {bond.get('turnsRemaining')}")
    if character:
        print(f"\n{character['name']} · {character.get('countryId')} · public balance fields")
        for key in ("cashOnHand", "campaignFunds", "portfolioValue", "netWorth"):
            print(f"  {key:20} {number(character.get(key)):>14}")
        if character.get("netWorth") and character.get("portfolioValue") is not None:
            print(f"  Portfolio / net worth  {percent(character['portfolioValue'] / character['netWorth'])}")


def show_sectors(company, own, turn, sort):
    unmatched = Counter(identity(row) for row in company.get("sectors", []))
    details = []
    country_tax = defaultdict(lambda: [0, 0, 0, 0])
    for row in own.values():
        key = identity(row)
        if not unmatched[key]:
            continue
        unmatched[key] -= 1
        m = tax_metrics(row, turn)
        settlement = row.get("producerSettlement") or {}
        if settlement.get("turn") != turn:
            settlement = {}
        details.append((row, m, settlement))
        if m:
            country_tax[row["countryId"]] = [a + b for a, b in zip(country_tax[row["countryId"]], m)]
    missing = []
    for row in company.get("sectors", []):
        key = identity(row)
        if unmatched[key]:
            unmatched[key] -= 1
            missing.append(row)
    metric = {
        "tax": lambda r, m, s: m[0] + m[1] if m else -float("inf"),
        "after-tax": lambda r, m, s: m[3] if m else -float("inf"),
        "revenue": lambda r, m, s: s.get("revenue", -float("inf")),
        "overhead": lambda r, m, s: (r.get("corporateTaxAssessment") or {}).get("overheadShare", 0) if m else -float("inf"),
    }[sort]
    print(f"\nSector detail · {len(details)}/{len(company.get('sectors', []))} matched, "
          f"{sum(m is not None for _, m, _ in details)} with turn {turn} taxes")
    print("Pre/post tax use assessed taxable profit after allocated overhead. Production settlement is shown separately.")
    rows = []
    for row, metrics, settlement in sorted(details, key=lambda item: metric(*item), reverse=True):
        assessment = row.get("corporateTaxAssessment") or {}
        national, regional, pre, post = metrics or (None,) * 4
        util = row.get("capitalUtilization")
        rows.append((f"{row['stateId']} {row['sectorType']} {row['_id'][-6:]}",
                     number(settlement.get("revenue")), number(settlement.get("profit")),
                     number(pre), number(national), number(regional), number(post),
                     number(assessment.get("overheadShare") if metrics else None),
                     number(settlement.get("idleOperatingCost")), percent(util),
                     number(row.get("plantCount")), number(row.get("workers"))))
    for row in missing:
        rows.append((f"{row['stateId']} {row['sectorType']} (unmatched)", *("—",) * 10, number(row.get("workers"))))
    table(("Sector", "Sales", "Prod. profit", "Pre-tax", "National", "Regional", "Post-tax",
           "Overhead", "Idle cost", "Util.", "Plants", "Workers"), rows)
    if country_tax:
        print("\nTax assessment totals by country · API assessment units")
        country_rows = sorted(country_tax.items(), key=lambda x: -sum(x[1][:2]))
        country_rows.append(("Covered total", tuple(map(sum, zip(*country_tax.values())))))
        table(("Country", "Pre-tax", "National", "Regional", "Total tax", "Post-tax", "Tax / base"),
              [(country, number(pre), number(nat), number(reg), number(nat + reg),
                number(post), percent((nat + reg) / pre if pre > 0 else None))
               for country, (nat, reg, pre, post) in country_rows])
        print(f"Allocated overhead for covered assessments: "
              f"{number(sum(r['corporateTaxAssessment'].get('overheadShare', 0) for r, m, _ in details if m))}")

    history = []
    for row, _, _ in details:
        values = sorted((p for p in row.get("valuationProfitHistory", [])
                         if p["turn"] <= turn and p.get("profit") is not None), key=lambda p: p["turn"])[-4:]
        if values:
            history.append((values[-1]["profit"], row, values))
    if history:
        print("\nValuation profit history · separate API measure")
        table(("Sector", "Latest", "Turn-by-turn"),
              [(f"{r['stateId']} {r['sectorType']} {r['_id'][-6:]}", number(latest),
                "  ".join(f"{p['turn']}={number(p['profit'])}" for p in values))
               for latest, r, values in sorted(history, key=lambda item: item[0])])


def show_sector_basics(company):
    print("\nOperating sites · corporation endpoint figures")
    rows = sorted(company.get("sectors", []), key=lambda r: r.get("revenue") or 0, reverse=True)
    table(("Region", "Type", "Reported revenue", "Reported margin", "Growth", "Workers"),
          [(f"{r.get('stateName', '')} ({r['stateId']})", r["sectorType"], number(r.get("revenue")),
            percent(r["profitMargin"] / 100) if r.get("profitMargin") is not None else "—",
            str(r.get("currentGrowthRate", "—")), number(r.get("workers")))
           for r in rows])


def show_trend(company, turn, maintenance):
    path = CACHE / "trends" / f"{company['id']}.json"
    history = json.loads(path.read_text()) if path.exists() else []
    current = {"turn": turn, "revenue": company["financials"].get("totalRevenue"),
               "operating costs": company["financials"].get("operatingCosts")}
    if maintenance is not None:
        current["maintenance"] = maintenance
    if not history or any(history[-1].get(key) != value for key, value in current.items()):
        history.append(current | {"recordedAt": datetime.now(UTC).isoformat(timespec="seconds")})
        write_json(path, history)
    comparisons = []
    for key in ("revenue", "operating costs", "maintenance"):
        if key not in current:
            continue
        if key == "maintenance":
            previous = [row for row in history[:-1] if key in row]
        else:
            previous = [row for row in history[:-1] if row["turn"] <= turn and (
                row["turn"], row.get("revenue"), row.get("operating costs")
            ) != (turn, current["revenue"], current["operating costs"])]
        if not previous or previous[-1][key] is None or current[key] is None:
            continue
        prior = previous[-1]
        old, new = prior[key], current[key]
        comparisons.append((key, str(prior["turn"]), number(old), number(new),
                            number(new - old), percent((new - old) / abs(old) if old else None)))
    print("\nFinancial trend · locally recorded observations")
    if comparisons:
        table(("Measure", "Prior turn", "Prior", "Current", "Change", "Change %"), comparisons)
    else:
        print("Baseline recorded. Changes appear when another distinct observation is available.")
    if maintenance is not None:
        print(f"Maintenance from game UI: {number(maintenance)}")


def show_peers(markets, coverage, totals, company_id, turn):
    print("\nMarket peers · operating sites with same-turn settlements and positive sales")
    rows = []
    for key, market in sorted(markets.items()):
        peers = []
        own = []
        for row in market.values():
            pnl = row.get("producerSettlement") or {}
            sales = pnl.get("revenue", 0)
            if pnl.get("turn") != turn or sales <= 0 or pnl.get("profit") is None:
                continue
            (own if row["corporationId"] == company_id else peers).append(pnl["profit"] / sales)
        mid = median(peers) if peers else None
        placement = sum(value < median(own) for value in peers) / len(peers) if own and peers else None
        rows.append((" ".join(key), f"{len(coverage[key])}/{totals[key]}", str(len(peers)),
                     percent(mid), percent(median(own) if own else None), percent(placement)))
    table(("Market", "Pages", "Peers", "Peer median margin", "Own median margin", "Peers below own median"), rows)


def show_history(company, turn, periods):
    path = CACHE / "trends" / f"{company['id']}.json"
    history = json.loads(path.read_text()) if path.exists() else []
    observations = defaultdict(dict)
    for row in history:
        observations[row["turn"]].update({k: v for k, v in row.items()
                                          if v is not None and k not in {"turn", "recordedAt"}})
    print("\nCompany history · latest recorded value per turn")
    for period in periods:
        previous = turn - period
        print(f"\nTurn {previous} to {turn} ({period} turns)")
        if previous not in observations:
            print("No local observation for the requested baseline turn.")
            continue
        rows = []
        for key, current in observations.get(turn, {}).items():
            prior = observations[previous].get(key)
            change = current - prior if prior is not None else None
            rows.append((key, number(prior), number(current), number(change),
                         percent(change / abs(prior) if prior else None)))
        table(("Measure", "Baseline", "Current", "Change", "Change %"), rows)
    print("Recorded turns: " + (", ".join(map(str, sorted(observations)[-16:])) or "none"))


def show_assets(company, own):
    assets = defaultdict(lambda: [0, 0, 0, 0])
    for site in own.values():
        parts = assets[site["sectorType"]]
        parts[0] += 1
        for index, key in enumerate(("plantCount", "capacityBookAnchor", "constructionInProgressAnchor"), 1):
            parts[index] += site.get(key) or 0
    print(f"\nOperating assets · {len(own)}/{len(company['sectors'])} sites matched")
    table(("Sector", "Sites", "Plants", "Capacity book (₳)", "Booked construction (₳)"),
          [(key, *map(number, values)) for key, values in sorted(assets.items())])
    print("For stocks and bonds held by the company, open CEO Office → Open portfolio in the game.")


def show_model(command, own, turn, target_tax):
    rows = []
    for site in own.values():
        label = f"{site['stateId']} {site['sectorType']} {site['_id'][-6:]}"
        receipt = site.get("producerSettlement") or {}
        if command == "upkeep" and receipt.get("turn") == turn:
            metrics = [receipt.get(key) for key in (
                "inputsConsumed", "labourPaid", "otherOperatingPaid", "idleOperatingCost"
            )]
            rows.append((sum(value or 0 for value in metrics[:3]),
                         (label, *map(number, metrics), percent(site.get("capitalUtilization")),
                          receipt.get("bindingInput") or "—",
                          number(site.get("constructionInProgressAnchor")))))
        if command == "tax" and (assessment := tax_metrics(site, turn)):
            national, regional, base, after_tax = assessment
            if base > 0:
                scenario = base * (1 - target_tax)
                rows.append((scenario - after_tax, (label, percent((national + regional) / base),
                             number(base), number(after_tax), number(scenario),
                             number(scenario - after_tax))))
    if command == "upkeep":
        print("\nUpkeep model · same-turn production receipts and current build queue")
        table(("Site", "Inputs used", "Payroll paid", "Site costs paid", "Idle floor",
               "Util.", "Binding input", "Build in progress"), [r for _, r in sorted(rows, reverse=True)])
    elif command == "tax":
        print(f"\nTax model · same assessed base at a {target_tax:.1%} hypothetical combined rate")
        print("This sensitivity holds profit constant. It excludes changes in demand, costs and transfer fees.")
        table(("Site", "Current rate", "Base", "Current after tax", "Scenario after tax", "Difference"),
              [r for _, r in sorted(rows, reverse=True)])


def main():
    config = settings()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs="?", default="report",
                        choices=("report", "summary", "tax", "upkeep", "peers", "history", "assets",
                                 "api", "budget", "fund", "elections"))
    parser.add_argument("subject", nargs="?", help="API route, country code, or fund ticker/name/slug")
    parser.add_argument("--param", action="append", default=[], help="API query option as NAME=VALUE")
    parser.add_argument("--region", help="Filter elections by a state or region code, such as OK")
    parser.add_argument("--units", type=float, help="Number of units you hold in the selected fund")
    parser.add_argument("--cost-basis", type=float, help="Total purchase cost of those units")
    parser.add_argument("--company", default=config.get("AHD_COMPANY"), help="Corporation ID or name")
    parser.add_argument("--character", default=config.get("AHD_CHARACTER"), help="Public character ID")
    cache_mode = parser.add_mutually_exclusive_group()
    cache_mode.add_argument("--offline", action="store_true", help="Use only local JSON")
    cache_mode.add_argument("--refresh", action="store_true", help="Refresh dynamic data")
    parser.add_argument("--summary", action="store_true", help="Skip market page requests")
    parser.add_argument("--market", action="append", type=market_spec, help="Override market plan with COUNTRY:sector:page[,page]")
    parser.add_argument("--max-pages", type=int, default=12, help="Maximum market pages per run")
    parser.add_argument("--maintenance", type=float, help="Log the maintenance amount shown in the game UI")
    parser.add_argument("--sort", choices=("tax", "after-tax", "revenue", "overhead"), default="tax")
    parser.add_argument("--target-tax", type=float, default=6,
                        help="Hypothetical combined tax rate in percent for the tax model")
    parser.add_argument("--since-turns", type=int, action="append",
                        help="History baseline in turns ago. Repeat to compare several periods.")
    args = parser.parse_args()
    standalone = {"api", "budget", "fund", "elections"}
    if (args.subject and args.command not in standalone) or (args.param and args.command != "api"):
        parser.error("A subject requires api, budget, fund, or elections. --param requires api.")
    if args.region is not None and (args.command != "elections" or not args.region.strip()):
        parser.error("--region requires elections and a nonempty region code.")
    if args.command not in standalone and (not args.company or args.max_pages < 0):
        parser.error("Set AHD_COMPANY or --company and use a nonnegative page cap.")
    if args.units is not None or args.cost_basis is not None:
        if args.command != "fund" or not args.subject or args.units is None:
            parser.error("Position estimates require fund TICKER --units COUNT.")
        if any(not math.isfinite(v) or v <= 0 for v in (args.units, args.cost_basis) if v is not None):
            parser.error("Units and cost basis must be finite and positive.")
    if args.maintenance is not None and not math.isfinite(args.maintenance):
        parser.error("Maintenance must be a finite amount.")
    if not 0 <= args.target_tax <= 100:
        parser.error("--target-tax must be between 0 and 100.")
    if args.since_turns and (args.command != "history" or min(args.since_turns) < 1):
        parser.error("--since-turns requires history and a positive number of turns.")
    client = Client(config.get("AHD_API_KEY"), args.offline, args.refresh)
    try:
        if args.command == "api":
            show_api(client, args.subject, args.param)
            return 0
        if args.command == "budget":
            show_budget(client, args.subject or "US")
            return 0
        if args.command == "fund":
            show_fund(client, args.subject, args.units, args.cost_basis)
            return 0
        if args.command == "elections":
            show_elections(client, args.subject or "US", args.region)
            return 0
        company = client.get("corporation", **{"id" if args.company.isdecimal() else "name": args.company})
        if not company.get("found", True) or not company.get("id"):
            raise APIError(f"Corporation {args.company} was not found.")
        turn = client.get("game")["currentTurn"]
        character = None
        if args.character:
            try:
                if not args.character.isdecimal():
                    raise APIError("AHD_CHARACTER must be a numeric public character ID.")
                character = client.get(f"character/{args.character}").get("character")
            except APIError as error:
                print(error, file=sys.stderr)
        show_company(company, character, turn)
        show_trend(company, turn, args.maintenance)
        if args.command == "history":
            show_history(company, turn, args.since_turns or [1, 13])
            return 0
        show_sector_basics(company)
        if args.summary or args.command == "summary":
            return 0
        plan = Path(__file__).with_name("data") / "markets.json"
        specs = args.market
        if specs is None:
            stored = json.loads(plan.read_text()) if plan.exists() else {}
            specs = [market_spec(value) for value in stored.get(str(company.get("sequentialId")), [])]
            # Corporation rows expose a country in some API versions. Where it
            # is absent, resolve the region against the public directories.
            countries = {}
            unresolved = {s["stateId"] for s in company["sectors"] if not s.get("countryId")}
            if unresolved:
                directory = client.get("country")
                entries = directory.get("countries", [])
                country_ids = {entry["id"] for entry in entries if entry.get("id")}
                countries = {region: region.split("_", 1)[0] for region in unresolved
                             if "_" in region and region.split("_", 1)[0] in country_ids}
                unresolved.difference_update(countries)
                entries = sorted(entries, key=lambda entry: entry.get("id") != company.get("countryId"))
                for country in entries:
                    if not unresolved:
                        break
                    code = country.get("id") or country.get("code") or country.get("countryId")
                    if not code or country.get("regionCount") == 0:
                        continue
                    try:
                        regions = client.get(f"country/{code}/regions").get("regions", [])
                    except APIError:
                        continue
                    countries.update({r["id"]: code for r in regions if r.get("id") in unresolved})
                    unresolved.difference_update(countries)
                    if not unresolved:
                        break
            existing = {(country, sector) for country, sector, _ in specs}
            for sector in company["sectors"]:
                country = sector.get("countryId") or countries.get(sector["stateId"])
                key = country, sector["sectorType"]
                if country and key not in existing:
                    specs.append((*key, [1]))
                    existing.add(key)
            if unresolved:
                print(f"Unresolved regions: {', '.join(sorted(unresolved))}. Use --market to supply their markets.",
                      file=sys.stderr)
        markets, coverage, totals = fetch_markets(
            client, specs, args.max_pages, company if args.market is None else None
        )
        own = {key: row for market in markets.values() for key, row in market.items()
               if row.get("corporationId") == company["id"]}
        if args.command == "assets":
            show_assets(company, own)
        elif args.command != "peers":
            show_sectors(company, own, turn, args.sort)
        if args.command in {"tax", "upkeep"}:
            show_model(args.command, own, turn, args.target_tax / 100)
        if markets and args.command in {"report", "peers"}:
            show_peers(markets, coverage, totals, company["id"], turn)
        return 0
    except (APIError, KeyError, ValueError) as error:
        print(f"Report unavailable: {error}", file=sys.stderr)
        return 1
    finally:
        client.usage()


if __name__ == "__main__":
    raise SystemExit(main())
