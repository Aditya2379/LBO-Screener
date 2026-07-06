import os
import re

replacements = {
    r'\bcompany_financials\b': 'cf',
    r'\bCompanyFinancials\b': 'CFin',
    r'\bentry_multiple\b': 'ent_m',
    r'\bexit_multiple\b': 'ext_m',
    r'\benterprise_value\b': 'ev',
    r'\btransaction_fees\b': 'txn_fees',
    r'\bcash_and_equivalents\b': 'cash',
    r'\bdepreciation_amortization\b': 'da',
    r'\bmandatory_amortization\b': 'amort',
    r'\bmandatory_amortization_rate\b': 'amort_rate',
    r'\binterest_expense\b': 'int_exp',
    r'\binterest_payment\b': 'int_pay',
    r'\btotal_debt\b': 't_debt',
    r'\btotal_assets\b': 't_assets',
    r'\btotal_equity\b': 't_equity',
    r'\bassumptions\b': 'asm',
    r'\bcapital_expenditure\b': 'capex',
    r'\boperating_cash_flow\b': 'ocf',
    r'\bfree_cash_flow\b': 'fcf',
    r'\bcash_sweep_pct\b': 'sweep_pct',
    r'\bholding_period\b': 'h_per',
    r'\bholding_period_years\b': 'h_per_yrs',
    r'\bcurrent_share_price\b': 'share_prc',
    r'\bshares_outstanding\b': 'shrs_out',
    r'\bmarket_cap\b': 'mcap',
    r'\brevenue_growth_rate\b': 'rev_g',
    r'\bebitda_growth_rate\b': 'ebitda_g',
    r'\bSourcesAndUses\b': 'SnU',
    r'\bCashFlowProjection\b': 'CFProj',
    r'\bReturnsAnalysis\b': 'RetAn',
    r'\bLBOResult\b': 'LBORes',
    r'\bDebtTranche\b': 'DTranche',
}

def remove_docstrings_and_comments(source):
    # Remove triple quoted strings
    source = re.sub(r'"""[\s\S]*?"""', '', source)
    source = re.sub(r"'''[\s\S]*?'''", '', source)
    
    # Remove lines that are mostly just comments (but keep some short ones maybe? No, let's just strip lines that start with # if they look AI like "---" or "====")
    source = re.sub(r'#[=*-]+.*', '#', source)
    
    lines = source.split('\n')
    out_lines = []
    for line in lines:
        if line.strip().startswith('#'):
            # If it's a short comment, maybe keep it, but if it's long, drop it
            if len(line.strip()) > 50:
                continue
        out_lines.append(line)
        
    return '\n'.join(out_lines)

def process_file(path):
    with open(path, 'r', encoding='utf-8') as f:
        code = f.read()
        
    code = remove_docstrings_and_comments(code)
    
    for pattern, repl in replacements.items():
        code = re.sub(pattern, repl, code)
        
    # Compress blank lines
    code = re.sub(r'\n\s*\n\s*\n', '\n\n', code)
    
    with open(path, 'w', encoding='utf-8') as f:
        f.write(code)

def main():
    targets = [
        'app.py',
        'main.py',
        'src/__init__.py',
        'src/data_fetcher.py',
        'src/lbo_model.py',
        'src/sensitivity.py',
        'src/display.py',
        'src/excel_report.py',
        'src/screener.py'
    ]
    for t in targets:
        if os.path.exists(t):
            print(f'Processing {t}...')
            process_file(t)

if __name__ == '__main__':
    main()
