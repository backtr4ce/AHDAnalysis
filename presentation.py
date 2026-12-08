"""Shared formatting for terminal reports."""


def number(value):
    return "—" if value is None else f"{value:,.0f}"


def percent(value):
    return "—" if value is None else f"{value:.1%}"


def table(headers, rows, *, file=None):
    cells = [headers, *rows]
    widths = [max(map(len, column)) for column in zip(*cells)]
    for row in cells:
        print("  ".join(cell.rjust(width) if i else cell.ljust(width)
                        for i, (cell, width) in enumerate(zip(row, widths))).rstrip(), file=file)


def show_ad_quote(quote, count, region, *, file=None):
    print(f"Targeted-ad quote · {quote.get('stateId', region)} · turn {quote.get('currentTurn', '—')}", file=file)
    if quote.get("enabled") is False:
        print(quote.get("message") or "Targeted ads are unavailable.", file=file)
        return
    print(f"{count} ad action(s) · {quote.get('actionCost', 1) * count} AP", file=file)
    rows = []
    for target in quote.get("targets", []):
        current, after = target["currentBonus"], target["afterBonus"]
        audience = target["eligibleAudience"]
        score = audience * (after - current)
        rows.append((target.get("available", False), score, (
            target["dimension"], target["bucket"], number(audience), percent(target.get("exposure")), f"{current:.3%}",
            f"{after:.3%}", f"{target['cost'] * count:,.2f}", number(score),
            "Yes" if target.get("available") else "No",
        )))
    table(("Dimension", "Group", "Eligible", "Exposure", "Current", "After", "Cost", "Size × lift", "Available"),
          [row for _, _, row in sorted(rows, reverse=True)], file=file)
    print("Size × lift ranks quotes. It is a comparison score and does not estimate votes.", file=file)

