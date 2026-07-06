

import logging
from typing import List, Optional

from rich import box
from rich.columns import Columns
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress
from rich.table import Table
from rich.text import Text

from src import (
    CFProj,
    CFin,
    DTranche,
    LBORes,
    RetAn,
    ScreeningResult,
    SnU,
)

logger = logging.getLogger(__name__)

console = Console(force_terminal=True)

_IRR_GREEN = 0.20   # ≥ 20 %
_IRR_YELLOW = 0.15  # ≥ 15 %

def _currency_symbol(market: str) -> str:
    
    return "₹" if market.lower() == "india" else "$"

def _fmt_currency(value: float, market: str) -> str:
    
    sym = _currency_symbol(market)
    return f"{sym}{value:,.1f}M"

def _fmt_pct(value: float) -> str:
    
    return f"{value * 100:.1f}%"

def _fmt_multiple(value: float) -> str:
    
    return f"{value:.1f}x"

def _irr_style(irr: Optional[float]) -> str:
    
    if irr is None:
        return "dim"
    if irr >= _IRR_GREEN:
        return "bold green"
    if irr >= _IRR_YELLOW:
        return "bold yellow"
    return "bold red"

def _irr_text(irr: Optional[float]) -> Text:
    
    if irr is None:
        return Text("N/A", style="dim")
    return Text(_fmt_pct(irr), style=_irr_style(irr))

#  1. Company Summary

def display_company_summary(company: CFin) -> None:
    
    sym = _currency_symbol(company.market)
    fc = lambda v: _fmt_currency(v, company.market)  # noqa: E731

    lines = [
        f"[bold]{company.company_name}[/bold]  ({company.ticker})",
        f"Market: {company.market.upper()}  |  Currency: {company.currency}",
        "",
        f"Revenue          {fc(company.revenue)}",
        f"EBITDA           {fc(company.ebitda)}  ({_fmt_pct(company.ebitda_margin)} margin)",
        f"EBIT             {fc(company.ebit)}",
        f"Net Income       {fc(company.net_income)}",
        "",
        f"Total Debt       {fc(company.t_debt)}",
        f"Cash             {fc(company.cash)}",
        f"Enterprise Value {fc(company.ev)}",
        f"Market Cap       {fc(company.mcap)}",
        "",
        f"EV / EBITDA      {_fmt_multiple(company.ev_ebitda)}",
        f"P / E            {_fmt_multiple(company.pe_ratio)}",
        f"Revenue CAGR     {_fmt_pct(company.revenue_cagr)}",
        f"EBITDA CAGR      {_fmt_pct(company.ebitda_cagr)}",
        f"CapEx / Revenue  {_fmt_pct(company.capex_pct_revenue)}",
    ]

    panel = Panel(
        "\n".join(lines),
        title="[bold cyan]Company Summary[/bold cyan]",
        border_style="cyan",
        expand=False,
    )
    console.print(panel)

#  2. Sources & Uses

def display_sources_and_uses(sau: SnU, market: str = "us") -> None:
    
    fc = lambda v: _fmt_currency(v, market)  # noqa: E731

    uses_table = Table(
        title="Uses",
        box=box.SIMPLE_HEAVY,
        show_edge=False,
        title_style="bold",
    )
    uses_table.add_column("Item", style="cyan")
    uses_table.add_column("Amount", justify="right")
    uses_table.add_row("Enterprise Value", fc(sau.ev))
    uses_table.add_row("Transaction Fees", fc(sau.txn_fees))
    uses_table.add_row(
        "[bold]Total Uses[/bold]",
        f"[bold]{fc(sau.total_uses)}[/bold]",
    )

    sources_table = Table(
        title="Sources",
        box=box.SIMPLE_HEAVY,
        show_edge=False,
        title_style="bold",
    )
    sources_table.add_column("Item", style="cyan")
    sources_table.add_column("Amount", justify="right")
    sources_table.add_row("Senior Debt", fc(sau.senior_debt))
    sources_table.add_row("Subordinated Debt", fc(sau.subordinated_debt))
    sources_table.add_row("Total Debt", fc(sau.t_debt))
    sources_table.add_row("Sponsor Equity", fc(sau.sponsor_equity))
    sources_table.add_row(
        "[bold]Total Sources[/bold]",
        f"[bold]{fc(sau.total_sources)}[/bold]",
    )

    sources_table.add_section()
    sources_table.add_row("Entry Multiple", _fmt_multiple(sau.ent_m))
    sources_table.add_row("Total Leverage", _fmt_multiple(sau.total_leverage))
    sources_table.add_row("Senior Leverage", _fmt_multiple(sau.senior_leverage))

    console.print(
        Panel(
            Columns([uses_table, sources_table], padding=(0, 4)),
            title="[bold cyan]Sources & Uses[/bold cyan]",
            border_style="cyan",
            expand=False,
        )
    )

#  3. Debt Schedule

def display_debt_schedule(
    tranches: List[DTranche],
    years: int,
    market: str = "us",
) -> None:
    
    fc = lambda v: _fmt_currency(v, market)  # noqa: E731

    table = Table(
        title="Debt Schedule",
        box=box.ROUNDED,
        title_style="bold cyan",
        show_lines=True,
    )

    table.add_column("Year", justify="center", style="bold")

    senior = next((t for t in tranches if "senior" in t.name.lower()), None)
    sub = next((t for t in tranches if "sub" in t.name.lower()), None)

    if senior is None and len(tranches) >= 1:
        senior = tranches[0]
    if sub is None and len(tranches) >= 2:
        sub = tranches[1]

    for label in ("Senior", "Sub"):
        table.add_column(f"{label} Beginning", justify="right")
        table.add_column(f"{label} Interest", justify="right")
        table.add_column(f"{label} Repayment", justify="right")
        table.add_column(f"{label} Ending", justify="right")

    for yr in range(years):
        row: list[str] = [str(yr + 1)]

        for tranche in (senior, sub):
            if tranche is not None and yr < len(tranche.beginning_balance):
                total_repayment = (
                    tranche.mandatory_repayment[yr]
                    + tranche.cash_sweep_repayment[yr]
                )
                row += [
                    fc(tranche.beginning_balance[yr]),
                    fc(tranche.int_pay[yr]),
                    fc(total_repayment),
                    fc(tranche.ending_balance[yr]),
                ]
            else:
                row += ["—"] * 4

        table.add_row(*row)

    console.print(table)

#  4. Cash Flow Projection

def display_cash_flow_projection(
    cf: CFProj,
    market: str = "us",
) -> None:
    
    fc = lambda v: _fmt_currency(v, market)  # noqa: E731

    table = Table(
        title="Cash Flow Projection",
        box=box.ROUNDED,
        title_style="bold cyan",
        show_lines=True,
    )

    table.add_column("Item", style="cyan", min_width=24)
    for yr in cf.years:
        table.add_column(f"Year {yr}", justify="right")

    # Each row: (label, data_list)
    rows = [
        ("Revenue", cf.revenue),
        ("EBITDA", cf.ebitda),
        ("(–) D&A", cf.da),
        ("EBIT", cf.ebit),
        ("(–) Taxes", cf.taxes),
        ("NOPAT", cf.nopat),
        ("(+) D&A", cf.plus_da),
        ("(–) CapEx", cf.less_capex),
        ("(–) ΔNWC", cf.less_nwc_change),
        ("Unlevered FCF", cf.unlevered_fcf),
        ("(–) Interest", cf.less_interest),
        ("(–) Mandatory Amort.", cf.less_mandatory_amort),
        ("(–) Cash Sweep", cf.less_cash_sweep),
        ("Levered FCF", cf.levered_fcf),
    ]

    for label, data in rows:
        is_subtotal = label in ("EBIT", "NOPAT", "Unlevered FCF", "Levered FCF")
        style = "bold" if is_subtotal else ""
        table.add_row(
            f"[{style}]{label}[/{style}]" if style else label,
            *[f"[{style}]{fc(v)}[/{style}]" if style else fc(v) for v in data],
        )

    console.print(table)

#  5. Returns Analysis

def display_returns(returns: RetAn, market: str = "us") -> None:
    
    fc = lambda v: _fmt_currency(v, market)  # noqa: E731

    irr_txt = _irr_text(returns.irr)

    lines = Text()
    lines.append("IRR:            ")
    lines.append_text(irr_txt)
    lines.append("\n")
    lines.append(f"MOIC:           {returns.moic:.2f}x\n")
    lines.append(f"Cash-on-Cash:   {_fmt_pct(returns.cash_on_cash)}\n")
    lines.append("\n")
    lines.append(f"Entry Equity:        {fc(returns.entry_equity)}\n")
    lines.append(f"Exit EV:             {fc(returns.exit_enterprise_value)}\n")
    lines.append(f"Exit Net Debt:       {fc(returns.exit_net_debt)}\n")
    lines.append(f"Exit Equity Value:   {fc(returns.exit_equity_value)}\n")

    panel = Panel(
        lines,
        title="[bold cyan]Returns Analysis[/bold cyan]",
        border_style="cyan",
        expand=False,
    )
    console.print(panel)

#  6. Sensitivity Table

def display_sensitivity_table(
    data: List[List[Optional[float]]],
    row_labels: List[str],
    col_labels: List[str],
    title: str,
    row_header: str,
    col_header: str,
) -> None:
    
    table = Table(
        title=title,
        box=box.ROUNDED,
        title_style="bold cyan",
        show_lines=True,
    )

    # First column is the row-axis header
    table.add_column(
        f"{row_header} \\ {col_header}",
        style="bold",
        justify="center",
    )
    for cl in col_labels:
        table.add_column(str(cl), justify="center")

    for i, rl in enumerate(row_labels):
        cells: list[Text] = []
        for j in range(len(col_labels)):
            irr = data[i][j] if j < len(data[i]) else None
            cells.append(_irr_text(irr))
        table.add_row(str(rl), *cells)

    console.print(table)

#  7. Leaderboard

def display_leaderboard(results: List[ScreeningResult]) -> None:
    
    table = Table(
        title="LBO Screening Leaderboard",
        box=box.HEAVY_EDGE,
        title_style="bold magenta",
        show_lines=True,
    )

    table.add_column("#", justify="center", style="bold", width=4)
    table.add_column("Ticker", style="cyan", min_width=8)
    table.add_column("Company", min_width=20)
    table.add_column("Market", justify="center")
    table.add_column("EV/EBITDA", justify="right")
    table.add_column("Entry Equity", justify="right")
    table.add_column("IRR", justify="center")
    table.add_column("MOIC", justify="right")
    table.add_column("Leverage", justify="right")
    table.add_column("Status", justify="center")

    for r in results:
        if r.status == "success":
            irr_cell = _irr_text(r.irr)
            moic_cell = f"{r.moic:.2f}x"
            ev_cell = _fmt_multiple(r.ev_ebitda)
            equity_cell = f"{r.entry_equity:,.1f}M"
            lev_cell = _fmt_multiple(r.total_leverage)
            status_cell = Text("✓", style="green")
        else:
            irr_cell = Text("—", style="dim")
            moic_cell = "—"
            ev_cell = "—"
            equity_cell = "—"
            lev_cell = "—"
            status_cell = Text(
                r.error_message[:30] if r.error_message else "✗",
                style="red",
            )

        table.add_row(
            str(r.rank),
            r.ticker,
            r.company_name,
            r.market.upper() if r.market else "—",
            ev_cell,
            equity_cell,
            irr_cell,
            moic_cell,
            lev_cell,
            status_cell,
        )

    console.print(table)

#  8. Full Analysis (composite)

def display_full_analysis(result: LBORes) -> None:
    
    market = result.company.market

    console.rule("[bold cyan]LBO Analysis[/bold cyan]")

    # 1. Company overview
    display_company_summary(result.company)

    # 2. Sources & Uses
    display_sources_and_uses(result.sources_and_uses, market=market)

    # 3. Debt schedule
    display_debt_schedule(
        result.debt_tranches,
        years=result.h_per,
        market=market,
    )

    # 4. Cash-flow projection
    display_cash_flow_projection(result.cash_flow_projection, market=market)

    # 5. Returns
    display_returns(result.returns, market=market)

    # 6. Sensitivity tables (if populated)
    if result.sensitivity_entry_exit is not None:
        entry_mults = result.asm.get("sensitivity_entry_multiples", [])
        exit_mults = result.asm.get("sensitivity_exit_multiples", [])
        entry_labels = [_fmt_multiple(m) for m in entry_mults]
        exit_labels = [_fmt_multiple(m) for m in exit_mults]
        display_sensitivity_table(
            data=result.sensitivity_entry_exit,
            row_labels=entry_labels,
            col_labels=exit_labels,
            title="Entry Multiple × Exit Multiple Sensitivity (IRR)",
            row_header="Entry",
            col_header="Exit",
        )

    if result.sensitivity_leverage_exit is not None:
        lev_ratios = result.asm.get("sensitivity_leverage_ratios", [])
        exit_mults = result.asm.get("sensitivity_exit_multiples", [])
        lev_labels = [_fmt_pct(lr) for lr in lev_ratios]
        exit_labels = [_fmt_multiple(m) for m in exit_mults]
        display_sensitivity_table(
            data=result.sensitivity_leverage_exit,
            row_labels=lev_labels,
            col_labels=exit_labels,
            title="Leverage Ratio × Exit Multiple Sensitivity (IRR)",
            row_header="Debt %",
            col_header="Exit",
        )

    console.rule("[bold cyan]End of Analysis[/bold cyan]")
