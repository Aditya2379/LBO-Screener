

import argparse
import sys
import os

# Fix Windows console encoding for Unicode output
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from rich.console import Console
from rich.panel import Panel
from rich.text import Text

console = Console(force_terminal=True)

def parse_arguments():
    
    parser = argparse.ArgumentParser(
        prog="LBO Screener",
        description=(
            "Automated Leveraged Buyout (LBO) Screener — "
            "Analyze companies for PE acquisition potential."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    # Input mode (mutually exclusive)
    input_group = parser.add_mutually_exclusive_group(required=True)
    input_group.add_argument(
        "--ticker", "-t",
        type=str,
        help="Single company ticker (e.g., AAPL, RELIANCE.NS, TCS.BO)"
    )
    input_group.add_argument(
        "--batch", "-b",
        type=str,
        help=(
            "Path to a file with one ticker per line (.txt/.csv), "
            "or a comma-separated list of tickers"
        )
    )

    # LBO Assumptions (overrides config.yaml)
    assumptions_group = parser.add_argument_group("LBO Assumptions (override config.yaml)")
    assumptions_group.add_argument(
        "--entry-multiple",
        type=float, default=None,
        help="Entry EV/EBITDA multiple (default: company's current multiple)"
    )
    assumptions_group.add_argument(
        "--exit-multiple",
        type=float, default=None,
        help="Exit EV/EBITDA multiple (default: same as entry multiple)"
    )
    assumptions_group.add_argument(
        "--holding-period",
        type=int, default=None,
        help="Holding period in years (default: 5)"
    )
    assumptions_group.add_argument(
        "--debt-pct",
        type=float, default=None,
        help="Debt as %% of total capital, e.g., 0.60 (default: 0.60)"
    )
    assumptions_group.add_argument(
        "--growth-rate",
        type=float, default=None,
        help="EBITDA growth rate, e.g., 0.08 for 8%% (default: historical CAGR)"
    )
    assumptions_group.add_argument(
        "--cash-sweep",
        type=float, default=None,
        help="Cash sweep %% of excess FCF, e.g., 0.50 (default: 0.50)"
    )

    # Output options
    output_group = parser.add_argument_group("Output Options")
    output_group.add_argument(
        "--excel", "-e",
        action="store_true",
        help="Generate an Excel report in the output/ directory"
    )
    output_group.add_argument(
        "--sensitivity", "-s",
        action="store_true",
        help="Run sensitivity analysis (Entry/Exit and Leverage/Exit tables)"
    )
    output_group.add_argument(
        "--output-dir",
        type=str, default="output",
        help="Directory for Excel reports (default: output/)"
    )
    output_group.add_argument(
        "--sort-by",
        type=str, choices=["irr", "moic"], default="irr",
        help="Metric to sort batch leaderboard by (default: irr)"
    )

    # Configuration
    parser.add_argument(
        "--config",
        type=str, default="config.yaml",
        help="Path to configuration YAML file (default: config.yaml)"
    )

    return parser.parse_args()

def _apply_cli_overrides(asm: dict, args) -> dict:
    
    if args.h_per is not None:
        asm["h_per_yrs"] = args.h_per

    if args.debt_pct is not None:
        asm["debt_equity_split"]["debt_pct"] = args.debt_pct
        asm["debt_equity_split"]["equity_pct"] = 1.0 - args.debt_pct

    if args.growth_rate is not None:
        asm["ebitda_g"] = args.growth_rate

    if args.cash_sweep is not None:
        asm["sweep_pct"] = args.cash_sweep

    return asm

def run_single_analysis(args):
    
    from src.lbo_model import run_lbo_model, load_assumptions
    from src.data_fetcher import fetch_company_data
    from src.display import display_full_analysis, display_sensitivity_table
    from src.sensitivity import entry_exit_sensitivity, leverage_exit_sensitivity
    from src.excel_report import generate_excel_report

    # Load asm
    config_path = args.config
    if not os.path.exists(config_path):
        # Try looking in the script's directory
        script_dir = os.path.dirname(os.path.abspath(__file__))
        config_path = os.path.join(script_dir, "config.yaml")
    asm = load_assumptions(config_path)
    asm = _apply_cli_overrides(asm, args)

    # Fetch company data
    console.print(f"\n[bold cyan]📊 Fetching financial data for [yellow]{args.ticker}[/yellow]...[/bold cyan]\n")
    try:
        company = fetch_company_data(args.ticker)
    except Exception as e:
        console.print(f"[bold red]❌ Error fetching data for {args.ticker}: {e}[/bold red]")
        sys.exit(1)

    # Run LBO model
    console.print("[bold cyan]⚙️  Running LBO model...[/bold cyan]\n")
    result = run_lbo_model(
        company=company,
        asm=asm,
        ent_m=args.ent_m,
        ext_m=args.ext_m
    )

    if result.error:
        console.print(f"[bold red]❌ LBO Model Error: {result.error}[/bold red]")
        sys.exit(1)

    # Run sensitivity analysis if requested
    if args.sensitivity:
        console.print("[bold cyan]📈 Running sensitivity analysis...[/bold cyan]\n")
        sens_config = asm.get("sensitivity", {})
        entry_mults = sens_config.get("entry_multiples", [6, 7, 8, 9, 10, 11, 12])
        exit_mults = sens_config.get("exit_multiples", [6, 7, 8, 9, 10, 11, 12])
        leverage_ratios = sens_config.get("leverage_ratios", [0.40, 0.50, 0.60, 0.70, 0.80])

        result.sensitivity_entry_exit = entry_exit_sensitivity(
            company, asm, entry_mults, exit_mults
        )
        result.sensitivity_leverage_exit = leverage_exit_sensitivity(
            company, asm, leverage_ratios, exit_mults
        )

    # Display results
    display_full_analysis(result)

    # Sensitivity tables display
    if args.sensitivity and result.sensitivity_entry_exit:
        sens_config = asm.get("sensitivity", {})
        entry_mults = sens_config.get("entry_multiples", [6, 7, 8, 9, 10, 11, 12])
        exit_mults = sens_config.get("exit_multiples", [6, 7, 8, 9, 10, 11, 12])
        leverage_ratios = sens_config.get("leverage_ratios", [0.40, 0.50, 0.60, 0.70, 0.80])

        display_sensitivity_table(
            data=result.sensitivity_entry_exit,
            row_labels=[f"{m:.0f}x" for m in entry_mults],
            col_labels=[f"{m:.0f}x" for m in exit_mults],
            title="IRR Sensitivity: Entry Multiple vs. Exit Multiple",
            row_header="Entry",
            col_header="Exit"
        )
        if result.sensitivity_leverage_exit:
            display_sensitivity_table(
                data=result.sensitivity_leverage_exit,
                row_labels=[f"{r:.0%}" for r in leverage_ratios],
                col_labels=[f"{m:.0f}x" for m in exit_mults],
                title="IRR Sensitivity: Leverage Ratio vs. Exit Multiple",
                row_header="Leverage",
                col_header="Exit"
            )

    # Generate Excel report if requested
    if args.excel:
        console.print("\n[bold cyan]📄 Generating Excel report...[/bold cyan]")
        filepath = generate_excel_report(result, output_dir=args.output_dir)
        console.print(f"[bold green]✅ Report saved to: {filepath}[/bold green]\n")

def run_batch_screening(args):
    
    from src.lbo_model import load_assumptions
    from src.screener import load_tickers, screen_companies
    from src.display import display_leaderboard
    from src.excel_report import generate_batch_report

    # Load asm
    config_path = args.config
    if not os.path.exists(config_path):
        script_dir = os.path.dirname(os.path.abspath(__file__))
        config_path = os.path.join(script_dir, "config.yaml")
    asm = load_assumptions(config_path)
    asm = _apply_cli_overrides(asm, args)

    # Load tickers
    tickers = load_tickers(args.batch)
    if not tickers:
        console.print("[bold red]❌ No tickers found. Check your input.[/bold red]")
        sys.exit(1)

    console.print(
        f"\n[bold cyan]🔍 Screening {len(tickers)} companies for LBO potential...[/bold cyan]\n"
    )

    # Screen companies
    results = screen_companies(
        tickers=tickers,
        asm=asm,
        ent_m=args.ent_m,
        ext_m=args.ext_m
    )

    # Sort by specified metric
    successful = [r for r in results if r.status == "success"]
    errors = [r for r in results if r.status != "success"]

    if args.sort_by == "moic":
        successful.sort(key=lambda x: x.moic, reverse=True)
    # Default sort by IRR is already done in screener

    # Re-rank
    for i, r in enumerate(successful):
        r.rank = i + 1

    # Display leaderboard
    display_leaderboard(successful + errors)

    # Generate Excel if requested
    if args.excel:
        console.print("\n[bold cyan]📄 Generating batch screening report...[/bold cyan]")
        filepath = generate_batch_report(
            successful + errors,
            output_dir=args.output_dir
        )
        console.print(f"[bold green]✅ Report saved to: {filepath}[/bold green]\n")

def main():
    
    # Display banner
    banner_text = "LBO SCREENER v1.0\nAutomated Leveraged Buyout Analysis Tool"
    console.print(Panel(banner_text, expand=False, border_style="blue", title="[bold white]LBO[/bold white]"))

    args = parse_arguments()

    try:
        if args.ticker:
            run_single_analysis(args)
        elif args.batch:
            run_batch_screening(args)
    except KeyboardInterrupt:
        console.print("\n[bold yellow]⚠️  Interrupted by user.[/bold yellow]")
        sys.exit(0)
    except Exception as e:
        console.print(f"\n[bold red]❌ Unexpected error: {e}[/bold red]")
        console.print_exception()
        sys.exit(1)

if __name__ == "__main__":
    main()
