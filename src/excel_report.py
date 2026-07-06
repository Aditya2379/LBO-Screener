

import os
from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import (
    Font, PatternFill, Alignment, Border, Side, numbers
)
from openpyxl.utils import get_column_letter

from src import (
    LBORes, ScreeningResult, SnU,
    CFProj, RetAn, DTranche
)

HEADER_FONT = Font(name="Calibri", bold=True, size=11, color="FFFFFF")
HEADER_FILL = PatternFill(start_color="2F5496", end_color="2F5496", fill_type="solid")
SUBHEADER_FONT = Font(name="Calibri", bold=True, size=10, color="2F5496")
SUBHEADER_FILL = PatternFill(start_color="D6E4F0", end_color="D6E4F0", fill_type="solid")
TITLE_FONT = Font(name="Calibri", bold=True, size=14, color="2F5496")
LABEL_FONT = Font(name="Calibri", bold=True, size=10)
VALUE_FONT = Font(name="Calibri", size=10)
CURRENCY_FORMAT = '#,##0.00'
PERCENT_FORMAT = '0.0%'
MULTIPLE_FORMAT = '0.0x'
THIN_BORDER = Border(
    left=Side(style="thin"), right=Side(style="thin"),
    top=Side(style="thin"), bottom=Side(style="thin")
)
CENTER_ALIGN = Alignment(horizontal="center", vertical="center")
LEFT_ALIGN = Alignment(horizontal="left", vertical="center")
RIGHT_ALIGN = Alignment(horizontal="right", vertical="center")

# Conditional formatting fills for IRR
GREEN_FILL = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
GREEN_FONT = Font(name="Calibri", size=10, color="006100")
YELLOW_FILL = PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid")
YELLOW_FONT = Font(name="Calibri", size=10, color="9C5700")
RED_FILL = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")
RED_FONT = Font(name="Calibri", size=10, color="9C0006")

def _style_header_row(ws, row, max_col):
    
    for col in range(1, max_col + 1):
        cell = ws.cell(row=row, column=col)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = CENTER_ALIGN
        cell.border = THIN_BORDER

def _style_subheader_row(ws, row, max_col):
    
    for col in range(1, max_col + 1):
        cell = ws.cell(row=row, column=col)
        cell.font = SUBHEADER_FONT
        cell.fill = SUBHEADER_FILL
        cell.alignment = CENTER_ALIGN
        cell.border = THIN_BORDER

def _write_label_value(ws, row, col, label, value, fmt=None):
    
    label_cell = ws.cell(row=row, column=col, value=label)
    label_cell.font = LABEL_FONT
    label_cell.alignment = LEFT_ALIGN
    label_cell.border = THIN_BORDER

    value_cell = ws.cell(row=row, column=col + 1, value=value)
    value_cell.font = VALUE_FONT
    value_cell.alignment = RIGHT_ALIGN
    value_cell.border = THIN_BORDER
    if fmt:
        value_cell.number_format = fmt

def _auto_width(ws, min_width=12, max_width=25):
    
    for col_cells in ws.columns:
        max_len = min_width
        col_letter = get_column_letter(col_cells[0].column)
        for cell in col_cells:
            if cell.value is not None:
                max_len = max(max_len, min(len(str(cell.value)) + 4, max_width))
        ws.column_dimensions[col_letter].width = max_len

def _apply_irr_formatting(cell, irr_value):
    
    if irr_value is None or not isinstance(irr_value, (int, float)):
        return
    if irr_value >= 0.20:
        cell.fill = GREEN_FILL
        cell.font = GREEN_FONT
    elif irr_value >= 0.15:
        cell.fill = YELLOW_FILL
        cell.font = YELLOW_FONT
    else:
        cell.fill = RED_FILL
        cell.font = RED_FONT

def _currency_symbol(market: str) -> str:
    
    return "₹" if market == "india" else "$"

def _build_summary_sheet(wb, result: LBORes):
    
    ws = wb.active
    ws.title = "Summary"
    ws.sheet_properties.tabColor = "2F5496"

    company = result.company
    returns = result.returns
    sau = result.sources_and_uses
    sym = _currency_symbol(company.market)

    # Title
    ws.merge_cells("A1:D1")
    title_cell = ws.cell(row=1, column=1, value=f"LBO Analysis — {company.company_name} ({company.ticker})")
    title_cell.font = TITLE_FONT
    title_cell.alignment = LEFT_ALIGN

    ws.cell(row=2, column=1, value=f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}").font = VALUE_FONT
    ws.cell(row=2, column=3, value=f"Market: {company.market.upper()} | Currency: {company.currency}").font = VALUE_FONT

    # Company Overview
    row = 4
    ws.merge_cells(f"A{row}:D{row}")
    ws.cell(row=row, column=1, value="Company Overview").font = SUBHEADER_FONT
    ws.cell(row=row, column=1).fill = SUBHEADER_FILL
    row += 1
    _write_label_value(ws, row, 1, "Company Name", company.company_name)
    _write_label_value(ws, row, 3, "Ticker", company.ticker)
    row += 1
    _write_label_value(ws, row, 1, f"Revenue ({sym}M)", company.revenue, CURRENCY_FORMAT)
    _write_label_value(ws, row, 3, f"EBITDA ({sym}M)", company.ebitda, CURRENCY_FORMAT)
    row += 1
    _write_label_value(ws, row, 1, "EBITDA Margin", company.ebitda_margin, PERCENT_FORMAT)
    _write_label_value(ws, row, 3, "EV/EBITDA", company.ev_ebitda, '0.0x')
    row += 1
    _write_label_value(ws, row, 1, f"Market Cap ({sym}M)", company.mcap, CURRENCY_FORMAT)
    _write_label_value(ws, row, 3, f"Enterprise Value ({sym}M)", company.ev, CURRENCY_FORMAT)

    # Deal Parameters
    row += 2
    ws.merge_cells(f"A{row}:D{row}")
    ws.cell(row=row, column=1, value="Deal Parameters").font = SUBHEADER_FONT
    ws.cell(row=row, column=1).fill = SUBHEADER_FILL
    row += 1
    _write_label_value(ws, row, 1, "Entry Multiple (EV/EBITDA)", sau.ent_m, '0.0x')
    _write_label_value(ws, row, 3, "Exit Multiple (EV/EBITDA)", result.ext_m, '0.0x')
    row += 1
    _write_label_value(ws, row, 1, "Holding Period", f"{result.h_per} years")
    _write_label_value(ws, row, 3, "Total Leverage", sau.total_leverage, '0.0x')
    row += 1
    _write_label_value(ws, row, 1, f"Total Debt ({sym}M)", sau.t_debt, CURRENCY_FORMAT)
    _write_label_value(ws, row, 3, f"Sponsor Equity ({sym}M)", sau.sponsor_equity, CURRENCY_FORMAT)

    # Returns
    row += 2
    ws.merge_cells(f"A{row}:D{row}")
    ws.cell(row=row, column=1, value="Returns Analysis").font = SUBHEADER_FONT
    ws.cell(row=row, column=1).fill = SUBHEADER_FILL
    row += 1
    _write_label_value(ws, row, 1, "IRR", returns.irr, PERCENT_FORMAT)
    _apply_irr_formatting(ws.cell(row=row, column=2), returns.irr)
    _write_label_value(ws, row, 3, "MOIC", returns.moic, '0.00x')
    row += 1
    _write_label_value(ws, row, 1, "Cash-on-Cash Return", returns.cash_on_cash, PERCENT_FORMAT)
    _write_label_value(ws, row, 3, f"Exit Equity ({sym}M)", returns.exit_equity_value, CURRENCY_FORMAT)

    _auto_width(ws)

def _build_sources_uses_sheet(wb, result: LBORes):
    
    ws = wb.create_sheet("Sources & Uses")
    ws.sheet_properties.tabColor = "548235"

    sau = result.sources_and_uses
    sym = _currency_symbol(result.company.market)

    # Title
    ws.merge_cells("A1:D1")
    ws.cell(row=1, column=1, value="Sources & Uses of Funds").font = TITLE_FONT

    # Uses
    row = 3
    headers = ["Uses", f"Amount ({sym}M)", "Sources", f"Amount ({sym}M)"]
    for col, h in enumerate(headers, 1):
        ws.cell(row=row, column=col, value=h)
    _style_header_row(ws, row, 4)

    row = 4
    _write_label_value(ws, row, 1, "Enterprise Value", sau.ev, CURRENCY_FORMAT)
    _write_label_value(ws, row, 3, "Senior Debt", sau.senior_debt, CURRENCY_FORMAT)
    row += 1
    _write_label_value(ws, row, 1, "Transaction Fees", sau.txn_fees, CURRENCY_FORMAT)
    _write_label_value(ws, row, 3, "Subordinated Debt", sau.subordinated_debt, CURRENCY_FORMAT)
    row += 1
    _write_label_value(ws, row, 1, "", "")
    _write_label_value(ws, row, 3, "Sponsor Equity", sau.sponsor_equity, CURRENCY_FORMAT)

    row += 1
    for col in range(1, 5):
        ws.cell(row=row, column=col).border = Border(top=Side(style="double"))
    _write_label_value(ws, row, 1, "Total Uses", sau.total_uses, CURRENCY_FORMAT)
    ws.cell(row=row, column=1).font = Font(name="Calibri", bold=True, size=11)
    ws.cell(row=row, column=2).font = Font(name="Calibri", bold=True, size=11)
    _write_label_value(ws, row, 3, "Total Sources", sau.total_sources, CURRENCY_FORMAT)
    ws.cell(row=row, column=3).font = Font(name="Calibri", bold=True, size=11)
    ws.cell(row=row, column=4).font = Font(name="Calibri", bold=True, size=11)

    # Leverage Metrics
    row += 2
    ws.merge_cells(f"A{row}:B{row}")
    ws.cell(row=row, column=1, value="Leverage Metrics").font = SUBHEADER_FONT
    ws.cell(row=row, column=1).fill = SUBHEADER_FILL
    ws.cell(row=row, column=2).fill = SUBHEADER_FILL
    row += 1
    _write_label_value(ws, row, 1, "Total Leverage (Debt/EBITDA)", sau.total_leverage, '0.0x')
    row += 1
    _write_label_value(ws, row, 1, "Senior Leverage (Sr. Debt/EBITDA)", sau.senior_leverage, '0.0x')

    _auto_width(ws)

def _build_debt_schedule_sheet(wb, result: LBORes):
    
    ws = wb.create_sheet("Debt Schedule")
    ws.sheet_properties.tabColor = "BF8F00"

    sym = _currency_symbol(result.company.market)

    ws.merge_cells("A1:J1")
    ws.cell(row=1, column=1, value="Debt Schedule").font = TITLE_FONT

    row = 3
    headers = [
        "Year",
        f"Senior Beg ({sym}M)", "Sr. Interest", "Sr. Mand. Repay",
        "Sr. Cash Sweep", f"Senior End ({sym}M)",
        f"Sub Beg ({sym}M)", "Sub Interest", "Sub Mand. Repay",
        f"Sub End ({sym}M)"
    ]
    for col, h in enumerate(headers, 1):
        ws.cell(row=row, column=col, value=h)
    _style_header_row(ws, row, len(headers))

    senior = None
    sub = None
    for tranche in result.debt_tranches:
        if tranche.name.lower().startswith("senior"):
            senior = tranche
        else:
            sub = tranche

    if senior and sub:
        years = len(senior.beginning_balance)
        for yr in range(years):
            row += 1
            ws.cell(row=row, column=1, value=yr + 1).alignment = CENTER_ALIGN
            ws.cell(row=row, column=1).border = THIN_BORDER

            values = [
                senior.beginning_balance[yr], senior.int_pay[yr],
                senior.mandatory_repayment[yr], senior.cash_sweep_repayment[yr],
                senior.ending_balance[yr],
                sub.beginning_balance[yr], sub.int_pay[yr],
                sub.mandatory_repayment[yr], sub.ending_balance[yr]
            ]
            for col, val in enumerate(values, 2):
                cell = ws.cell(row=row, column=col, value=val)
                cell.number_format = CURRENCY_FORMAT
                cell.font = VALUE_FONT
                cell.alignment = RIGHT_ALIGN
                cell.border = THIN_BORDER

    _auto_width(ws)

def _build_cash_flow_sheet(wb, result: LBORes):
    
    ws = wb.create_sheet("Cash Flow Projection")
    ws.sheet_properties.tabColor = "4472C4"

    cf = result.cash_flow_projection
    sym = _currency_symbol(result.company.market)

    ws.merge_cells("A1:G1")
    ws.cell(row=1, column=1, value="Projected Cash Flows").font = TITLE_FONT

    row = 3
    # Header row with year numbers
    ws.cell(row=row, column=1, value=f"Line Item ({sym}M)")
    for i, yr in enumerate(cf.years):
        ws.cell(row=row, column=i + 2, value=f"Year {yr}")
    _style_header_row(ws, row, 1 + len(cf.years))

    # Data rows
    line_items = [
        ("Revenue", cf.revenue),
        ("EBITDA", cf.ebitda),
        ("(-) D&A", cf.da),
        ("EBIT", cf.ebit),
        ("(-) Taxes", cf.taxes),
        ("NOPAT", cf.nopat),
        ("(+) D&A", cf.plus_da),
        ("(-) CapEx", cf.less_capex),
        ("(-) ΔNWC", cf.less_nwc_change),
        ("Unlevered FCF", cf.unlevered_fcf),
        ("(-) Interest", cf.less_interest),
        ("(-) Mandatory Amort.", cf.less_mandatory_amort),
        ("(-) Cash Sweep", cf.less_cash_sweep),
        ("Levered FCF", cf.levered_fcf),
    ]

    # Rows that should be bold (subtotals)
    bold_rows = {"EBIT", "NOPAT", "Unlevered FCF", "Levered FCF"}

    for label, values in line_items:
        row += 1
        cell = ws.cell(row=row, column=1, value=label)
        cell.border = THIN_BORDER
        is_bold = label in bold_rows
        cell.font = LABEL_FONT if is_bold else VALUE_FONT

        for i, val in enumerate(values):
            cell = ws.cell(row=row, column=i + 2, value=val)
            cell.number_format = CURRENCY_FORMAT
            cell.alignment = RIGHT_ALIGN
            cell.border = THIN_BORDER
            cell.font = LABEL_FONT if is_bold else VALUE_FONT

        if is_bold:
            for col in range(1, len(values) + 2):
                ws.cell(row=row, column=col).border = Border(
                    top=Side(style="thin"), bottom=Side(style="thin"),
                    left=Side(style="thin"), right=Side(style="thin")
                )

    _auto_width(ws)

def _build_returns_sheet(wb, result: LBORes):
    
    ws = wb.create_sheet("Returns Analysis")
    ws.sheet_properties.tabColor = "7030A0"

    returns = result.returns
    sau = result.sources_and_uses
    sym = _currency_symbol(result.company.market)

    ws.merge_cells("A1:D1")
    ws.cell(row=1, column=1, value="Returns Analysis & Equity Bridge").font = TITLE_FONT

    # Equity Bridge
    row = 3
    ws.merge_cells(f"A{row}:B{row}")
    ws.cell(row=row, column=1, value="Equity Bridge").font = SUBHEADER_FONT
    ws.cell(row=row, column=1).fill = SUBHEADER_FILL
    ws.cell(row=row, column=2).fill = SUBHEADER_FILL

    row += 1
    _write_label_value(ws, row, 1, f"Entry Equity Invested ({sym}M)", returns.entry_equity, CURRENCY_FORMAT)
    row += 1
    _write_label_value(ws, row, 1, f"Exit Enterprise Value ({sym}M)", returns.exit_enterprise_value, CURRENCY_FORMAT)
    row += 1
    _write_label_value(ws, row, 1, f"(-) Net Debt at Exit ({sym}M)", returns.exit_net_debt, CURRENCY_FORMAT)
    row += 1
    ws.cell(row=row, column=1).border = Border(top=Side(style="double"))
    ws.cell(row=row, column=2).border = Border(top=Side(style="double"))
    _write_label_value(ws, row, 1, f"Exit Equity Value ({sym}M)", returns.exit_equity_value, CURRENCY_FORMAT)
    ws.cell(row=row, column=1).font = Font(name="Calibri", bold=True, size=11)
    ws.cell(row=row, column=2).font = Font(name="Calibri", bold=True, size=11)

    # Key Returns
    row += 2
    ws.merge_cells(f"A{row}:B{row}")
    ws.cell(row=row, column=1, value="Key Return Metrics").font = SUBHEADER_FONT
    ws.cell(row=row, column=1).fill = SUBHEADER_FILL
    ws.cell(row=row, column=2).fill = SUBHEADER_FILL

    row += 1
    _write_label_value(ws, row, 1, "Internal Rate of Return (IRR)", returns.irr, PERCENT_FORMAT)
    _apply_irr_formatting(ws.cell(row=row, column=2), returns.irr)
    row += 1
    _write_label_value(ws, row, 1, "Multiple on Invested Capital (MOIC)", returns.moic, '0.00x')
    row += 1
    _write_label_value(ws, row, 1, "Cash-on-Cash Return", returns.cash_on_cash, PERCENT_FORMAT)

    _auto_width(ws)

def _build_sensitivity_sheet(wb, result: LBORes):
    
    ws = wb.create_sheet("Sensitivity Analysis")
    ws.sheet_properties.tabColor = "C00000"

    asm = result.asm
    sens_config = asm.get("sensitivity", {})
    entry_mults = sens_config.get("entry_multiples", [6, 7, 8, 9, 10, 11, 12])
    exit_mults = sens_config.get("exit_multiples", [6, 7, 8, 9, 10, 11, 12])
    leverage_ratios = sens_config.get("leverage_ratios", [0.40, 0.50, 0.60, 0.70, 0.80])

    ws.merge_cells("A1:I1")
    ws.cell(row=1, column=1, value="Sensitivity Analysis").font = TITLE_FONT

    # ── Table 1: Entry Multiple vs Exit Multiple ──
    row = 3
    ws.merge_cells(f"A{row}:H{row}")
    ws.cell(row=row, column=1, value="IRR Sensitivity: Entry Multiple vs. Exit Multiple").font = SUBHEADER_FONT

    if result.sensitivity_entry_exit:
        row += 1
        # Column headers (exit multiples)
        ws.cell(row=row, column=1, value="Entry \\ Exit")
        for j, em in enumerate(exit_mults):
            ws.cell(row=row, column=j + 2, value=f"{em:.0f}x")
        _style_header_row(ws, row, 1 + len(exit_mults))

        for i, entry_m in enumerate(entry_mults):
            row += 1
            cell = ws.cell(row=row, column=1, value=f"{entry_m:.0f}x")
            cell.font = LABEL_FONT
            cell.fill = SUBHEADER_FILL
            cell.alignment = CENTER_ALIGN
            cell.border = THIN_BORDER

            for j, irr_val in enumerate(result.sensitivity_entry_exit[i]):
                cell = ws.cell(row=row, column=j + 2, value=irr_val)
                cell.number_format = PERCENT_FORMAT
                cell.alignment = CENTER_ALIGN
                cell.border = THIN_BORDER
                _apply_irr_formatting(cell, irr_val)
    else:
        row += 1
        ws.cell(row=row, column=1, value="(Sensitivity data not available)").font = VALUE_FONT

    # ── Table 2: Leverage Ratio vs Exit Multiple ──
    row += 3
    ws.merge_cells(f"A{row}:H{row}")
    ws.cell(row=row, column=1, value="IRR Sensitivity: Leverage Ratio vs. Exit Multiple").font = SUBHEADER_FONT

    if result.sensitivity_leverage_exit:
        row += 1
        ws.cell(row=row, column=1, value="Leverage \\ Exit")
        for j, em in enumerate(exit_mults):
            ws.cell(row=row, column=j + 2, value=f"{em:.0f}x")
        _style_header_row(ws, row, 1 + len(exit_mults))

        for i, lev_r in enumerate(leverage_ratios):
            row += 1
            cell = ws.cell(row=row, column=1, value=f"{lev_r:.0%}")
            cell.font = LABEL_FONT
            cell.fill = SUBHEADER_FILL
            cell.alignment = CENTER_ALIGN
            cell.border = THIN_BORDER

            for j, irr_val in enumerate(result.sensitivity_leverage_exit[i]):
                cell = ws.cell(row=row, column=j + 2, value=irr_val)
                cell.number_format = PERCENT_FORMAT
                cell.alignment = CENTER_ALIGN
                cell.border = THIN_BORDER
                _apply_irr_formatting(cell, irr_val)
    else:
        row += 1
        ws.cell(row=row, column=1, value="(Sensitivity data not available)").font = VALUE_FONT

    _auto_width(ws)

def _build_leaderboard_sheet(wb, results: list):
    
    ws = wb.create_sheet("Screening Leaderboard")
    ws.sheet_properties.tabColor = "00B050"

    ws.merge_cells("A1:H1")
    ws.cell(row=1, column=1, value="LBO Screening Leaderboard").font = TITLE_FONT

    row = 3
    headers = ["Rank", "Ticker", "Company", "Market", "EV/EBITDA", "IRR", "MOIC", "Leverage", "Status"]
    for col, h in enumerate(headers, 1):
        ws.cell(row=row, column=col, value=h)
    _style_header_row(ws, row, len(headers))

    for res in results:
        row += 1
        ws.cell(row=row, column=1, value=res.rank).alignment = CENTER_ALIGN
        ws.cell(row=row, column=1).border = THIN_BORDER
        ws.cell(row=row, column=2, value=res.ticker).border = THIN_BORDER
        ws.cell(row=row, column=3, value=res.company_name).border = THIN_BORDER
        ws.cell(row=row, column=4, value=res.market.upper()).alignment = CENTER_ALIGN
        ws.cell(row=row, column=4).border = THIN_BORDER

        ev_cell = ws.cell(row=row, column=5, value=res.ev_ebitda)
        ev_cell.number_format = '0.0x'
        ev_cell.alignment = CENTER_ALIGN
        ev_cell.border = THIN_BORDER

        irr_cell = ws.cell(row=row, column=6, value=res.irr)
        irr_cell.number_format = PERCENT_FORMAT
        irr_cell.alignment = CENTER_ALIGN
        irr_cell.border = THIN_BORDER
        _apply_irr_formatting(irr_cell, res.irr)

        moic_cell = ws.cell(row=row, column=7, value=res.moic)
        moic_cell.number_format = '0.00x'
        moic_cell.alignment = CENTER_ALIGN
        moic_cell.border = THIN_BORDER

        lev_cell = ws.cell(row=row, column=8, value=res.total_leverage)
        lev_cell.number_format = '0.0x'
        lev_cell.alignment = CENTER_ALIGN
        lev_cell.border = THIN_BORDER

        status_cell = ws.cell(row=row, column=9, value=res.status.capitalize())
        status_cell.alignment = CENTER_ALIGN
        status_cell.border = THIN_BORDER
        if res.status == "error":
            status_cell.fill = RED_FILL
            status_cell.font = RED_FONT

    _auto_width(ws)

def generate_excel_report(
    result: LBORes,
    output_dir: str = "output",
    filename: str = None,
    batch_results: list = None
) -> str:
    
    wb = Workbook()

    # Build all sheets
    _build_summary_sheet(wb, result)
    _build_sources_uses_sheet(wb, result)
    _build_debt_schedule_sheet(wb, result)
    _build_cash_flow_sheet(wb, result)
    _build_returns_sheet(wb, result)
    _build_sensitivity_sheet(wb, result)

    # Optional leaderboard sheet for batch mode
    if batch_results:
        _build_leaderboard_sheet(wb, batch_results)

    # Save
    os.makedirs(output_dir, exist_ok=True)
    if filename is None:
        ticker_clean = result.company.ticker.replace(".", "_").replace("/", "_")
        filename = f"{ticker_clean}_lbo_analysis.xlsx"
    filepath = os.path.join(output_dir, filename)
    wb.save(filepath)

    return os.path.abspath(filepath)

def generate_batch_report(
    batch_results: list,
    output_dir: str = "output",
    filename: str = "lbo_screening_results.xlsx"
) -> str:
    
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws.cell(row=1, column=1, value="LBO Batch Screening Report").font = TITLE_FONT
    ws.cell(row=2, column=1, value=f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}").font = VALUE_FONT
    ws.cell(row=3, column=1, value=f"Companies Screened: {len(batch_results)}").font = VALUE_FONT

    successful = [r for r in batch_results if r.status == "success"]
    ws.cell(row=4, column=1, value=f"Successful: {len(successful)} | Errors: {len(batch_results) - len(successful)}").font = VALUE_FONT

    _build_leaderboard_sheet(wb, batch_results)

    os.makedirs(output_dir, exist_ok=True)
    filepath = os.path.join(output_dir, filename)
    wb.save(filepath)

    return os.path.abspath(filepath)
