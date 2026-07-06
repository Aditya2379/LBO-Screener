

from dataclasses import dataclass, field
from typing import Optional

@dataclass
class CFin:
    
    ticker: str
    company_name: str
    market: str                          # 'india' or 'us'
    currency: str                        # 'INR' or 'USD'

    revenue: float
    ebitda: float
    ebit: float
    net_income: float
    da: float
    int_exp: float

    # Balance Sheet
    t_debt: float
    cash: float
    t_assets: float
    t_equity: float

    # Cash Flow Statement
    capex: float           # Positive value representing spend
    ocf: float
    fcf: float

    # Market Data
    mcap: float
    shrs_out: float
    share_prc: float
    ev: float

    # Derived / Historical
    revenue_history: list = field(default_factory=list)   # Last 5 years
    ebitda_history: list = field(default_factory=list)     # Last 5 years
    ebitda_margin: float = 0.0
    revenue_cagr: float = 0.0                             # Historical CAGR
    ebitda_cagr: float = 0.0
    net_working_capital: float = 0.0
    nwc_pct_revenue: float = 0.0
    capex_pct_revenue: float = 0.0
    da_pct_revenue: float = 0.0

    # Valuation Multiples
    ev_ebitda: float = 0.0
    pe_ratio: float = 0.0

@dataclass
class DTranche:
    
    name: str
    initial_balance: float
    interest_rate: float
    amort_rate: float   # % of original balance per year
    # Year-by-year tracking (populated by the model)
    beginning_balance: list = field(default_factory=list)
    int_pay: list = field(default_factory=list)
    mandatory_repayment: list = field(default_factory=list)
    cash_sweep_repayment: list = field(default_factory=list)
    ending_balance: list = field(default_factory=list)

@dataclass
class SnU:
    
    # Uses
    ev: float
    txn_fees: float
    total_uses: float

    # Sources
    senior_debt: float
    subordinated_debt: float
    t_debt: float
    sponsor_equity: float
    total_sources: float

    # Multiples
    ent_m: float
    total_leverage: float               # Total Debt / EBITDA
    senior_leverage: float              # Senior Debt / EBITDA

@dataclass
class CFProj:
    
    years: list                         # [1, 2, 3, 4, 5]
    revenue: list
    ebitda: list
    da: list
    ebit: list
    taxes: list
    nopat: list                         # Net Operating Profit After Tax
    plus_da: list                       # Add back D&A
    less_capex: list
    less_nwc_change: list               # Change in Net Working Capital
    unlevered_fcf: list                 # Free Cash Flow before debt service
    less_interest: list                 # Total interest across all tranches
    less_mandatory_amort: list
    less_cash_sweep: list
    levered_fcf: list                   # FCF after debt service

@dataclass
class RetAn:
    
    entry_equity: float
    exit_enterprise_value: float
    exit_net_debt: float
    exit_equity_value: float
    irr: float                          # Internal Rate of Return (as decimal)
    moic: float                         # Multiple on Invested Capital
    cash_on_cash: float                 # Cash-on-Cash return

@dataclass
class LBORes:
    
    company: CFin
    asm: dict
    sources_and_uses: SnU
    debt_tranches: list                  # List of DTranche objects
    cash_flow_projection: CFProj
    returns: RetAn
    ext_m: float
    h_per: int
    # Sensitivity results (populated separately)
    sensitivity_entry_exit: Optional[list] = None    # 2D list of IRRs
    sensitivity_leverage_exit: Optional[list] = None  # 2D list of IRRs
    error: Optional[str] = None          # Error message if model failed

@dataclass
class ScreeningResult:
    
    rank: int
    ticker: str
    company_name: str
    market: str
    ev_ebitda: float
    entry_equity: float
    irr: float
    moic: float
    total_leverage: float
    status: str                          # 'success', 'error', 'warning'
    error_message: str = ""
