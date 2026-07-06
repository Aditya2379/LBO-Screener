

from __future__ import annotations

import logging
import math
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from src import (
    CFProj,
    CFin,
    DTranche,
    LBORes,
    RetAn,
    SnU,
)

logger = logging.getLogger(__name__)

#  Constants / Defaults
_DEFAULT_EBITDA_GROWTH = 0.05       # 5% annual EBITDA growth fallback
_DEFAULT_REVENUE_GROWTH = 0.05      # 5% annual revenue growth fallback
_DEFAULT_DA_PCT_REVENUE = 0.03      # 3% of revenue for D&A
_DEFAULT_CAPEX_PCT_REVENUE = 0.04   # 4% of revenue for CapEx
_DEFAULT_NWC_PCT_REVENUE = 0.05     # 5% of revenue for NWC
_DEFAULT_TAX_RATE = 0.25            # 25% corporate tax rate
_DEFAULT_HOLDING_PERIOD = 5
_DEFAULT_DEBT_PCT = 0.60
_DEFAULT_CASH_SWEEP_PCT = 0.50
_DEFAULT_TXN_FEES_PCT = 0.02

# Debt tranche defaults
_DEFAULT_SENIOR_SHARE = 0.70
_DEFAULT_SENIOR_RATE = 0.06
_DEFAULT_SENIOR_AMORT = 0.05
_DEFAULT_SUB_SHARE = 0.30
_DEFAULT_SUB_RATE = 0.10
_DEFAULT_SUB_AMORT = 0.00

#  Public API

def load_assumptions(config_path: str = "config.yaml") -> dict:
    
    candidates: list[Path] = []

    path = Path(config_path)
    if path.is_absolute():
        candidates.append(path)
    else:
        # Relative to project root (lbo-screener/)
        project_root = Path(__file__).resolve().parent.parent
        candidates.append(project_root / config_path)
        # Relative to cwd
        candidates.append(Path.cwd() / config_path)

    for candidate in candidates:
        if candidate.is_file():
            logger.info("Loading asm from %s", candidate)
            with open(candidate, "r", encoding="utf-8") as fh:
                data = yaml.safe_load(fh)
            return _flatten_assumptions(data)

    raise FileNotFoundError(
        f"Config file '{config_path}' not found. Searched: "
        + ", ".join(str(c) for c in candidates)
    )

def run_lbo_model(
    company: CFin,
    asm: dict,
    ent_m: Optional[float] = None,
    ext_m: Optional[float] = None,
) -> LBORes:
    
    logger.info("Running LBO model for %s (%s)", company.ticker, company.company_name)

    # 0. Validate inputs
    if company.ebitda is None or company.ebitda <= 0:
        msg = (
            f"EBITDA is {company.ebitda} for {company.ticker} — "
            "cannot run LBO model on zero or negative EBITDA."
        )
        logger.warning(msg)
        return _error_result(company, asm, msg)

    # Resolve entry / exit multiples
    if ent_m is None:
        ent_m = company.ev_ebitda if company.ev_ebitda > 0 else 10.0
        logger.info("Using current EV/EBITDA as entry multiple: %.2fx", ent_m)
    if ext_m is None:
        ext_m = ent_m
        logger.info("Using entry multiple as exit multiple: %.2fx", ext_m)

    a = _resolve_assumptions(asm, company)

    h_per: int = a["h_per"]
    debt_pct: float = a["debt_pct"]
    txn_fees_pct: float = a["transaction_fees_pct"]
    sweep_pct: float = a["sweep_pct"]
    tax_rate: float = a["tax_rate"]

    ebitda_growth: float = a["ebitda_g"]
    revenue_growth: float = a["rev_g"]
    da_pct_rev: float = a["da_pct_revenue"]
    capex_pct_rev: float = a["capex_pct_revenue"]
    nwc_pct_rev: float = a["nwc_pct_revenue"]

    senior_cfg = a["senior"]
    sub_cfg = a["sub"]

    #  Step 1: Sources & Uses
    ev = ent_m * company.ebitda
    txn_fees = txn_fees_pct * ev
    total_uses = ev + txn_fees

    t_debt = debt_pct * total_uses
    senior_debt = senior_cfg["share_of_debt"] * t_debt
    sub_debt = sub_cfg["share_of_debt"] * t_debt
    sponsor_equity = total_uses - t_debt

    if sponsor_equity <= 0:
        msg = (
            f"Sponsor equity is non-positive ({sponsor_equity:.1f}M) — "
            "leverage is too high for {company.ticker}."
        )
        logger.warning(msg)
        return _error_result(company, asm, msg)

    sources_and_uses = SnU(
        ev=round(ev, 2),
        txn_fees=round(txn_fees, 2),
        total_uses=round(total_uses, 2),
        senior_debt=round(senior_debt, 2),
        subordinated_debt=round(sub_debt, 2),
        t_debt=round(t_debt, 2),
        sponsor_equity=round(sponsor_equity, 2),
        total_sources=round(t_debt + sponsor_equity, 2),
        ent_m=round(ent_m, 2),
        total_leverage=round(t_debt / company.ebitda, 2),
        senior_leverage=round(senior_debt / company.ebitda, 2),
    )

    logger.debug(
        "Sources & Uses — EV: %.1fM  Debt: %.1fM  Equity: %.1fM",
        ev, t_debt, sponsor_equity,
    )

    #  Step 2: Cash Flow Projection
    years: List[int] = list(range(1, h_per + 1))

    # Base-year figures (Year 0 = LTM at acquisition)
    base_revenue = company.revenue
    base_ebitda = company.ebitda

    proj_revenue: List[float] = []
    proj_ebitda: List[float] = []
    proj_da: List[float] = []
    proj_ebit: List[float] = []
    proj_taxes: List[float] = []
    proj_nopat: List[float] = []
    proj_plus_da: List[float] = []
    proj_capex: List[float] = []
    proj_nwc_change: List[float] = []
    proj_ufcf: List[float] = []

    prev_revenue = base_revenue

    for yr in years:
        rev = base_revenue * (1 + revenue_growth) ** yr
        ebitda_yr = base_ebitda * (1 + ebitda_growth) ** yr

        da = da_pct_rev * rev
        ebit_yr = ebitda_yr - da

        capex = capex_pct_rev * rev
        delta_nwc = nwc_pct_rev * (rev - prev_revenue)

        proj_revenue.append(round(rev, 2))
        proj_ebitda.append(round(ebitda_yr, 2))
        proj_da.append(round(da, 2))
        proj_ebit.append(round(ebit_yr, 2))
        proj_capex.append(round(capex, 2))
        proj_nwc_change.append(round(delta_nwc, 2))

        # debt service on top.
        #
        # Here we follow the standard approach:
        #   Unlevered FCF = NOPAT + D&A - CapEx - ΔNWC
        #
        # shield for the final projection table.

        # Preliminary (unlevered) tax and NOPAT
        taxes_unlevered = tax_rate * max(ebit_yr, 0)
        nopat_yr = ebit_yr - taxes_unlevered

        ufcf = nopat_yr + da - capex - delta_nwc

        proj_taxes.append(round(taxes_unlevered, 2))
        proj_nopat.append(round(nopat_yr, 2))
        proj_plus_da.append(round(da, 2))
        proj_ufcf.append(round(ufcf, 2))

        prev_revenue = rev

    #  Step 3: Debt Schedule
    # Build DTranche objects
    senior_tranche = DTranche(
        name="Senior Debt",
        initial_balance=round(senior_debt, 2),
        interest_rate=senior_cfg["interest_rate"],
        amort_rate=senior_cfg["amort"],
    )
    sub_tranche = DTranche(
        name="Subordinated Debt",
        initial_balance=round(sub_debt, 2),
        interest_rate=sub_cfg["interest_rate"],
        amort_rate=sub_cfg["amort"],
    )

    tranches = [senior_tranche, sub_tranche]

    # Year-by-year interest & repayment tracking
    total_interest_by_year: List[float] = []
    total_mandatory_by_year: List[float] = []
    total_sweep_by_year: List[float] = []
    levered_fcf: List[float] = []

    for yr_idx in range(h_per):
        # --- Beginning balances ---
        for t in tranches:
            if yr_idx == 0:
                beg_bal = t.initial_balance
            else:
                beg_bal = t.ending_balance[-1]
            t.beginning_balance.append(round(beg_bal, 2))

        # --- Interest payments ---
        total_interest = 0.0
        for t in tranches:
            interest = t.beginning_balance[-1] * t.interest_rate
            t.int_pay.append(round(interest, 2))
            total_interest += interest

        # --- Recompute taxes with interest tax shield ---
        ebit_yr = proj_ebit[yr_idx]
        taxable_income = max(ebit_yr - total_interest, 0)
        taxes_levered = tax_rate * taxable_income
        nopat_levered = ebit_yr - taxes_levered

        # Update projection lists with levered figures
        proj_taxes[yr_idx] = round(taxes_levered, 2)
        proj_nopat[yr_idx] = round(nopat_levered, 2)

        # Recompute unlevered FCF with updated taxes
        ufcf_updated = (
            nopat_levered
            + proj_da[yr_idx]
            - proj_capex[yr_idx]
            - proj_nwc_change[yr_idx]
        )
        proj_ufcf[yr_idx] = round(ufcf_updated, 2)

        total_interest_by_year.append(round(total_interest, 2))

        # --- Mandatory repayments ---
        total_mandatory = 0.0
        for t in tranches:
            mandatory = min(
                t.amort_rate * t.initial_balance,
                t.beginning_balance[-1],  # Cannot exceed outstanding balance
            )
            t.mandatory_repayment.append(round(mandatory, 2))
            total_mandatory += mandatory

        total_mandatory_by_year.append(round(total_mandatory, 2))

        # --- Cash available for sweep ---
        remaining_fcf = ufcf_updated - total_interest - total_mandatory

        sweep_pool = sweep_pct * max(remaining_fcf, 0)
        total_sweep = 0.0

        for t in tranches:
            balance_after_mandatory = t.beginning_balance[-1] - t.mandatory_repayment[-1]
            sweep_applied = min(sweep_pool, max(balance_after_mandatory, 0))
            t.cash_sweep_repayment.append(round(sweep_applied, 2))
            sweep_pool -= sweep_applied
            total_sweep += sweep_applied

        total_sweep_by_year.append(round(total_sweep, 2))

        # --- Ending balances ---
        for t in tranches:
            ending = (
                t.beginning_balance[-1]
                - t.mandatory_repayment[-1]
                - t.cash_sweep_repayment[-1]
            )
            t.ending_balance.append(round(max(ending, 0), 2))

        # --- Levered FCF (after all debt service) ---
        lev_fcf = ufcf_updated - total_interest - total_mandatory - total_sweep
        levered_fcf.append(round(lev_fcf, 2))

    # Build CFProj
    cash_flow_projection = CFProj(
        years=years,
        revenue=proj_revenue,
        ebitda=proj_ebitda,
        da=proj_da,
        ebit=proj_ebit,
        taxes=proj_taxes,
        nopat=proj_nopat,
        plus_da=proj_plus_da,
        less_capex=proj_capex,
        less_nwc_change=proj_nwc_change,
        unlevered_fcf=proj_ufcf,
        less_interest=total_interest_by_year,
        less_mandatory_amort=total_mandatory_by_year,
        less_cash_sweep=total_sweep_by_year,
        levered_fcf=levered_fcf,
    )

    #  Step 4: Returns Calculation
    exit_ebitda = proj_ebitda[-1]
    exit_ev = ext_m * exit_ebitda

    net_debt_exit = sum(t.ending_balance[-1] for t in tranches)
    exit_equity = exit_ev - net_debt_exit

    # MOIC
    moic = exit_equity / sponsor_equity if sponsor_equity > 0 else 0.0

    # Cash-on-Cash
    cash_on_cash = (exit_equity / sponsor_equity - 1) if sponsor_equity > 0 else 0.0

    irr_cfs = [-sponsor_equity] + [0.0] * (h_per - 1) + [exit_equity]
    irr_val = _compute_irr(irr_cfs)

    returns = RetAn(
        entry_equity=round(sponsor_equity, 2),
        exit_enterprise_value=round(exit_ev, 2),
        exit_net_debt=round(net_debt_exit, 2),
        exit_equity_value=round(exit_equity, 2),
        irr=round(irr_val, 6),
        moic=round(moic, 4),
        cash_on_cash=round(cash_on_cash, 4),
    )

    logger.info(
        "LBO result for %s — IRR: %.1f%%  MOIC: %.2fx  Exit Equity: %.1fM",
        company.ticker,
        irr_val * 100,
        moic,
        exit_equity,
    )

    #  Assemble final result
    return LBORes(
        company=company,
        asm=asm,
        sources_and_uses=sources_and_uses,
        debt_tranches=tranches,
        cash_flow_projection=cash_flow_projection,
        returns=returns,
        ext_m=round(ext_m, 2),
        h_per=h_per,
    )

#  Internal helpers

def _flatten_assumptions(raw: Dict[str, Any]) -> dict:
    
    flat: Dict[str, Any] = {}

    # Capital structure
    de = raw.get("debt_equity_split", {})
    flat["debt_pct"] = de.get("debt_pct", _DEFAULT_DEBT_PCT)

    # Debt tranches
    dt = raw.get("debt_tranches", {})
    senior = dt.get("senior", {})
    sub = dt.get("subordinated", {})
    flat["senior"] = {
        "share_of_debt": senior.get("share_of_debt", _DEFAULT_SENIOR_SHARE),
        "interest_rate": senior.get("interest_rate", _DEFAULT_SENIOR_RATE),
        "amort": senior.get("amort", _DEFAULT_SENIOR_AMORT),
    }
    flat["sub"] = {
        "share_of_debt": sub.get("share_of_debt", _DEFAULT_SUB_SHARE),
        "interest_rate": sub.get("interest_rate", _DEFAULT_SUB_RATE),
        "amort": sub.get("amort", _DEFAULT_SUB_AMORT),
    }

    # Deal parameters
    flat["h_per"] = int(raw.get("h_per_yrs", _DEFAULT_HOLDING_PERIOD))
    flat["sweep_pct"] = raw.get("sweep_pct", _DEFAULT_CASH_SWEEP_PCT)
    flat["transaction_fees_pct"] = raw.get("transaction_fees_pct", _DEFAULT_TXN_FEES_PCT)

    # Tax rates (by market)
    flat["tax_rate"] = raw.get("tax_rate", {"india": 0.25, "us": 0.21})

    flat["ebitda_g"] = raw.get("ebitda_g")   # may be None
    flat["rev_g"] = raw.get("rev_g")
    flat["capex_pct_revenue"] = raw.get("capex_pct_of_revenue")
    flat["nwc_pct_revenue"] = raw.get("nwc_pct_of_revenue")
    flat["da_pct_revenue"] = raw.get("da_pct_of_revenue")

    # Sensitivity
    flat["sensitivity"] = raw.get("sensitivity", {})

    return flat

def _resolve_assumptions(
    asm: dict,
    company: CFin,
) -> dict:
    
    a: Dict[str, Any] = {}

    # --- Holding period ---
    a["h_per"] = int(asm.get("h_per", _DEFAULT_HOLDING_PERIOD))

    # --- Capital structure ---
    a["debt_pct"] = asm.get("debt_pct", _DEFAULT_DEBT_PCT)
    a["transaction_fees_pct"] = asm.get("transaction_fees_pct", _DEFAULT_TXN_FEES_PCT)
    a["sweep_pct"] = asm.get("sweep_pct", _DEFAULT_CASH_SWEEP_PCT)

    # --- Tax rate (market-aware) ---
    tax_cfg = asm.get("tax_rate", {})
    if isinstance(tax_cfg, dict):
        a["tax_rate"] = tax_cfg.get(company.market.lower(), _DEFAULT_TAX_RATE)
    else:
        # Scalar override
        a["tax_rate"] = float(tax_cfg) if tax_cfg is not None else _DEFAULT_TAX_RATE

    # --- Growth rates ---
    ebitda_g = asm.get("ebitda_g")
    if ebitda_g is not None and ebitda_g != "null":
        a["ebitda_g"] = float(ebitda_g)
    elif company.ebitda_cagr and company.ebitda_cagr != 0:
        a["ebitda_g"] = company.ebitda_cagr
        logger.info("Using company EBITDA CAGR: %.2f%%", company.ebitda_cagr * 100)
    else:
        a["ebitda_g"] = _DEFAULT_EBITDA_GROWTH
        logger.info("Falling back to default EBITDA growth: %.0f%%", _DEFAULT_EBITDA_GROWTH * 100)

    revenue_g = asm.get("rev_g")
    if revenue_g is not None and revenue_g != "null":
        a["rev_g"] = float(revenue_g)
    elif company.revenue_cagr and company.revenue_cagr != 0:
        a["rev_g"] = company.revenue_cagr
    else:
        a["rev_g"] = a["ebitda_g"]

    # --- Margin / intensity ratios ---
    da_pct = asm.get("da_pct_revenue")
    a["da_pct_revenue"] = (
        float(da_pct) if da_pct is not None
        else (company.da_pct_revenue if company.da_pct_revenue > 0 else _DEFAULT_DA_PCT_REVENUE)
    )

    capex_pct = asm.get("capex_pct_revenue")
    a["capex_pct_revenue"] = (
        float(capex_pct) if capex_pct is not None
        else (company.capex_pct_revenue if company.capex_pct_revenue > 0 else _DEFAULT_CAPEX_PCT_REVENUE)
    )

    nwc_pct = asm.get("nwc_pct_revenue")
    a["nwc_pct_revenue"] = (
        float(nwc_pct) if nwc_pct is not None
        else (company.nwc_pct_revenue if company.nwc_pct_revenue > 0 else _DEFAULT_NWC_PCT_REVENUE)
    )

    # --- Debt tranches ---
    a["senior"] = asm.get("senior", {
        "share_of_debt": _DEFAULT_SENIOR_SHARE,
        "interest_rate": _DEFAULT_SENIOR_RATE,
        "amort": _DEFAULT_SENIOR_AMORT,
    })
    a["sub"] = asm.get("sub", {
        "share_of_debt": _DEFAULT_SUB_SHARE,
        "interest_rate": _DEFAULT_SUB_RATE,
        "amort": _DEFAULT_SUB_AMORT,
    })

    return a

def _compute_irr(cash_flows: List[float]) -> float:
    
    # --- Attempt 1: numpy_financial ---
    try:
        import numpy_financial as npf  # type: ignore
        result = npf.irr(cash_flows)
        if result is not None and math.isfinite(result):
            return float(result)
    except ImportError:
        logger.debug("numpy_financial not available; trying scipy.")
    except Exception as exc:
        logger.debug("numpy_financial.irr failed: %s", exc)

    # --- Attempt 2: scipy.optimize.brentq ---
    try:
        from scipy.optimize import brentq  # type: ignore

        def _npv(rate: float) -> float:
            return sum(cf / (1 + rate) ** t for t, cf in enumerate(cash_flows))

        irr_val = brentq(_npv, -0.5, 10.0, xtol=1e-8, maxiter=200)
        if math.isfinite(irr_val):
            return float(irr_val)
    except ImportError:
        logger.debug("scipy not available; using built-in bisection.")
    except Exception as exc:
        logger.debug("scipy brentq failed: %s", exc)

    # --- Attempt 3: Pure-Python bisection ---
    return _bisection_irr(cash_flows)

def _bisection_irr(
    cash_flows: List[float],
    lo: float = -0.5,
    hi: float = 10.0,
    tol: float = 1e-8,
    max_iter: int = 300,
) -> float:

    def _npv(rate: float) -> float:
        return sum(cf / (1 + rate) ** t for t, cf in enumerate(cash_flows))

    npv_lo = _npv(lo)
    npv_hi = _npv(hi)

    if npv_lo * npv_hi > 0:
        logger.warning(
            "IRR bisection: NPV does not cross zero in [%.2f, %.2f]. "
            "Returning 0.0.",
            lo, hi,
        )
        return 0.0

    for _ in range(max_iter):
        mid = (lo + hi) / 2.0
        npv_mid = _npv(mid)
        if abs(npv_mid) < tol:
            return mid
        if npv_lo * npv_mid < 0:
            hi = mid
        else:
            lo = mid
            npv_lo = npv_mid

    return (lo + hi) / 2.0

def _error_result(
    company: CFin,
    asm: dict,
    error_msg: str,
) -> LBORes:
    
    zero_su = SnU(
        ev=0, txn_fees=0, total_uses=0,
        senior_debt=0, subordinated_debt=0, t_debt=0,
        sponsor_equity=0, total_sources=0,
        ent_m=0, total_leverage=0, senior_leverage=0,
    )
    zero_cf = CFProj(
        years=[], revenue=[], ebitda=[], da=[],
        ebit=[], taxes=[], nopat=[], plus_da=[],
        less_capex=[], less_nwc_change=[], unlevered_fcf=[],
        less_interest=[], less_mandatory_amort=[], less_cash_sweep=[],
        levered_fcf=[],
    )
    zero_ret = RetAn(
        entry_equity=0, exit_enterprise_value=0, exit_net_debt=0,
        exit_equity_value=0, irr=0, moic=0, cash_on_cash=0,
    )
    return LBORes(
        company=company,
        asm=asm,
        sources_and_uses=zero_su,
        debt_tranches=[],
        cash_flow_projection=zero_cf,
        returns=zero_ret,
        ext_m=0,
        h_per=0,
        error=error_msg,
    )
