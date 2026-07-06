# Automated LBO Screener

> **A Python-based Leveraged Buyout analysis tool that automates financial data retrieval, LBO modeling, sensitivity analysis, and report generation for Indian (NSE/BSE) and US equities.**

Built as a finance & analytics project at **IIT Kanpur**.

---

## What It Does

This tool simulates a **Private Equity acquisition** of a publicly traded company using a Leveraged Buyout (LBO) model. It answers the fundamental PE question: *"If we buy this company using mostly debt, what returns can we expect?"*

### Key Features

| Feature | Description |
|---------|-------------|
| **Dual-Market Support** | Analyze Indian stocks (via Screener.in) and US stocks (via Yahoo Finance) |
| **Intermediate LBO Model** | Multiple debt tranches (Senior + Subordinated), cash sweep mechanism |
| **Sensitivity Analysis** | 2D IRR tables for Entry/Exit multiples and Leverage/Exit multiples |
| **Batch Screening** | Screen 10+ companies at once, ranked by IRR/MOIC |
| **Excel Reports** | Professional multi-sheet workbooks with conditional formatting |
| **Rich Terminal Output** | Color-coded tables, progress bars, and formatted panels |

---

## Installation

### Prerequisites
- Python 3.8+
- pip

### Setup

```bash
# Clone or download this project
cd lbo-screener

# Install dependencies
pip install -r requirements.txt
```

### Dependencies
- `requests` + `beautifulsoup4` — Web scraping (Screener.in)
- `yfinance` — Yahoo Finance API
- `numpy` + `numpy-financial` + `scipy` — Financial calculations & IRR
- `openpyxl` — Excel report generation
- `rich` — Terminal formatting
- `pyyaml` — Configuration parsing
- `streamlit` + `plotly` + `pandas` — Web Dashboard

---

## Usage

### Single Company Analysis

```bash
# Analyze a US stock (auto-detected)
python main.py --ticker AAPL

# Analyze an Indian stock
python main.py --ticker RELIANCE.NS

# Custom entry/exit multiples
python main.py --ticker AAPL --entry-multiple 10 --exit-multiple 12

# With sensitivity analysis
python main.py --ticker AAPL --sensitivity

# Generate Excel report
python main.py --ticker AAPL --excel --sensitivity
```

### Batch Screening

```bash
# From a file (one ticker per line)
python main.py --batch tickers.txt --sort-by irr

# Comma-separated list
python main.py --batch "AAPL,MSFT,GOOGL,AMZN,META" --sort-by irr --excel

# Indian stocks batch
python main.py --batch "RELIANCE.NS,TCS.NS,INFY.NS,HDFCBANK.NS" --excel
```

### Web Dashboard

```bash
# Run the Streamlit web app locally
streamlit run app.py
```

---

## LBO Model Methodology

### Step 1: Sources & Uses
Determines how the acquisition is funded:
- **Uses**: Enterprise Value (Entry Multiple × EBITDA) + Transaction Fees (2%)
- **Sources**: Senior Debt (70% of debt @ 6%) + Subordinated Debt (30% @ 10%) + Sponsor Equity

### Step 2: Cash Flow Projection
Projects 5 years of financial performance:
- Revenue & EBITDA growth (historical CAGR or user-defined)
- EBIT = EBITDA − D&A
- Taxes with interest tax shield
- Unlevered FCF = NOPAT + D&A − CapEx − ΔNWC

### Step 3: Debt Schedule
Tracks year-by-year debt paydown:
- **Mandatory Amortization**: 5% of original Senior Debt per year
- **Cash Sweep**: 50% of excess FCF applied to Senior first, then Subordinated
- Interest calculations per tranche

### Step 4: Returns Calculation
- **Exit Enterprise Value** = Exit Multiple × Year-5 EBITDA
- **Exit Equity** = Exit EV − Remaining Net Debt
- **IRR**: Internal Rate of Return on sponsor equity
- **MOIC**: Multiple on Invested Capital (Exit Equity ÷ Entry Equity)

---

## Configuration

Default assumptions are stored in `config.yaml` and can be edited without touching code:

```yaml
debt_equity_split:
  debt_pct: 0.60          # 60% debt / 40% equity
debt_tranches:
  senior:
    interest_rate: 0.06    # 6% for senior debt
  subordinated:
    interest_rate: 0.10    # 10% for sub debt
holding_period_years: 5
cash_sweep_pct: 0.50       # 50% of excess FCF
```

All assumptions can also be overridden via CLI arguments (e.g., `--debt-pct 0.70`).

---

## Excel Report Sheets

When using `--excel`, the generated workbook contains:

| Sheet | Contents |
|-------|----------|
| **Summary** | Company overview, deal parameters, headline returns |
| **Sources & Uses** | Funding structure with leverage metrics |
| **Debt Schedule** | Year-by-year debt balances, interest, amortization |
| **Cash Flow Projection** | 5-year projected P&L and FCF waterfall |
| **Returns Analysis** | Equity bridge, IRR, MOIC, Cash-on-Cash |
| **Sensitivity Analysis** | Color-coded IRR matrices (green/yellow/red) |
| **Screening Leaderboard** | Ranked company list (batch mode only) |

---

## Project Structure

```
lbo-screener/
├── app.py                     # Web Dashboard UI (Streamlit)
├── main.py                    # CLI entry point
├── config.yaml                # Default LBO assumptions
├── requirements.txt           # Python dependencies
├── README.md                  # This file
├── src/
│   ├── __init__.py            # Shared dataclasses
│   ├── data_fetcher.py        # Screener.in + yfinance data retrieval
│   ├── lbo_model.py           # Core LBO computation engine
│   ├── sensitivity.py         # 2D sensitivity analysis
│   ├── screener.py            # Batch screening & ranking
│   ├── display.py             # Rich terminal output
│   └── excel_report.py        # Excel report generation
└── output/                    # Generated reports (auto-created)
```

---

## Assumptions & Limitations

- **EBITDA Proxy**: For Indian stocks, Operating Profit from Screener.in is used as an EBITDA proxy
- **Data Availability**: Free data sources may have gaps; the model uses sensible defaults (logged as warnings)
- **Screener.in Scraping**: HTML structure changes may break the scraper; the module is designed to be easily updated
- **Simplified Model**: This is an intermediate-complexity LBO — it does not model revolving credit facilities, PIK notes, or management rollover
- **Not Investment Advice**: This tool is for educational and analytical purposes only

---

## Skills Demonstrated

- **Private Equity Modeling** — LBO structuring, debt tranches, cash sweep
- **Financial Analysis** — DCF-adjacent valuation, IRR/MOIC, sensitivity analysis
- **Python Automation** — Web scraping, API integration, CLI tools, Streamlit
- **Data Engineering** — Multi-source data normalization, error handling
- **Report Generation** — Professional Excel workbooks with conditional formatting
