import streamlit as st
import pandas as pd
import plotly.graph_objects as go

from src.data_fetcher import fetch_company_data
from src.lbo_model import run_lbo_model, load_assumptions
from src.sensitivity import entry_exit_sensitivity, leverage_exit_sensitivity

# Page config
st.set_page_config(page_title="LBO Screener", page_icon="🏦", layout="wide")

# Minimalist styling for dataframes
st.markdown(, unsafe_allow_html=True)

# Helper functions
def format_currency(val, market):
    sym = "₹" if market.lower() == "india" else "$"
    return f"{sym}{val:,.1f}M"

def color_irr(val):
    if pd.isna(val) or val is None:
        return ""
    if val >= 0.20:
        return 'color: #008000; font-weight: bold;'
    elif val >= 0.15:
        return 'color: #B8860B;'
    else:
        return 'color: #D32F2F;'

# --- Sidebar: Minimalist Controls ---
st.sidebar.title("Configuration")

# Predefined universe of popular companies
COMPANY_UNIVERSE = {
    "Apple Inc. (US)": "AAPL",
    "Microsoft Corp. (US)": "MSFT",
    "NVIDIA Corp. (US)": "NVDA",
    "Alphabet Inc. (US)": "GOOGL",
    "Amazon.com Inc. (US)": "AMZN",
    "Meta Platforms (US)": "META",
    "Reliance Industries (India)": "RELIANCE.NS",
    "Tata Consultancy Services (India)": "TCS.NS",
    "HDFC Bank (India)": "HDFCBANK.NS",
    "Infosys (India)": "INFY.NS",
    "ICICI Bank (India)": "ICICIBANK.NS",
    "Custom Ticker...": "CUSTOM"
}

selected_name = st.sidebar.selectbox("Company", options=list(COMPANY_UNIVERSE.keys()))

if selected_name == "Custom Ticker...":
    ticker = st.sidebar.text_input("Enter Custom Ticker", value="AAPL", help="e.g., AAPL or RELIANCE.NS")
else:
    ticker = COMPANY_UNIVERSE[selected_name]

st.sidebar.markdown("### Core Assumptions")
entry_mult_input = st.sidebar.number_input("Entry Multiple (EV/EBITDA)", min_value=1.0, value=10.0, step=0.5)
debt_pct = st.sidebar.slider("Debt Funding %", 0.0, 1.0, 0.60, 0.05)

with st.sidebar.expander("Advanced Assumptions"):
    exit_mult_input = st.number_input("Exit Multiple (EV/EBITDA)", min_value=1.0, value=10.0, step=0.5)
    growth_rate = st.number_input("EBITDA Growth Rate", -0.5, 0.5, 0.05, 0.01, format="%.2f")
    senior_rate = st.number_input("Senior Debt Rate", 0.0, 0.20, 0.06, 0.01, format="%.2f")
    sub_rate = st.number_input("Subordinated Rate", 0.0, 0.20, 0.10, 0.01, format="%.2f")
    cash_sweep = st.slider("Cash Sweep %", 0.0, 1.0, 0.50, 0.05)

run_button = st.sidebar.button("Run LBO Analysis", type="primary", use_container_width=True)

# --- Main Dashboard ---
if run_button:
    with st.spinner("Executing LBO Model..."):
        try:
            # 1. Load and override asm
            asm = load_assumptions()
            asm["debt_pct"] = debt_pct
            asm["senior"]["interest_rate"] = senior_rate
            asm["sub"]["interest_rate"] = sub_rate
            asm["ebitda_g"] = growth_rate
            asm["sweep_pct"] = cash_sweep

            # 2. Run model
            company = fetch_company_data(ticker)
            entry_m = entry_mult_input if entry_mult_input > 0 else None
            exit_m = exit_mult_input if exit_mult_input > 0 else None
            result = run_lbo_model(company, asm, ent_m=entry_m, ext_m=exit_m)
            
            if result.error:
                st.error(f"Model Error: {result.error}")
            else:
                # 3. Header section
                st.title(f"{company.company_name} ({company.ticker})")
                
                # 4. Create Tabs for clean organization
                tab1, tab2, tab3 = st.tabs(["Overview & Returns", "Cash Flow & Debt", "Sensitivity Analysis"])
                
                # --- TAB 1: OVERVIEW ---
                with tab1:
                    st.markdown("### Target Profile")
                    col1, col2, col3, col4 = st.columns(4)
                    col1.metric("Market Cap", format_currency(company.mcap, company.market))
                    col2.metric("Enterprise Value", format_currency(company.ev, company.market))
                    col3.metric("LTM EBITDA", format_currency(company.ebitda, company.market))
                    col4.metric("Current EV/EBITDA", f"{company.ev_ebitda:.1f}x")
                    
                    st.markdown("---")
                    st.markdown("### Return Metrics")
                    
                    # Clean native metrics for Returns
                    ret_col1, ret_col2, ret_col3 = st.columns(3)
                    ret_col1.metric("IRR", f"{result.returns.irr*100:.1f}%")
                    ret_col2.metric("MOIC", f"{result.returns.moic:.2f}x")
                    ret_col3.metric("Cash-on-Cash", f"{result.returns.cash_on_cash*100:.1f}%")

                # --- TAB 2: CASH FLOWS ---
                with tab2:
                    chart_col1, chart_col2 = st.columns(2)
                    cf = result.cash_flow_projection
                    
                    with chart_col1:
                        fig_cf = go.Figure(go.Waterfall(
                            name="CF", orientation="v",
                            measure=["relative", "relative", "relative", "relative", "relative", "total"],
                            x=["EBITDA", "Taxes", "CapEx", "ΔNWC", "Interest", "Levered FCF"],
                            textposition="outside",
                            y=[cf.ebitda[0], -cf.taxes[0], -cf.less_capex[0], -cf.less_nwc_change[0], -cf.less_interest[0], cf.levered_fcf[0]],
                            connector={"line":{"color":"rgb(63, 63, 63)"}}
                        ))
                        fig_cf.update_layout(title="Year 1 Cash Flow Bridge", showlegend=False, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", margin=dict(t=40, b=0, l=0, r=0))
                        st.plotly_chart(fig_cf, use_container_width=True)
                        
                    with chart_col2:
                        years = [f"Year {y}" for y in cf.years]
                        senior = [t for t in result.debt_tranches if "senior" in t.name.lower()][0]
                        sub = [t for t in result.debt_tranches if "sub" in t.name.lower()][0]
                        
                        fig_debt = go.Figure()
                        fig_debt.add_trace(go.Bar(x=years, y=sub.ending_balance, name='Subordinated Debt', marker_color='#A0A0A0'))
                        fig_debt.add_trace(go.Bar(x=years, y=senior.ending_balance, name='Senior Debt', marker_color='#404040'))
                        fig_debt.update_layout(barmode='stack', title="Debt Amortization Schedule", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", margin=dict(t=40, b=0, l=0, r=0))
                        st.plotly_chart(fig_debt, use_container_width=True)

                # --- TAB 3: SENSITIVITY ---
                with tab3:
                    sens_config = asm.get("sensitivity", {})
                    entry_mults = sens_config.get("entry_multiples", [6, 7, 8, 9, 10, 11, 12])
                    exit_mults = sens_config.get("exit_multiples", [6, 7, 8, 9, 10, 11, 12])
                    lev_ratios = sens_config.get("leverage_ratios", [0.40, 0.50, 0.60, 0.70, 0.80])
                    
                    ee_data = entry_exit_sensitivity(company, asm, entry_mults, exit_mults)
                    le_data = leverage_exit_sensitivity(company, asm, lev_ratios, exit_mults)
                    
                    df_ee = pd.DataFrame(ee_data, index=[f"{m}x" for m in entry_mults], columns=[f"{m}x" for m in exit_mults])
                    df_le = pd.DataFrame(le_data, index=[f"{r*100:.0f}%" for r in lev_ratios], columns=[f"{m}x" for m in exit_mults])
                    
                    sens_col1, sens_col2 = st.columns(2)
                    with sens_col1:
                        st.markdown("##### IRR: Entry vs Exit Multiple")
                        st.dataframe(df_ee.style.map(color_irr).format("{:.1%}", na_rep="-"), use_container_width=True)
                    with sens_col2:
                        st.markdown("##### IRR: Leverage vs Exit Multiple")
                        st.dataframe(df_le.style.map(color_irr).format("{:.1%}", na_rep="-"), use_container_width=True)
                        
        except Exception as e:
            st.error(f"An error occurred: {str(e)}")
else:
    # Blank slate message
    st.markdown(, unsafe_allow_html=True)
