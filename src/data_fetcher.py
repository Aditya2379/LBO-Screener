

from __future__ import annotations

import logging
import math
import re
from typing import Any, Dict, List, Optional, Tuple

import requests
from bs4 import BeautifulSoup, Tag

from src import CFin

# Logging
logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)s | %(levelname)s | %(message)s",
)

# Constants
_SCREENER_BASE = "https://www.screener.in/company"
_HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}
_REQUEST_TIMEOUT = 30  # seconds

def _safe_float(value: Any, label: str = "field") -> float:
    
    if value is None:
        logger.warning("Missing value for %s — defaulting to 0.0", label)
        return 0.0
    try:
        # Handle strings like "1,234.56" or "₹ 1,234 Cr."
        if isinstance(value, str):
            value = value.replace(",", "").replace("₹", "").replace("$", "").strip()
            # Remove trailing units like " Cr." or " Cr"
            value = re.sub(r"\s*(Cr\.?|Lakh|M|B|T)\.?\s*$", "", value, flags=re.I)
        return float(value)
    except (ValueError, TypeError):
        logger.warning("Cannot convert %r to float for %s — defaulting to 0.0", value, label)
        return 0.0

def _compute_cagr(start: float, end: float, years: int) -> float:
    
    if years <= 0 or start <= 0 or end <= 0:
        return 0.0
    try:
        return (end / start) ** (1.0 / years) - 1.0
    except (ZeroDivisionError, ValueError, OverflowError):
        return 0.0

def _safe_div(numerator: float, denominator: float) -> float:
    
    try:
        if denominator == 0 or math.isnan(denominator):
            return 0.0
        result = numerator / denominator
        return result if math.isfinite(result) else 0.0
    except (ZeroDivisionError, TypeError, ValueError):
        return 0.0

def _detect_market(ticker: str) -> str:
    
    upper = ticker.upper()
    if upper.endswith(".NS") or upper.endswith(".BO"):
        return "india"
    return "us"

def _strip_exchange_suffix(ticker: str) -> str:
    
    return re.sub(r"\.(NS|BO)$", "", ticker, flags=re.I)

class _ScreenerFetcher:

    def __init__(self, ticker: str):
        self.raw_ticker = ticker
        self.base_ticker = _strip_exchange_suffix(ticker)
        self.soup: Optional[BeautifulSoup] = None
        self.url: str = ""

    def _fetch_page(self) -> BeautifulSoup:
        
        for variant in ("consolidated", ""):
            slug = f"{self.base_ticker}/{variant}".rstrip("/") + "/"
            url = f"{_SCREENER_BASE}/{slug}"
            logger.info("Trying Screener.in URL: %s", url)
            try:
                resp = requests.get(url, headers=_HTTP_HEADERS, timeout=_REQUEST_TIMEOUT)
                if resp.status_code == 200:
                    self.url = url
                    return BeautifulSoup(resp.text, "html.parser")
                logger.warning("HTTP %s for %s", resp.status_code, url)
            except requests.RequestException as exc:
                logger.warning("Request failed for %s: %s", url, exc)

        raise RuntimeError(
            f"Could not fetch data from Screener.in for ticker '{self.base_ticker}'. "
            "Verify the ticker symbol or check your network connection."
        )

    def _parse_header_ratios(self) -> Dict[str, float]:
        
        ratios: Dict[str, float] = {}
        top_ratios = self.soup.find("ul", id="top-ratios")
        if not top_ratios:
            # Fallback: look for the ratio list by class
            top_ratios = self.soup.find("ul", class_="company-ratios")
        if not top_ratios:
            logger.warning("Could not locate top-ratios section on Screener.in")
            return ratios

        for li in top_ratios.find_all("li"):
            name_tag = li.find("span", class_="name")
            value_tag = li.find("span", class_="value") or li.find("span", class_="number")
            if name_tag and value_tag:
                label = name_tag.get_text(strip=True).lower()
                val = _safe_float(value_tag.get_text(strip=True), label)
                ratios[label] = val
        logger.debug("Header ratios: %s", ratios)
        return ratios

    @staticmethod
    def _find_section(soup: BeautifulSoup, heading_text: str) -> Optional[Tag]:
        
        for section in soup.find_all("section"):
            h2 = section.find("h2")
            if h2 and heading_text.lower() in h2.get_text(strip=True).lower():
                return section
        return None

    @staticmethod
    def _parse_table_rows(section: Tag) -> Dict[str, List[str]]:
        
        data: Dict[str, List[str]] = {}
        table = section.find("table")
        if not table:
            return data

        for tr in table.find_all("tr"):
            tds = tr.find_all("td")
            if len(tds) < 2:
                continue
            label = tds[0].get_text(strip=True).lower()
            values = [td.get_text(strip=True) for td in tds[1:]]
            data[label] = values
        return data

    def _latest_value(self, rows: Dict[str, List[str]], key: str) -> float:
        
        for label, vals in rows.items():
            if key.lower() in label:
                # Filter out empty strings and return last valid
                nums = [v for v in vals if v.strip()]
                if nums:
                    return _safe_float(nums[-1], key)
        return 0.0

    def _history_values(self, rows: Dict[str, List[str]], key: str, n: int = 5) -> List[float]:
        
        for label, vals in rows.items():
            if key.lower() in label:
                nums = [_safe_float(v, key) for v in vals if v.strip()]
                return nums[-n:] if len(nums) >= n else nums
        return []

    def fetch(self) -> CFin:
        
        self.soup = self._fetch_page()

        ratios = self._parse_header_ratios()
        mcap = ratios.get("market cap", 0.0)
        current_price = ratios.get("current price", ratios.get("stock p/e", 0.0))
        pe_ratio = ratios.get("stock p/e", ratios.get("p/e", 0.0))

        if current_price == 0.0:
            price_tag = self.soup.find("span", id="ticker-price") or \
                        self.soup.find("span", class_="current-price")
            if price_tag:
                current_price = _safe_float(price_tag.get_text(strip=True), "current_price")

        # Company name
        name_tag = self.soup.find("h1")
        company_name = name_tag.get_text(strip=True) if name_tag else self.base_ticker

        pl_section = self._find_section(self.soup, "Profit & Loss")
        pl: Dict[str, List[str]] = {}
        if pl_section:
            pl = self._parse_table_rows(pl_section)
        else:
            logger.warning("Profit & Loss section not found on Screener.in")

        revenue = self._latest_value(pl, "sales") or self._latest_value(pl, "revenue")
        operating_profit = self._latest_value(pl, "operating profit")
        net_income = self._latest_value(pl, "net profit") or self._latest_value(pl, "profit after tax")
        depreciation = self._latest_value(pl, "depreciation")
        interest = self._latest_value(pl, "interest")

        ebitda = operating_profit if operating_profit else 0.0
        ebit = ebitda - depreciation if depreciation else ebitda

        # Historical series for CAGR
        revenue_history = self._history_values(pl, "sales", 5) or self._history_values(pl, "revenue", 5)
        ebitda_history = self._history_values(pl, "operating profit", 5)

        bs_section = self._find_section(self.soup, "Balance Sheet")
        bs: Dict[str, List[str]] = {}
        if bs_section:
            bs = self._parse_table_rows(bs_section)
        else:
            logger.warning("Balance Sheet section not found on Screener.in")

        t_debt = (
            self._latest_value(bs, "borrowings")
            or self._latest_value(bs, "total debt")
            or self._latest_value(bs, "long-term borrowing")
        )
        cash = (
            self._latest_value(bs, "cash & bank")
            or self._latest_value(bs, "cash and bank")
            or self._latest_value(bs, "other assets")  # very rough fallback
        )
        t_assets = self._latest_value(bs, "total assets") or self._latest_value(bs, "total")
        t_equity = (
            self._latest_value(bs, "share capital")
            + self._latest_value(bs, "reserves")
        )

        current_assets = self._latest_value(bs, "other current assets") + self._latest_value(bs, "inventories") + \
                         self._latest_value(bs, "trade receivables") + cash
        current_liabilities = self._latest_value(bs, "other current liabilities") + \
                              self._latest_value(bs, "trade payables")
        nwc = current_assets - current_liabilities

        cf_section = self._find_section(self.soup, "Cash Flow")
        cf: Dict[str, List[str]] = {}
        if cf_section:
            cf = self._parse_table_rows(cf_section)
        else:
            logger.warning("Cash Flow section not found on Screener.in")

        operating_cf = self._latest_value(cf, "operating activity") or self._latest_value(cf, "cash from operating")
        capex_raw = self._latest_value(cf, "fixed assets purchased") or self._latest_value(cf, "investing activity")
        capex = abs(capex_raw) if capex_raw else 0.0  # store as positive
        fcf = operating_cf - capex

        shrs_out = _safe_div(mcap, current_price) if current_price else 0.0

        ev = mcap + t_debt - cash

        ebitda_margin = _safe_div(ebitda, revenue)
        rev_cagr = _compute_cagr(revenue_history[0], revenue_history[-1], len(revenue_history) - 1) \
            if len(revenue_history) >= 2 else 0.0
        ebitda_cagr = _compute_cagr(ebitda_history[0], ebitda_history[-1], len(ebitda_history) - 1) \
            if len(ebitda_history) >= 2 else 0.0
        nwc_pct = _safe_div(nwc, revenue)
        capex_pct = _safe_div(capex, revenue)
        da_pct = _safe_div(depreciation, revenue)
        ev_ebitda = _safe_div(ev, ebitda)

        return CFin(
            ticker=self.raw_ticker,
            company_name=company_name,
            market="india",
            currency="INR",
            revenue=revenue,
            ebitda=ebitda,
            ebit=ebit,
            net_income=net_income,
            da=depreciation,
            int_exp=interest,
            t_debt=t_debt,
            cash=cash,
            t_assets=t_assets,
            t_equity=t_equity,
            capex=capex,
            ocf=operating_cf,
            fcf=fcf,
            mcap=mcap,
            shrs_out=shrs_out,
            share_prc=current_price,
            ev=ev,
            revenue_history=revenue_history,
            ebitda_history=ebitda_history,
            ebitda_margin=ebitda_margin,
            revenue_cagr=rev_cagr,
            ebitda_cagr=ebitda_cagr,
            net_working_capital=nwc,
            nwc_pct_revenue=nwc_pct,
            capex_pct_revenue=capex_pct,
            da_pct_revenue=da_pct,
            ev_ebitda=ev_ebitda,
            pe_ratio=pe_ratio,
        )

class _YFinanceFetcher:

    def __init__(self, ticker: str):
        self.ticker_str = ticker

    @staticmethod
    def _get_item(df, keys: List[str], label: str = "field") -> float:
        
        if df is None or df.empty:
            logger.warning("DataFrame is empty when looking for %s", label)
            return 0.0
        for key in keys:
            if key in df.index:
                val = df.loc[key].iloc[0]
                return _safe_float(val, label)
        logger.warning("None of %s found in DataFrame for %s", keys, label)
        return 0.0

    @staticmethod
    def _get_history_series(df, keys: List[str], n: int = 5) -> List[float]:
        
        if df is None or df.empty:
            return []
        for key in keys:
            if key in df.index:
                series = df.loc[key].dropna().tolist()
                # Reverse: yfinance stores most-recent first
                series = [_safe_float(v, key) for v in reversed(series)]
                return series[-n:]
        return []

    def fetch(self) -> CFin:
        
        try:
            import yfinance as yf
        except ImportError as exc:
            raise ImportError(
                "yfinance is required for US stock data. "
                "Install it with:  pip install yfinance"
            ) from exc

        yticker = yf.Ticker(self.ticker_str)
        info: Dict[str, Any] = {}
        try:
            info = yticker.info or {}
        except Exception as exc:
            logger.warning("yfinance .info failed for %s: %s", self.ticker_str, exc)

        # Fetch financial statements (DataFrames)
        try:
            financials = yticker.financials
        except Exception:
            financials = None
        try:
            balance_sheet = yticker.balance_sheet
        except Exception:
            balance_sheet = None
        try:
            cashflow = yticker.cashflow
        except Exception:
            cashflow = None

        company_name = info.get("longName") or info.get("shortName") or self.ticker_str
        currency = info.get("currency", "USD")
        mcap = _safe_float(info.get("marketCap"), "marketCap")
        current_price = _safe_float(
            info.get("currentPrice") or info.get("regularMarketPrice") or info.get("previousClose"),
            "currentPrice",
        )
        shares_out = _safe_float(info.get("sharesOutstanding"), "sharesOutstanding")
        pe_ratio = _safe_float(info.get("trailingPE") or info.get("forwardPE"), "pe_ratio")
        ev_from_info = _safe_float(info.get("enterpriseValue"), "enterpriseValue")
        ev_ebitda_info = _safe_float(info.get("enterpriseToEbitda"), "ev_ebitda")

        revenue = self._get_item(financials, [
            "Total Revenue", "Revenue", "Operating Revenue",
        ], "revenue")
        ebitda_raw = _safe_float(info.get("ebitda"), "ebitda")
        ebit = self._get_item(financials, [
            "EBIT", "Operating Income", "Operating Profit",
        ], "ebit")
        net_income = self._get_item(financials, [
            "Net Income", "Net Income Common Stockholders",
            "Net Income From Continuing Operations",
        ], "net_income")
        da = self._get_item(cashflow, [
            "Depreciation And Amortization", "Depreciation & Amortization",
            "Depreciation",
        ], "da")
        interest = self._get_item(financials, [
            "Interest Expense", "Interest Expense Non Operating",
            "Net Interest Income",
        ], "int_exp")
        # Make interest a positive expense value
        interest = abs(interest)

        if ebitda_raw:
            ebitda = ebitda_raw
        elif ebit and da:
            ebitda = ebit + da
        else:
            ebitda = ebit  # best-effort

        t_debt = self._get_item(balance_sheet, [
            "Total Debt", "Long Term Debt", "Long Term Debt And Capital Lease Obligation",
            "Net Debt",
        ], "t_debt")
        cash = self._get_item(balance_sheet, [
            "Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments",
            "Cash Financial", "Cash",
        ], "cash")
        t_assets = self._get_item(balance_sheet, [
            "Total Assets",
        ], "t_assets")
        t_equity = self._get_item(balance_sheet, [
            "Total Equity Gross Minority Interest",
            "Stockholders Equity", "Total Stockholder Equity",
            "Common Stock Equity",
        ], "t_equity")

        # NWC = Current Assets − Current Liabilities
        current_assets = self._get_item(balance_sheet, [
            "Current Assets", "Total Current Assets",
        ], "current_assets")
        current_liabilities = self._get_item(balance_sheet, [
            "Current Liabilities", "Total Current Liabilities",
        ], "current_liabilities")
        nwc = current_assets - current_liabilities

        operating_cf = self._get_item(cashflow, [
            "Operating Cash Flow", "Total Cash From Operating Activities",
            "Cash Flow From Continuing Operating Activities",
        ], "operating_cf")
        capex_raw = self._get_item(cashflow, [
            "Capital Expenditure", "Capital Expenditures",
        ], "capex")
        capex = abs(capex_raw) if capex_raw else 0.0
        fcf_info = _safe_float(info.get("freeCashflow"), "fcf")
        fcf = fcf_info if fcf_info else (operating_cf - capex)

        revenue_history = self._get_history_series(financials, [
            "Total Revenue", "Revenue", "Operating Revenue",
        ], 5)
        ebitda_history: List[float] = []
        # Derive EBITDA history from EBIT + D&A per year
        ebit_hist = self._get_history_series(financials, [
            "EBIT", "Operating Income",
        ], 5)
        da_hist = self._get_history_series(cashflow, [
            "Depreciation And Amortization", "Depreciation & Amortization",
            "Depreciation",
        ], 5)
        if ebit_hist and da_hist and len(ebit_hist) == len(da_hist):
            ebitda_history = [e + d for e, d in zip(ebit_hist, da_hist)]
        elif ebit_hist:
            ebitda_history = ebit_hist  # fallback

        ev = ev_from_info if ev_from_info else (mcap + t_debt - cash)

        ebitda_margin = _safe_div(ebitda, revenue)
        rev_cagr = _compute_cagr(revenue_history[0], revenue_history[-1], len(revenue_history) - 1) \
            if len(revenue_history) >= 2 else 0.0
        ebitda_cagr = _compute_cagr(ebitda_history[0], ebitda_history[-1], len(ebitda_history) - 1) \
            if len(ebitda_history) >= 2 else 0.0
        nwc_pct = _safe_div(nwc, revenue)
        capex_pct = _safe_div(capex, revenue)
        da_pct = _safe_div(da, revenue)
        ev_ebitda = ev_ebitda_info if ev_ebitda_info else _safe_div(ev, ebitda)

        # Convert revenue etc. to millions for consistency
        def _to_millions(val: float) -> float:
            return val / 1_000_000.0 if val else 0.0

        return CFin(
            ticker=self.ticker_str,
            company_name=company_name,
            market="us",
            currency=currency,
            revenue=_to_millions(revenue),
            ebitda=_to_millions(ebitda),
            ebit=_to_millions(ebit),
            net_income=_to_millions(net_income),
            da=_to_millions(da),
            int_exp=_to_millions(interest),
            t_debt=_to_millions(t_debt),
            cash=_to_millions(cash),
            t_assets=_to_millions(t_assets),
            t_equity=_to_millions(t_equity),
            capex=_to_millions(capex),
            ocf=_to_millions(operating_cf),
            fcf=_to_millions(fcf),
            mcap=_to_millions(mcap),
            shrs_out=shares_out,       # keep in raw units
            share_prc=current_price,   # keep in raw units
            ev=_to_millions(ev),
            revenue_history=[_to_millions(v) for v in revenue_history],
            ebitda_history=[_to_millions(v) for v in ebitda_history],
            ebitda_margin=ebitda_margin,
            revenue_cagr=rev_cagr,
            ebitda_cagr=ebitda_cagr,
            net_working_capital=_to_millions(nwc),
            nwc_pct_revenue=nwc_pct,
            capex_pct_revenue=capex_pct,
            da_pct_revenue=da_pct,
            ev_ebitda=ev_ebitda,
            pe_ratio=pe_ratio,
        )

def fetch_company_data(ticker: str) -> CFin:
    
    ticker = ticker.strip()
    if not ticker:
        raise ValueError("Ticker symbol cannot be empty.")

    market = _detect_market(ticker)
    logger.info("Fetching data for %s (detected market: %s)", ticker, market)

    try:
        if market == "india":
            data = _ScreenerFetcher(ticker).fetch()
        else:
            data = _YFinanceFetcher(ticker).fetch()

        logger.info(
            "Successfully fetched data for %s — Revenue: %.2f, EBITDA: %.2f, EV: %.2f",
            data.company_name, data.revenue, data.ebitda, data.ev,
        )
        return data

    except Exception as exc:
        logger.error("Failed to fetch data for %s: %s", ticker, exc, exc_info=True)
        raise

if __name__ == "__main__":
    import sys
    import json
    from dataclasses import asdict

    test_ticker = sys.argv[1] if len(sys.argv) > 1 else "AAPL"
    result = fetch_company_data(test_ticker)

    # Pretty-print the result
    d = asdict(result)
    print(json.dumps(d, indent=2, default=str))
