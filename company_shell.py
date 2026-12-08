"""Interactive company reports from the signed-in game web endpoints."""

import cmd
import json
import re
from threading import Lock
from time import monotonic

from game_reads import APIError, fetch_ad_quote, get_game_json
from presentation import number, show_ad_quote, table


TURNS_PER_FINANCIAL_DAY = 24
QUARTER_TURNS = 12
CACHE_SECONDS = 15 * 60
FINANCIAL_LINES = (
    ("Revenue", "totalRevenue"), ("Sector maintenance", "maintenanceCosts"),
    ("Wages", "laborCosts"), ("Freight", "freightCosts"), ("Growth", "growthCosts"),
    ("Marketing", "marketingCosts"), ("Logistics", "logisticsCosts"), ("R&D", "rdCosts"),
    ("CEO salary", "ceoSalaryCost"), ("Operating costs", "operatingCosts"),
    ("Operating income", "operatingIncome"), ("Federal tax", "federalTax"),
    ("Regional tax", "stateTax"), ("Bond interest", "bondInterestCost"),
    ("Dividends received", "dividendIncomeReceived"), ("Net income", "income"),
)


def per_turn(value):
    return number(value / TURNS_PER_FINANCIAL_DAY if value is not None else None)


def percent_points(value):
    return "—" if value is None else f"{value:.1f}%"


class CompanyShell(cmd.Cmd):
    intro = "A House Divided terminal. Type help for commands, or bloomberg for the full company view."

    def __init__(self, cookie, company_id, *, stdout=None, cache=None, cache_lock=None):
        super().__init__(stdout=stdout)
        self.cookie = cookie
        self.cache = {} if cache is None else cache
        self.cache_lock = Lock() if cache_lock is None else cache_lock
        self.failed = False
        self.set_company(company_id)

    def emit(self, text=""):
        print(text, file=self.stdout)

    def table(self, headers, rows):
        table(headers, rows, file=self.stdout)

    def set_company(self, company_id):
        if company_id and not re.fullmatch(r"[0-9]{1,24}|[0-9a-fA-F]{24}", company_id):
            raise APIError("Enter the company ID from its game page.")
        self.company_id = company_id
        self.prompt = f"ahd[{company_id or 'no company'}]> "

    def read(self, suffix="", **params):
        if not self.company_id:
            raise APIError("Select a company first with use ID.")
        path = f"/api/corporations/{self.company_id}{suffix}"
        key = path, tuple(sorted(params.items()))
        with self.cache_lock:
            saved = self.cache.get(key)
            if saved is not None and monotonic() - saved[0] < CACHE_SECONDS:
                return saved[1]
            data = get_game_json(path, params, cookie=self.cookie)
            self.cache[key] = monotonic(), data
            return data

    def onecmd(self, line):
        try:
            return super().onecmd(line)
        except (APIError, ValueError) as error:
            self.failed = True
            self.emit(f"Unavailable · {error}")
            return False

    def emptyline(self):
        pass

    def do_use(self, company_id):
        """use ID · Select a company."""
        self.set_company(company_id.strip())

    def do_refresh(self, _):
        """refresh · Clear in-memory data so the next command fetches fresh figures."""
        with self.cache_lock:
            self.cache.clear()
        self.emit("In-memory data cleared.")

    def do_exit(self, _):
        """exit · Close the terminal and discard the session."""
        return True

    def do_EOF(self, line):
        self.emit()
        return self.do_exit(line)

    def do_overview(self, _):
        """overview · Company quote, ownership and operating strengths."""
        data = self.read()
        company = data["corporation"]
        self.emit(f"\n{company['name']} · turn {company.get('currentTurn', '—')} · "
              f"{company.get('headquartersStateName') or company.get('countryId', '—')}")
        self.emit(f"Share quote {company['sharePrice']:,.4f}" if company.get("sharePrice") is not None else "Share quote —")
        fields = (
            ("Market cap", "marketCapitalization"), ("Issued shares", "totalShares"),
            ("Public float", "publicFloat"), ("Market depth (shares)", "marketDepthShares"),
            ("Marketing strength", "marketingStrength"), ("Logistics strength", "logisticsStrength"),
            ("R&D score", "rdScore"),
        )
        self.table(("Measure", "Reported"), [(label, number(company.get(key))) for label, key in fields])
        self.emit(f"Credit rating {company.get('creditRatingSnapshot') or '—'} · "
              f"Dividend {percent_points(company.get('dividendRate'))}")
        if owners := company.get("shareholders"):
            self.table(("Leading shareholders", "Shares"), [
                (row.get("name") or "Unknown", number(row.get("shares")))
                for row in sorted(owners, key=lambda row: row.get("shares") or 0, reverse=True)[:5]
            ])

    def do_financials(self, _):
        """financials · CEO forecast per turn, country totals and balance sheet."""
        data = self.read()
        financials = data.get("financials")
        if financials is None:
            raise APIError("The game withheld financials for this viewer.")
        if fog := data.get("financialFogOfWar"):
            self.emit(f"\nThe game returned estimated books (snapshot turn {fog.get('fogSourceTurn', '—')}).")
        self.emit("\nForecast per turn")
        self.table(("Measure", data["corporation"].get("liquidCurrencyCode") or "Company currency"), [
            (label, per_turn(financials.get(field))) for label, field in FINANCIAL_LINES
        ])
        countries = financials.get("byCountry") or []
        if isinstance(countries, list) and countries:
            self.emit("\nCountry statements per turn")
            self.table(("Country", "Revenue", "Maintenance", "Wages", "Federal tax", "Regional tax", "After-tax result"), [
                (row.get("countryId") or row.get("countryName") or "—", per_turn(row.get("revenue")),
                 per_turn(row.get("maintenanceCosts")), per_turn(row.get("laborCosts")),
                 per_turn(row.get("federalTax")), per_turn(row.get("stateTax")), per_turn(row.get("result")))
                for row in countries
            ])
        sheet = data.get("balanceSheet") or {}
        fields = {
            "assets": (("Cash", "cashOnHand"), ("Sector valuation", "totalSectorNPV"),
                       ("Portfolio", "totalPortfolioValue"), ("Assets", "totalAssets")),
            "liabilities": (("Debt", "totalDebt"),),
            "equity": (("Book equity", "bookValue"),),
        }
        if sheet:
            self.emit("\nBalance sheet · company reporting currency")
            self.table(("Measure", "Reported"), [
                (label, number((sheet.get(section) or {}).get(field)))
                for section, items in fields.items() for label, field in items
            ])

    def do_sectors(self, _):
        """sectors · Site profitability, staffing, production policy and construction."""
        rows = sorted(self.read().get("sectors", []), key=lambda site: site.get("profit") or 0, reverse=True)
        self.emit("\nOperating sites · forecast per turn")
        self.table(("Region", "Sector / ID", "Revenue", "Profit", "Staffed / jobs", "Plants", "Output", "CIP (₳)"), [
            (site.get("stateId", "—"), f"{site.get('strategyId') or site.get('sectorType', '—')} {site['_id'][-6:]}",
             per_turn(site.get("financialRevenue")), per_turn(site.get("profit")),
             f"{number(site.get('workers'))}/{number(site.get('workersDesired'))}",
             number(site.get("plantCount")),
             f"{number(site.get('productionPolicyLevel'))} → {number(site.get('productionPolicy'))}",
             number(site.get("constructionInProgressAnchor"))) for site in rows
        ])

    def do_tax(self, _):
        """tax · Recorded site assessments with the game turn for each charge."""
        sites = self.read().get("sectors", [])
        direct = [(site, site["recordedTax"]) for site in sites if site.get("recordedTax")]
        if not direct:
            raise APIError("No recorded site assessments were visible to this account.")
        self.emit(f"\nRecorded tax assessments per turn · {len(direct)}/{len(sites)} sites")
        self.table(("Turn", "Site", "Taxable profit", "Federal", "Regional", "Profit after tax"), [
            (number(tax["turn"]), f"{site['stateId']} {site['_id'][-6:]}",
             per_turn(tax["taxableProfit"]), per_turn(tax["federalTax"]), per_turn(tax["stateTax"]),
             per_turn(tax["taxableProfit"] - tax["federalTax"] - tax["stateTax"]))
            for site, tax in sorted(direct, key=lambda item: item[1]["taxableProfit"], reverse=True)
        ])

    def do_market(self, sector_id):
        """market [SITE ID] · Company market shares and commodity flows, or one site's competitors."""
        if sector_id:
            sectors = [site for site in self.read().get("sectors", [])
                       if site["_id"].endswith(sector_id.strip())]
            if len(sectors) != 1:
                raise APIError("Use an unambiguous site ID from sectors.")
            site_id = sectors[0]["_id"]
            if not re.fullmatch(r"[0-9a-fA-F]{24}", site_id):
                raise APIError("The game did not return a valid site ID.")
            data = self.read(f"/sectors/{site_id}")
            market = data.get("market") or {}
            self.emit(f"\n{sectors[0]['stateId']} · site share of earned market revenue "
                      f"{percent_points(market.get('marketShare'))}")
            if market.get("totalMarket") is not None:
                self.emit(f"Market revenue per turn (₳) {per_turn(market['totalMarket'])}")
            self.table(("Competitor", "Share"), [
                (row.get("corporationName") or "Unknown", percent_points(row.get("marketShare")))
                for row in sorted(market.get("competitors", []), key=lambda row: row.get("marketShare") or 0,
                                  reverse=True)
            ])
            if exposure := market.get("attackExposure"):
                self.emit(f"Split exposure · {exposure.get('rivalName', 'Unknown')} · "
                      f"{number(exposure.get('plantsAtRisk'))} plants")
            return
        data = self.read("/commodities")
        self.emit("\nSector market position")
        self.table(("Sector", "Share", "Rank", "Competitors"), [
            (row.get("label") or row["sectorType"],
             "—" if row.get("marketSharePercent") is None else f"{row['marketSharePercent']:.3f}%",
             number(row.get("rank")), number(row.get("competitors")))
            for row in data.get("marketShare", [])
        ])
        self.emit("\nCommodity flows · game-reported units")
        self.table(("Commodity", "Output", "Consumed", "Net"), [
            (row.get("label") or row["commodity"], number(row.get("outputUnits")),
             number(row.get("consumptionUnits")), number(row.get("netUnits")))
            for row in data.get("commodities", [])
        ])

    def do_portfolio(self, _):
        """portfolio · Corporate stocks, funds and held bonds."""
        data = self.read("/portfolio")
        self.emit("\nInvestment portfolio")
        self.emit(f"Stocks {number(data.get('totalStockValue'))} · "
              f"Funds {number(data.get('totalFundValue'))} · Bonds {number(data.get('totalBondValue'))}")
        rows = [(row.get("corporationName") or "Stock", number(row.get("shares")),
                 number(row.get("totalValue")), number(row.get("unrealizedPnl")))
                for row in data.get("stockHoldings", [])]
        rows.extend((row["name"], number(row.get("units")), number(row.get("valueAnchor")), "—")
                    for row in data.get("fundHoldings", []))
        self.table(("Stock or fund", "Shares / units", "Reported value", "Reported P&L"), rows)
        if data.get("bondHoldings"):
            self.table(("Held bond issuer", "Units", "Reported value"), [
                (row.get("issuerName") or "Unknown", number(row.get("units")), number(row.get("totalValue")))
                for row in data["bondHoldings"]
            ])
        self.emit("Fund cost basis is unavailable in the company portfolio response.")

    def do_shares(self, _):
        """shares · Bid, ask, and the eight latest trades or issues."""
        company = self.read()["corporation"]
        self.emit("\nShare market")
        for label, field in (("Bid", "marketBidPrice"), ("Ask", "marketAskPrice")):
            value = company.get(field)
            self.emit(f"{label} {value:,.4f}" if value is not None else f"{label} —")
        data = self.read("/shares/history", pageSize=8)
        self.table(("Turn", "Type", "Shares", "Price (₳)", "Value (₳)"), [
            (number(row.get("turn")), row["kind"], number(row.get("shares")),
             f"{row['pricePerShareAnchor']:,.2f}" if row.get("pricePerShareAnchor") is not None else "—",
             number(row.get("totalAnchor"))) for row in data.get("entries", [])
        ])

    def do_bonds(self, _):
        """bonds · Issued debt, coupon rates, and maturity dates."""
        data = self.read("/bonds")
        bonds = data.get("bonds", [])
        self.emit("\nIssued bonds")
        if not bonds:
            self.emit("No issued bonds are visible.")
            return
        self.table(("Bond", "Face value", "Currency", "Coupon", "Due on turn", "Turns left", "Status"), [
            (str(row.get("_id") or row.get("id") or "—")[-8:], number(row.get("totalIssued")),
             row.get("currencyCode") or "—", percent_points(row.get("couponRate")),
             number(row.get("maturityTurn")), number(row.get("turnsRemaining")),
             "Defaulted" if row.get("defaulted") else "Matured" if row.get("matured") else "Active")
            for row in bonds
        ])

    def do_history(self, _):
        """history · Latest settled turn, prior turn and one 12-turn quarter earlier."""
        rows = self.read("/history").get("history", [])
        if not rows:
            raise APIError("The game returned no visible historical snapshots.")
        by_turn = {row["turn"]: row for row in rows}
        latest = max(by_turn)
        self.emit(f"\nSettled company history · {len(by_turn)} snapshot turns returned")
        self.table(("Turn", "Revenue", "Costs", "Net income", "Tax paid", "Cash"), [
            (str(turn), *(number(by_turn.get(turn, {}).get(field))
                          for field in ("revenue", "totalCosts", "income", "corporateTaxPaid", "liquidCapital")))
            for turn in (latest - QUARTER_TURNS, latest - 1, latest)
        ])

    def do_ads(self, args):
        """ads [REGION] [COUNT] · View a signed-in targeted-ad quote."""
        parts = args.split()
        if len(parts) > 2:
            raise APIError("Use ads [REGION] [COUNT].")
        region = parts[0] if parts else None
        count = int(parts[1]) if len(parts) == 2 else 1
        if not 1 <= count <= 50:
            raise APIError("Quote count must be between 1 and 50.")
        show_ad_quote(fetch_ad_quote(region, count, cookie=self.cookie), count, region, file=self.stdout)

    def do_election(self, election_id):
        """election ID · View the game's latest vote count and seat projection."""
        if not re.fullmatch(r"[0-9a-fA-F]{24}", election_id):
            raise APIError("Use the election ID from the game page.")
        data = get_game_json(f"/api/elections/{election_id}/results", cookie=self.cookie)
        race = data["election"]
        self.emit(f"\n{race.get('state', '—')} · {race['electionType']} · {race['status']}")
        if updated := data.get("lastUpdated"):
            self.emit(f"Results updated {updated}")
        if race.get("countryId") == "US":
            seats = race.get("totalSeats") or 0
            if race["electionType"] == "house" and seats > 1:
                gate = min(0.20, max(0.10, 1 / (seats + 1)))
                self.emit(f"Eligibility for {seats} seats · {gate:.2%} minimum party vote share")
            elif race["electionType"] == "stateSenate" and seats > 1:
                self.emit(f"Eligibility for {seats} seats · 10.00% minimum party vote share")
            elif race["electionType"] == "senate" and seats == 1:
                self.emit("One seat · the general-election candidate with the most votes wins")
        self.table(("Candidate", "Votes", "Share", "Projected seats"), [
            (row.get("name") or "Unknown", number(row.get("totalVotes")),
             "—" if row.get("voteSharePct") is None else f"{row['voteSharePct']:.2f}%",
             number(row.get("seatsProjected")))
            for row in sorted(data.get("candidates", []), key=lambda row: row.get("totalVotes") or 0,
                              reverse=True)
        ])

    def do_personal(self, _):
        """personal · Your signed-in character's wallet, savings and investments."""
        data = get_game_json("/api/character/me", cookie=self.cookie)
        character = data.get("character")
        if not character:
            raise APIError("The game did not return an active character for this session.")
        balances = character.get("currencyBalances") or {}
        self.emit(f"\n{character['name']} · personal finances")
        self.emit(f"Campaign funds: {number(balances.get('campaign', character.get('funds')))}")
        self.emit(f"Liquid cash · game reporting basis: {number(character.get('cashOnHand'))}")
        personal, savings = balances.get("personal") or {}, balances.get("savings") or {}
        if personal or savings:
            self.table(("Currency", "Wallet", "Savings"), [
                (currency, number(personal.get(currency)), number(savings.get(currency)))
                for currency in sorted(personal.keys() | savings.keys())
            ])
        try:
            portfolio = get_game_json("/api/character/portfolio", cookie=self.cookie)
        except APIError as error:
            self.failed = True
            self.emit(f"Personal portfolio unavailable · {error}")
            return
        self.table(("Portfolio · game reporting basis", "Value"), [
            (label, number(portfolio.get(field))) for label, field in (
                ("Stocks", "totalValue"), ("Bonds", "totalBondValue"),
                ("Funds", "totalFundValue"), ("Portfolio credit balance owed", "locDebtValue"),
            )
        ])

    def do_raw(self, view):
        """raw [overview|portfolio|market|history|shares] · Print the game response as JSON."""
        paths = {"": "", "overview": "", "portfolio": "/portfolio", "market": "/commodities",
                 "history": "/history", "shares": "/shares/history"}
        if view not in paths:
            raise APIError("Use raw overview, portfolio, market, history, or shares.")
        self.emit(json.dumps(self.read(paths[view]), ensure_ascii=False, indent=2))

    def do_bloomberg(self, company_id):
        """bloomberg [ID] · Overview, forecasts, sites, markets, portfolio, shares and history."""
        if company_id:
            self.set_company(company_id.strip())
        self.do_overview("")
        for section in ("financials", "sectors", "tax", "market", "portfolio", "shares", "bonds", "history"):
            try:
                getattr(self, f"do_{section}")("")
            except (APIError, ValueError) as error:
                self.emit(f"\n{section.capitalize()} unavailable · {error}")

