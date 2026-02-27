"""
Screener Router — SimFin bulk data, toate companiile US

═══════════════════════════════════════════════════════════════
UNITATI SIMFIN (verificate din notebook + analiza matematica):
  - Revenue, Net Income, Equity, Assets etc. = MILIOANE USD
  - Shares (Basic) = UNITATI REALE (ex: 7,440,000,000 pentru MSFT)
  - Price (shareprices latest) = DOLARI per actiune

COLOANE SIMFIN VERIFICATE EMPIRIC (din CSV real):
  Income:  Revenue, Net Income, Gross Profit, Operating Income (Loss),
           Interest Expense Net, Shares (Basic)
           *** NO EPS COLUMNS → calculam NI/Shares ***
  Balance: Total Equity, Total Assets, Total Liabilities,
           Total Current Assets,      ← NU "Current Assets"!
           Total Current Liabilities, ← NU "Current Liabilities"!
           Long Term Debt, Short Term Debt, Cash & Cash Equivalents
  Prices:  Close, Adj. Close, Dividend, Shares Outstanding
           *** NO 52W High/Low → vine din Finnhub ***

FORMULE CORECTE (verificate cu date reale MSFT/AAPL/NVDA):
  shares_M   = Shares_raw / 1_000_000
  market_cap = Price * Shares_raw
  EPS_TTM    = NI_M / shares_M
  PE         = Price / EPS_TTM
  PB         = Price / (Equity_M / shares_M)
  ROE        = NI_M / Equity_M  (M se anuleaza)

FILTRU SHARES OUTLIERS:
  MAX_SHARES_RAW = 50B → elimina SPAC-uri cu shares gresite
  MAX_MARKET_CAP = 15T → sanity check
═══════════════════════════════════════════════════════════════
"""

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Header
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy.dialects.postgresql import insert as pg_insert
import httpx
import asyncio
import os, time, math, json, logging
from typing import Optional
from datetime import datetime, timezone

import models, auth
from database import get_db, SessionLocal

import simfin as sf
import pandas as pd
import numpy as np

router = APIRouter(prefix="/screener", tags=["Screener"])
logger = logging.getLogger(__name__)

FINNHUB_KEY  = os.getenv("FINNHUB_API_KEY", "")
FINNHUB_BASE = "https://finnhub.io/api/v1"

_refresh_running    = False
_refresh_started_at: Optional[float] = None

# ─── CONSTANTE ────────────────────────────────────────────────────────────────
MIN_MARKET_CAP  = 500_000_000
MIN_FISCAL_YEAR = 2015
MAX_SHARES_RAW  = 50_000_000_000  # 50B — elimina outlieri SPAC
MAX_MARKET_CAP  = 15_000_000_000_000  # 15T — sanity check

# Finnhub enrichment - DISABLED by default to avoid rate limits
# Set ENABLE_FINNHUB=1 in .env to enable (requires paid plan or very small universe)
TOP_N_FINNHUB = int(os.getenv("TOP_N_FINNHUB", "100"))
ENABLE_FINNHUB = os.getenv("ENABLE_FINNHUB", "").lower() in ("1", "true", "yes")

SP500_TICKERS = set([
    "MMM","AOS","ABT","ABBV","ACN","ADBE","AMD","AES","AFL","A","APD","ABNB","AKAM",
    "ALB","ARE","ALGN","ALLE","LNT","ALL","GOOGL","GOOG","MO","AMZN","AMCR","AEE",
    "AAL","AEP","AXP","AIG","AMT","AWK","AMP","AME","AMGN","APH","ADI","ANSS","AON",
    "APA","AAPL","AMAT","APTV","ACGL","ADM","ANET","AJG","AIZ","T","ATO","ADSK",
    "ADP","AZO","AVB","AVY","AXON","BKR","BALL","BAC","BK","BBWI","BAX","BDX","BBY",
    "BIO","BIIB","BLK","BX","BA","BSX","BMY","AVGO","BR","BRO","BLDR","BG","CDNS",
    "CPT","CPB","COF","CAH","KMX","CCL","CARR","CAT","CBOE","CBRE","CDW","CE","COR",
    "CNC","CF","CRL","SCHW","CHTR","CVX","CMG","CB","CHD","CI","CINF","CTAS","CSCO",
    "C","CFG","CLX","CME","CMS","KO","CTSH","CL","CMCSA","CAG","COP","ED","STZ",
    "CEG","COO","CPRT","GLW","CPAY","CTVA","COST","CTRA","CCI","CSX","CMI","CVS",
    "DHR","DRI","DVA","DE","DELL","DAL","DVN","DXCM","FANG","DLR","DFS","DG","DLTR",
    "D","DPZ","DOV","DOW","DHI","DTE","DUK","DD","EMN","ETN","EBAY","ECL","EIX","EW",
    "EA","ELV","LLY","EMR","ENPH","ETR","EOG","EPAM","EQT","EFX","EQIX","EQR","ESS",
    "EL","ETSY","EG","ES","EXC","EXPE","EXPD","EXR","XOM","FFIV","FDS","FICO","FAST",
    "FRT","FDX","FIS","FITB","FSLR","FE","FI","FMC","F","FTNT","FTV","FOXA","FOX",
    "BEN","FCX","GRMN","IT","GE","GEHC","GEV","GEN","GNRC","GD","GIS","GM","GPC",
    "GILD","GS","HAL","HIG","HAS","HCA","HSIC","HSY","HES","HPE","HLT","HOLX","HD",
    "HON","HRL","HST","HWM","HPQ","HUBB","HUM","HBAN","HII","IBM","IEX","IDXX","ITW",
    "INCY","IR","PODD","INTC","ICE","IFF","IP","IPG","INTU","ISRG","IVZ","INVH","IQV",
    "IRM","JKHY","J","JBL","K","KVUE","KDP","KEY","KEYS","KMB","KIM","KMI","KLAC",
    "KHC","KR","LHX","LH","LRCX","LW","LVS","LDOS","LEN","LIN","LYV","LKQ","LMT",
    "L","LOW","LULU","LYB","MTB","MRO","MPC","MKTX","MAR","MMC","MLM","MAS","MA",
    "MTCH","MKC","MCD","MCK","MDT","MRK","META","MET","MTD","MGM","MCHP","MU","MSFT",
    "MAA","MRNA","MHK","MOH","TAP","MDLZ","MPWR","MNST","MCO","MS","MOS","MSI","MSCI",
    "NDAQ","NTAP","NFLX","NEM","NWSA","NWS","NEE","NKE","NI","NDSN","NSC","NTRS",
    "NOC","NCLH","NRG","NUE","NVDA","NVR","NXPI","ORLY","OXY","ODFL","OMC","ON",
    "OKE","ORCL","OTIS","PCAR","PKG","PLTR","PANW","PARA","PH","PAYX","PAYC","PYPL",
    "PNR","PEP","PFE","PCG","PM","PSX","PNW","PNC","POOL","PPG","PPL","PFG","PG",
    "PGR","PLD","PRU","PEG","PTC","PSA","PHM","PWR","QCOM","DGX","RL","RJF","RTX",
    "O","REG","REGN","RF","RSG","RMD","ROK","ROL","ROP","ROST","RCL","SPGI","CRM",
    "SBAC","SLB","STX","SRE","NOW","SHW","SPG","SWKS","SJM","SNA","SOLV","SO","LUV",
    "SWK","SBUX","STT","STLD","STE","SYK","SYF","SNPS","SYY","TMUS","TROW","TTWO",
    "TPR","TRGP","TGT","TEL","TDY","TFX","TER","TSLA","TMO","TJX","TSCO","TT","TDG",
    "TRV","TRMB","TFC","TYL","TSN","USB","UBER","UDR","ULTA","UNP","UAL","UPS","URI",
    "UNH","UHS","VLO","VTR","VRSN","VRSK","VZ","VTRS","VLTO","V","VST","VFC","VICI",
    "VRTX","VIAV","VMC","WRB","GWW","WAB","WBA","WMT","DIS","WBD","WM","WAT","WEC",
    "WELL","WST","WDC","WHR","WRK","WY","WYNN","XEL","XYL","YUM","ZBRA","ZBH","ZTS",
])

SECTOR_NORMALIZE = {
    "Communication Services": "Communication Services",
    "Consumer Discretionary": "Consumer Cyclical",
    "Consumer Staples":       "Consumer Defensive",
    "Energy":                 "Energy",
    "Financials":             "Financials",
    "Financial Services":     "Financials",
    "Health Care":            "Healthcare",
    "Healthcare":             "Healthcare",
    "Industrials":            "Industrials",
    "Information Technology": "Technology",
    "Technology":             "Technology",
    "Materials":              "Basic Materials",
    "Real Estate":            "Real Estate",
    "Utilities":              "Utilities",
}


# ─── HELPERS ──────────────────────────────────────────────────────────────────
def fv(v) -> Optional[float]:
    if v is None: return None
    try:
        f = float(v)
        return None if (math.isnan(f) or math.isinf(f)) else f
    except: return None


def sv(v, lo, hi) -> Optional[float]:
    f = fv(v)
    if f is None: return None
    return round(f, 6) if lo <= f <= hi else None


def ratio(a, b, lo, hi) -> Optional[float]:
    fa, fb = fv(a), fv(b)
    if fa is None or fb is None or fb == 0: return None
    return sv(fa / fb, lo, hi)


# ─── SIMFIN SETUP ─────────────────────────────────────────────────────────────
def _setup_simfin():
    key = os.getenv("SIMFIN_API_KEY", "")
    if not key: raise ValueError("SIMFIN_API_KEY not set")
    sf.set_api_key(key)
    sf.set_data_dir("/tmp/simfin_data")
    os.makedirs("/tmp/simfin_data", exist_ok=True)


# ─── CSV CACHE ────────────────────────────────────────────────────────────────
CSV_CACHE_DIR = "/tmp/simfin_csv_cache"
CSV_CACHE_FILE = os.path.join(CSV_CACHE_DIR, "screener_data.csv")
os.makedirs(CSV_CACHE_DIR, exist_ok=True)

def _save_to_csv(rows: list):
    """Save computed metrics to CSV for fast reload."""
    if not rows:
        return
    import pandas as pd
    df = pd.DataFrame(rows)
    df.to_csv(CSV_CACHE_FILE, index=False)
    print(f"[SCREENER] Saved {len(rows)} rows to {CSV_CACHE_FILE}", flush=True)

def _load_from_csv() -> list:
    """Load metrics from CSV if available."""
    import pandas as pd
    if not os.path.exists(CSV_CACHE_FILE):
        return None
    try:
        df = pd.read_csv(CSV_CACHE_FILE)
        # Convert NaN to None
        df = df.where(pd.notna(df), None)
        rows = df.to_dict('records')
        print(f"[SCREENER] Loaded {len(rows)} rows from CSV cache", flush=True)
        return rows
    except Exception as e:
        print(f"[SCREENER] Failed to load CSV: {e}", flush=True)
        return None


# ─── LOAD DATA ────────────────────────────────────────────────────────────────
def _load_all_simfin_data() -> dict:
    _setup_simfin()
    RD = 1

    print("[SCREENER] Loading companies + industries...", flush=True)
    companies  = sf.load_companies(market='us').reset_index()
    industries = sf.load_industries().reset_index()
    companies  = companies.merge(industries, on='IndustryId', how='left')
    print(f"[SCREENER] Companies: {len(companies)}", flush=True)

    print("[SCREENER] Loading income quarterly...", flush=True)
    income = sf.load_income(variant='quarterly', market='us', refresh_days=RD).reset_index()

    print("[SCREENER] Loading balance quarterly...", flush=True)
    balance = sf.load_balance(variant='quarterly', market='us', refresh_days=RD).reset_index()

    print("[SCREENER] Loading cashflow quarterly...", flush=True)
    cashflow = sf.load_cashflow(variant='quarterly', market='us', refresh_days=RD).reset_index()

    print("[SCREENER] Loading shareprices latest...", flush=True)
    prices = sf.load_shareprices(variant='latest', market='us', refresh_days=RD).reset_index()
    
    # SKIP daily prices - they take too long to load and cause timeouts
    # 52-week high/low will come from a different source or be skipped
    print("[SCREENER] Skipping daily prices (too slow) - 52W data will use fallback", flush=True)
    prices_daily = None

    # Log exact coloanele disponibile
    print(f"[SF_COLS] income:   {sorted(income.columns.tolist())}", flush=True)
    print(f"[SF_COLS] balance:  {sorted(balance.columns.tolist())}", flush=True)
    print(f"[SF_COLS] cashflow: {sorted(cashflow.columns.tolist())}", flush=True)
    print(f"[SF_COLS] prices:   {sorted(prices.columns.tolist())}", flush=True)

    return dict(companies=companies, income=income,
                balance=balance, cashflow=cashflow, prices=prices, prices_daily=prices_daily)


# ─── COMPUTE METRICS ──────────────────────────────────────────────────────────
def _compute_screener_metrics(data: dict) -> list:
    companies = data["companies"]
    income    = data["income"]
    balance   = data["balance"]
    cashflow  = data["cashflow"]
    prices    = data["prices"]

    # ── Universe ──────────────────────────────────────────────────────────────
    name_col   = next((c for c in ["Company Name", "Name"] if c in companies.columns), None)
    sector_col = "Sector" if "Sector" in companies.columns else None

    cinfo = companies[["Ticker"]].copy()
    if name_col:   cinfo["_name"]   = companies[name_col]
    if sector_col: cinfo["_sector"] = companies[sector_col]
    valid_tickers = set(cinfo["Ticker"].dropna().unique())

    # ── Prep: filter + period key ─────────────────────────────────────────────
    QUARTERS = ['Q1','Q2','Q3','Q4']
    QMAP     = {'Q1':1,'Q2':2,'Q3':3,'Q4':4}

    def prep(df, want_cols, name="df"):
        base = ['Ticker','Fiscal Year','Fiscal Period']
        available = [c for c in want_cols if c in df.columns]
        missing = [c for c in want_cols if c not in df.columns]
        if missing:
            print(f"[PREP_{name}] Missing columns: {missing}", flush=True)
        keep = base + available
        out  = df[keep].copy()
        out  = out[out['Ticker'].isin(valid_tickers)]
        out  = out[out['Fiscal Period'].isin(QUARTERS)]
        out  = out[out['Fiscal Year'] >= MIN_FISCAL_YEAR]
        out['qn'] = out['Fiscal Period'].map(QMAP)
        out['PK'] = out['Fiscal Year'] * 10 + out['qn']
        print(f"[PREP_{name}] Input: {len(df)} rows, Output: {len(out)} rows, Columns: {available}", flush=True)
        return out.drop(columns=['qn'])

    inc = prep(income, [
        'Revenue', 'Net Income', 'Gross Profit',
        'Operating Income (Loss)', 'EBIT',
        'Interest Expense, Net',
        'Shares (Basic)', 'Shares (Diluted)',
    ], "income")

    # Coloane corecte verificate din CSV real SimFin
    # Expand search to include alternate column names
    bal_cols = ['Total Equity', 'Total Assets', 'Total Liabilities',
                'Total Current Assets', 'Current Assets',
                'Total Current Liabilities', 'Current Liabilities',
                'Long Term Debt', 'Short Term Debt',
                'Cash & Cash Equivalents', 'Cash, Cash Equivalents & Short Term Investments',
                'Shares (Basic)', 'Shares (Diluted)']
    bal = prep(balance, bal_cols, "balance")

    cf = prep(cashflow, [
        'Net Cash from Operating Activities',
        'Change in Fixed Assets & Intangibles',
        'Dividends Paid', 'Common Dividends',
    ], "cashflow")

    # ── Merge ─────────────────────────────────────────────────────────────────
    MK = ['Ticker','Fiscal Year','Fiscal Period','PK']

    # FIX: Use left join to keep all income data even if balance data is missing
    # This ensures we have price and shares for all companies
    bal_rename = {c: f'b_{c}' for c in bal.columns if c not in MK and c in inc.columns}
    bal = bal.rename(columns=bal_rename)
    
    print(f"[MERGE] Income rows: {len(inc)}, Balance rows: {len(bal)}", flush=True)
    print(f"[MERGE] Balance rename mapping: {bal_rename}", flush=True)

    df = inc.merge(bal, on=MK, how='left')  # Changed from 'inner' to 'left'
    print(f"[MERGE] After income+balance merge: {len(df)} rows, {df['Ticker'].nunique()} tickers", flush=True)
    
    cf_extra = [c for c in cf.columns if c not in MK + list(df.columns)]
    df = df.merge(cf[MK + cf_extra], on=MK, how='left')
    print(f"[MERGE] After adding cashflow: {len(df)} rows", flush=True)
    
    df = df.sort_values(['Ticker','PK']).reset_index(drop=True)

    print(f"[SCREENER] Merged: {len(df):,} rows, {df['Ticker'].nunique():,} tickers", flush=True)

    # ── Identifica coloanele dupa merge ───────────────────────────────────────
    def first_col(candidates, search_df=None):
        src = search_df if search_df is not None else df
        for c in candidates:
            if c in src.columns: return c
        return None
    
    # Print all columns to debug
    print(f"[SCREENER] Available columns after merge: {sorted(df.columns.tolist())}", flush=True)

    shares_col = first_col(['Shares (Basic)', 'Shares (Diluted)',
                             'b_Shares (Basic)', 'b_Shares (Diluted)'])
    # FIX: Try original names first (columns not renamed if not in income)
    equity_col = first_col(['Total Equity', 'b_Total Equity'])
    
    # Check equity data availability (AFTER defining equity_col)
    if equity_col and equity_col in df.columns:
        equity_count = df[equity_col].notna().sum()
        print(f"[SCREENER] Equity column '{equity_col}' has data for {equity_count}/{len(df)} rows", flush=True)
    else:
        print(f"[SCREENER] WARNING: Equity column not found! Looking for alternatives...", flush=True)
        # Find any column that might be equity
        equity_candidates = [c for c in df.columns if 'quity' in c.lower()]
        print(f"[SCREENER] Columns containing 'quity': {equity_candidates}", flush=True)
    assets_col = first_col(['Total Assets', 'b_Total Assets'])
    liab_col   = first_col(['Total Liabilities', 'b_Total Liabilities'])
    # Expand current assets/liabilities to include both naming variants
    cur_a_col  = first_col(['Total Current Assets', 'Current Assets',
                            'b_Total Current Assets', 'b_Current Assets'])
    cur_l_col  = first_col(['Total Current Liabilities', 'Current Liabilities',
                            'b_Total Current Liabilities', 'b_Current Liabilities'])
    lt_debt_col = first_col(['Long Term Debt',            'b_Long Term Debt'])
    st_debt_col = first_col(['Short Term Debt',           'b_Short Term Debt'])
    cash_col   = first_col(['Cash & Cash Equivalents',    'b_Cash & Cash Equivalents',
                            'Cash, Cash Equivalents & Short Term Investments',
                            'b_Cash, Cash Equivalents & Short Term Investments'])
    # EBIT/Operating Income - try multiple variants
    ebit_col   = first_col(['Operating Income (Loss)', 'EBIT', 'Operating Income', 
                            'Operating Profit', 'Income from Operations'])
    # Interest Expense - try multiple variants
    int_col    = first_col(['Interest Expense, Net', 'Interest Expense', 
                            'Interest Income/Expense, Net', 'Net Interest Expense'])

    print(f"[SCREENER] Cols: shares={shares_col} equity={equity_col} "
          f"cur_a={cur_a_col} cur_l={cur_l_col} cash={cash_col} lt_debt={lt_debt_col} "
          f"ebit={ebit_col} int={int_col}", flush=True)

    # Price col cauta in prices.columns
    price_col = first_col(['Adj. Close', 'Close', 'Last Closing Price'], search_df=prices)
    div_col = 'Dividend' if 'Dividend' in prices.columns else None

    if not price_col:
        raise ValueError(f"Nu gasesc coloana pret in prices: {list(prices.columns)}")
    print(f"[SCREENER] price_col={price_col} div_col={div_col}", flush=True)

    # ── TTM sums ──────────────────────────────────────────────────────────────
    TTM_FLOW = [
        'Revenue', 'Net Income', 'Gross Profit',
        'Net Cash from Operating Activities',
        'Change in Fixed Assets & Intangibles',
        'Dividends Paid', 'Common Dividends',
    ]
    for col in TTM_FLOW:
        if col in df.columns:
            df[f'ttm_{col}'] = (
                df.groupby('Ticker')[col]
                  .transform(lambda x: x.rolling(4, min_periods=4).sum())
            )

    # FCF
    ocf = df.get('ttm_Net Cash from Operating Activities', pd.Series(dtype=float))
    cap = df.get('ttm_Change in Fixed Assets & Intangibles', pd.Series(dtype=float))
    df['ttm_FCF'] = ocf.fillna(0) + cap.fillna(0)

    # EBITDA TTM (aproximativ: EBIT + Interest Expense sau Operating Income + Interest)
    # FIX: Use transform for proper alignment and add depreciation proxy
    if ebit_col:
        # TTM EBIT
        df['ttm_EBIT_calc'] = df.groupby('Ticker')[ebit_col].transform(
            lambda x: x.rolling(4, min_periods=4).sum()
        )
        
        # TTM Interest Expense (for adding back to get EBITDA)
        if int_col:
            df['ttm_Int_calc'] = df.groupby('Ticker')[int_col].transform(
                lambda x: x.rolling(4, min_periods=4).sum()
            ).fillna(0).abs()
        else:
            df['ttm_Int_calc'] = 0
        
        # EBITDA ≈ EBIT + Interest (approximation for Depreciation & Amortization)
        # This works because: EBIT = Operating Income - Interest
        # And we're adding Interest back to approximate EBITDA
        df['ttm_EBITDA_calc'] = df['ttm_EBIT_calc'] + df['ttm_Int_calc']
        
        ebitda_count = df['ttm_EBITDA_calc'].notna().sum()
        print(f"[SCREENER] EBITDA TTM calculated: {ebitda_count} rows with data", flush=True)
    else:
        print("[SCREENER] WARNING: No EBIT column found, EBITDA will be None", flush=True)

    # EPS TTM calculat din NI/Shares
    if shares_col and 'Net Income' in df.columns:
        sh = df[shares_col].replace(0, np.nan)
        ni = df['Net Income']

        # Validate shares are in reasonable range
        # If shares > 50B, they might be already in millions or there's a data error
        sh_fixed = sh.copy()
        high_shares = sh > 50_000_000_000  # 50B
        if high_shares.any():
            # Try to fix by dividing by 1M (might be reported in actual units)
            sh_fixed = np.where(high_shares, sh / 1_000_000, sh)

        # EPS = Net Income (millions) / Shares (millions) = $ per share
        # shares_M = shares_raw / 1e6, so EPS = NI_M / shares_M = NI_M / (shares_raw/1e6)
        # But we need to be careful about units
        
        # Approach: calculate both ways and pick the reasonable one
        # If NI is in millions and shares are actual, then EPS = NI * 1e6 / shares
        # If NI is in millions and shares are in millions, then EPS = NI / shares
        
        eps_per_share = ni * 1_000_000 / sh_fixed  # NI_M * 1M = NI_raw; / shares_raw
        
        # Sanity check: EPS should typically be between -1000 and +1000
        # If outside this range, try alternative calculation
        insane_eps = (eps_per_share.abs() > 1000) | (eps_per_share.abs() < 0.0001)
        if insane_eps.any():
            # Alternative: maybe shares are already in millions
            eps_alt = ni / sh_fixed
            use_alt = insane_eps & (eps_alt.abs() <= 1000) & (eps_alt.abs() > 0.0001)
            eps_per_share = np.where(use_alt, eps_alt, eps_per_share)

        df['_eps_q'] = eps_per_share

        df['ttm_EPS_calc'] = (
            df.groupby('Ticker')['_eps_q']
              .transform(lambda x: x.rolling(4, min_periods=4).sum())
        )

        print(f"[SCREENER] EPS TTM calculated (sample: {df['ttm_EPS_calc'].dropna().head(3).tolist()})", flush=True)

    # ── Growth rates ──────────────────────────────────────────────────────────
    if 'ttm_Revenue' in df.columns:
        r4  = df.groupby('Ticker')['ttm_Revenue'].shift(4)
        r12 = df.groupby('Ticker')['ttm_Revenue'].shift(12)
        df['rev_g1'] = np.where(r4  > 0, df['ttm_Revenue'] / r4  - 1, np.nan)
        df['rev_g3'] = np.where(
            (r12 > 0) & (df['ttm_Revenue'] > 0),
            (df['ttm_Revenue'] / r12) ** (1/3) - 1, np.nan
        )

    if 'ttm_EPS_calc' in df.columns:
        e4  = df.groupby('Ticker')['ttm_EPS_calc'].shift(4)
        e20 = df.groupby('Ticker')['ttm_EPS_calc'].shift(20)
        # EPS growth 1 year ( YoY )
        df['eps_g1'] = np.where(
            (e4.abs() > 0.001) & df['ttm_EPS_calc'].notna(),
            df['ttm_EPS_calc'] / e4.abs() - 1,
            np.nan
        )
        # EPS growth 5 year (annualized)
        df['eps_g5'] = np.where(
            (e20.abs() > 0.001) & (df['ttm_EPS_calc'] > 0),
            (df['ttm_EPS_calc'] / e20.abs()) ** (1/5) - 1,
            np.nan
        )
        eps_growth_count = df['eps_g1'].notna().sum()
        print(f"[SCREENER] EPS growth calculated: {eps_growth_count} rows with data", flush=True)

    # ── Latest snapshot ───────────────────────────────────────────────────────
    # Check equity availability before groupby
    if equity_col and equity_col in df.columns:
        tickers_with_equity = df[df[equity_col].notna()]['Ticker'].nunique()
        print(f"[SCREENER] Tickers with equity data: {tickers_with_equity}/{df['Ticker'].nunique()}", flush=True)
    
    latest = df.groupby('Ticker').last().reset_index()
    print(f"[SCREENER] Snapshot: {len(latest)} tickers", flush=True)

    # ── Merge prices ──────────────────────────────────────────────────────────
    px = prices.copy()
    if 'Date' in px.columns: px = px.sort_values('Date')
    px_last = px.groupby('Ticker').last().reset_index()
    keep_px = ['Ticker', price_col] + ([div_col] if div_col else [])
    latest  = latest.merge(px_last[keep_px], on='Ticker', how='left')
    latest  = latest.merge(cinfo, on='Ticker', how='left')
    
    # ── Calculate 52-week high/low from daily prices (SimFin) ─────────────────
    week52_data = {}
    if prices_daily is not None and len(prices_daily) > 0:
        print("[SCREENER] Computing 52-week high/low from daily prices...", flush=True)
        # Filter to last 252 trading days (~1 year)
        if 'Date' in prices_daily.columns:
            prices_daily['Date'] = pd.to_datetime(prices_daily['Date'])
            last_date = prices_daily['Date'].max()
            one_year_ago = last_date - pd.Timedelta(days=365)
            recent = prices_daily[prices_daily['Date'] >= one_year_ago]
        else:
            recent = prices_daily
        
        # Use Adj. Close or Close
        price_col_daily = 'Adj. Close' if 'Adj. Close' in recent.columns else 'Close'
        if price_col_daily in recent.columns:
            for ticker in recent['Ticker'].unique():
                ticker_data = recent[recent['Ticker'] == ticker][price_col_daily]
                if len(ticker_data) > 50:  # Need sufficient data
                    week52_data[ticker] = {
                        'high': float(ticker_data.max()),
                        'low': float(ticker_data.min())
                    }
            print(f"[SCREENER] Computed 52W data for {len(week52_data)} tickers", flush=True)

    # ── Build rows ────────────────────────────────────────────────────────────
    rows    = []
    skipped = {'no_price': 0, 'no_shares': 0, 'shares_outlier': 0,
               'quality': 0, 'mktcap': 0, 'mktcap_insane': 0}

    for _, row in latest.iterrows():
        ticker = row.get('Ticker')
        if not isinstance(ticker, str) or not ticker.strip():
            continue

        name    = str(row.get('_name')   or ticker)
        if name in ('nan', 'None', ''): name = ticker
        sec_raw = str(row.get('_sector') or 'Unknown')
        sector  = SECTOR_NORMALIZE.get(sec_raw, sec_raw) \
                  if sec_raw not in ('nan', 'None') else 'Unknown'

        # Price
        price = sv(row.get(price_col), 0.01, 1_000_000)
        if not price:
            skipped['no_price'] += 1
            continue

        # Shares raw - cu validare multi-nivel
        shares_raw_v = fv(row.get(shares_col) if shares_col else None)
        if not shares_raw_v or shares_raw_v <= 0:
            skipped['no_shares'] += 1
            continue
        
        # Normalizare shares - detectie automata scalare gresita
        original_shares = shares_raw_v
        
        # Detectam daca shares sunt deja in milioane sau in unitati reale
        # Apple are ~15B shares = 15,000,000,000 (unitati reale)
        # Daca vedem 15,000 (adica 15K), probabil e deja in milioane
        # Daca vedem 15,000,000,000, e in unitati reale
        
        # Test: calculam market cap si verificam daca e rezonabil
        # Daca shares < 1M, probabil e deja in milioane
        if shares_raw_v < 1_000_000:
            # Shares par a fi deja in milioane, convertim la unitati reale
            shares_raw_v = shares_raw_v * 1_000_000
        
        # Daca shares e absurd de mare (>50B), posibil e deja in alta unitate
        if shares_raw_v > MAX_SHARES_RAW:
            # Incercam sa impartim la 1M (poate e in unitati de milioane gresit raportat)
            if shares_raw_v > 1_000_000_000_000:  # Peste 1 trilion
                shares_raw_v = shares_raw_v / 1_000_000
            
            # Daca inca e prea mare, sari peste
            if shares_raw_v > MAX_MARKET_CAP / price:  # Max shares based on price and max mktcap
                skipped['shares_outlier'] += 1
                print(f"[SKIP_SHARES] {ticker}: original={original_shares:,.0f}, "
                      f"normalized={shares_raw_v:,.0f} (still too high)", flush=True)
                continue

        mktcap   = price * shares_raw_v
        shares_M = shares_raw_v / 1_000_000
        
        # Validate shares_M is reasonable
        if shares_M <= 0 or shares_M > 50_000:  # Max 50B shares (no company has more)
            skipped['shares_outlier'] += 1
            print(f"[SKIP_SHARES_M] {ticker}: shares_M={shares_M:.2f} out of range", flush=True)
            continue

        # Sanity check market cap - mai strict
        # Nici o companie reala nu are >$10T market cap
        if mktcap > MAX_MARKET_CAP or mktcap > 10_000_000_000_000:
            skipped['mktcap_insane'] += 1
            print(f"[SKIP_MKTCAP] {ticker}: mktcap=${mktcap/1e12:.2f}T "
                  f"(shares={shares_raw_v:,.0f}, price=${price})", flush=True)
            continue
        
        # Additional sanity: check if mktcap is suspiciously high for the ticker
        # SPACs and small companies shouldn't have >$100B market cap
        if mktcap > 100_000_000_000:  # $100B
            # Check if it's a known mega-cap (top 20)
            known_megacaps = {'AAPL', 'MSFT', 'GOOGL', 'GOOG', 'AMZN', 'NVDA', 'TSLA', 'META', 
                             'BRK.B', 'BRK-A', 'UNH', 'JPM', 'V', 'JNJ', 'WMT', 'XOM', 'MA', 
                             'PG', 'HD', 'CVX', 'LLY', 'ABBV', 'MRK', 'PEP', 'KO', 'BAC', 
                             'AVGO', 'PFE', 'TMO', 'COST', 'DIS', 'CSCO', 'ABT', 'ADBE', 
                             'WFC', 'ACN', 'VZ', 'CRM', 'TXN', 'DHR', 'PM', 'NEE', 'RTX',
                             'LIN', 'NKE', 'BMY', 'QCOM', 'UPS', 'T', 'LOW', 'SBUX'}
            if ticker not in known_megacaps:
                print(f"[WARN_LARGE_CAP] {ticker}: mktcap=${mktcap/1e9:.1f}B - unusual, keeping but flagged", flush=True)

        # Fundamentals (milioane USD)
        ni_M     = fv(row.get('ttm_Net Income'))
        rev_M    = fv(row.get('ttm_Revenue'))
        gp_M     = fv(row.get('ttm_Gross Profit'))
        
        # Debug: Check what's in the row for equity
        if ticker in ['AAPL', 'MSFT', 'AMZN', 'RADI', 'AMCIU']:  # Sample debug for top tickers and problematic ones
            print(f"[DEBUG_ROW] {ticker}: equity_col={equity_col}, row has it={equity_col in row.index if equity_col else False}", flush=True)
            if equity_col and equity_col in row.index:
                raw_val = row[equity_col]
                print(f"[DEBUG_ROW] {ticker}: raw equity value={raw_val}, type={type(raw_val)}", flush=True)
            # Also show available columns that contain 'equity'
            equity_cols_in_row = [c for c in row.index if 'quity' in c.lower()]
            print(f"[DEBUG_ROW] {ticker}: columns containing 'quity': {equity_cols_in_row}", flush=True)
        
        equity_M = fv(row.get(equity_col) if equity_col else None)
        assets_M = fv(row.get(assets_col) if assets_col else None)
        liab_M   = fv(row.get(liab_col)   if liab_col   else None)
        cur_a_M  = fv(row.get(cur_a_col)  if cur_a_col  else None)
        cur_l_M  = fv(row.get(cur_l_col)  if cur_l_col  else None)
        # Use TTM EBIT if available, otherwise fall back to latest quarter
        ebit_M   = fv(row.get('ttm_EBIT_calc')) if 'ttm_EBIT_calc' in row else fv(row.get(ebit_col) if ebit_col else None)
        int_M    = fv(row.get('ttm_Int_calc')) if 'ttm_Int_calc' in row else fv(row.get(int_col) if int_col else None)
        lt_debt_M = fv(row.get(lt_debt_col) if lt_debt_col else None)
        st_debt_M = fv(row.get(st_debt_col) if st_debt_col else None)
        cash_M   = fv(row.get(cash_col)   if cash_col   else None)
        ebitda_M = fv(row.get('ttm_EBITDA_calc'))

        # Quality filter
        if not rev_M or rev_M <= 0:       skipped['quality'] += 1; continue
        if not equity_M or equity_M <= 0: skipped['quality'] += 1; continue
        if mktcap < MIN_MARKET_CAP:       skipped['mktcap']  += 1; continue

        # EPS TTM — cu fallback robust
        eps_ttm = fv(row.get('ttm_EPS_calc'))
        if eps_ttm is None or abs(eps_ttm) > 1000:
            if ni_M is not None and shares_raw_v > 0:
                eps_candidate = ni_M / shares_M  # shares_M = shares_raw_v / 1e6
                if abs(eps_candidate) <= 1000:
                    eps_ttm = eps_candidate
                else:
                    eps_ttm = ni_M / shares_raw_v

        # Per-share calculations
        # Book Value Per Share = Total Equity / Shares Outstanding
        # Equity is in millions, shares_M is in millions → result is $ per share
        
        # Debug: verificam valorile inainte de calcul
        if equity_M is not None:
            print(f"[DEBUG_PS_PRE] {ticker}: equity_M={equity_M}, shares_M={shares_M}", flush=True)
        
        # Folosim functii simple, fara bounds checking agresiv pentru per-share
        def safe_div(a, b):
            if a is None or b is None:
                return None
            try:
                fa, fb = float(a), float(b)
                if math.isnan(fa) or math.isnan(fb) or math.isinf(fa) or math.isinf(fb):
                    return None
                if fb == 0:
                    return None
                return fa / fb
            except:
                return None
        
        book_ps = safe_div(equity_M, shares_M)
        rev_ps  = safe_div(rev_M,    shares_M)
        
        # Clamp la valori rezonabile
        if book_ps is not None:
            book_ps = max(-1e6, min(1e6, book_ps))
        if rev_ps is not None:
            rev_ps = max(0, min(1e6, rev_ps))
        
        # Debug pentru P/B si P/S problematice
        if book_ps is None and equity_M is not None:
            print(f"[DEBUG_PB_FAIL] {ticker}: equity_M={equity_M}, shares_M={shares_M}, shares_raw={shares_raw_v}", flush=True)
        if rev_ps is None and rev_M is not None:
            print(f"[DEBUG_PS_FAIL] {ticker}: rev_M={rev_M}, shares_M={shares_M}", flush=True)

        # Valuation
        pe  = ratio(price, eps_ttm, -500, 5000) if eps_ttm else None
        pb  = ratio(price, book_ps, -100, 1000) if book_ps else None
        ps  = ratio(price, rev_ps,     0, 1000) if rev_ps  else None

        # EV/EBITDA
        ev_ebitda = None
        if ebitda_M and ebitda_M > 0:
            # Enterprise Value = Market Cap + Total Debt - Cash
            # Note: ebitda_M is in millions, mktcap is in dollars
            total_debt_M = (lt_debt_M or 0) + (st_debt_M or 0)  # in millions
            cash_M_val = cash_M or 0  # in millions
            # EV in dollars = mktcap + debt_dollars - cash_dollars
            ev = mktcap + (total_debt_M * 1_000_000) - (cash_M_val * 1_000_000)
            # EBITDA in dollars = ebitda_M * 1_000_000
            ev_ebitda_val = ev / (ebitda_M * 1_000_000)
            ev_ebitda = sv(ev_ebitda_val, -100, 1000)

        # PEG
        peg = None
        eps_g1_raw = fv(row.get('eps_g1'))
        if pe and eps_g1_raw:
            g_pct = eps_g1_raw * 100
            if g_pct > 0: peg = sv(pe / g_pct, -50, 200)

        # Graham IV
        g_growth = 0.05
        g_raw = fv(row.get('rev_g1'))
        if g_raw is not None:
            g_growth = max(-0.5, min(g_raw, 1.0))

        graham_iv = graham_up = None
        if eps_ttm and price:
            ef = fv(eps_ttm)
            if ef and ef > 0:
                giv = ef * (8.5 + 2 * g_growth * 100)
                if giv > 0:
                    graham_iv = sv(giv, 0, 1e6)
                    graham_up = sv((giv - price) / price * 100, -100, 5000)

        # Profitability
        roe     = ratio(ni_M,   equity_M, -5,  5)
        roa     = ratio(ni_M,   assets_M, -2,  2)
        gross_m = ratio(gp_M,   rev_M,    -1,  1)
        net_m   = ratio(ni_M,   rev_M,    -2,  1)
        # EBITDA Margin = EBITDA / Revenue
        ebit_m  = ratio(ebitda_M, rev_M, -2, 1) if ebitda_M else None

        def pct100(v): return round(v * 100, 4) if v is not None else None
        roe, roa, gross_m, net_m, ebit_m = (
            pct100(roe), pct100(roa), pct100(gross_m),
            pct100(net_m), pct100(ebit_m)
        )

        # ROIC = EBIT / Invested Capital
        # Invested Capital = Equity + Total Debt - Cash
        roic = None
        if ebit_M and equity_M and equity_M > 0:
            total_debt_M = (lt_debt_M or 0) + (st_debt_M or 0)
            invested_cap = equity_M + total_debt_M
            if cash_M:
                invested_cap = invested_cap - cash_M
            if invested_cap > 0:
                roic_val = (ebit_M / invested_cap) * 100
                roic = sv(roic_val, -100, 100)

        # Interest coverage = EBIT / Interest Expense
        int_cov = None
        if ebit_M is not None and int_M and int_M != 0:
            # Interest expense is often negative in financial statements
            ie = abs(int_M)
            if ie > 0: 
                int_cov = sv(ebit_M / ie, -1000, 1000)

        # Current ratio
        cur_ratio = None
        if cur_a_M is not None and cur_l_M is not None and cur_l_M > 0:
            cur_ratio = sv(cur_a_M / cur_l_M, 0, 100)

        # Debt/equity
        debt_eq = ratio(liab_M, equity_M, -100, 1000) if (liab_M and equity_M) else None

        # Growth %
        def pct(key, lo, hi):
            v = fv(row.get(key))
            return sv(v * 100, lo, hi) if v is not None else None

        rev_g  = pct('rev_g1', -100, 1000)
        eps_g1 = pct('eps_g1', -500, 2000)
        eps_g5 = pct('eps_g5', -100, 2000)

        # Dividend yield
        div_yield = None
        if price and shares_M > 0:
            div_M = None
            for dcol in ['ttm_Dividends Paid', 'ttm_Common Dividends']:
                v = fv(row.get(dcol))
                if v is not None:
                    div_M = abs(v)  # Poate fi negativ in cashflow
                    break
            if div_M is not None and div_M > 0:
                div_ps    = div_M / shares_M
                div_yield = sv(div_ps / price * 100, 0, 50)

        # Get 52-week data from SimFin daily prices (if available)
        w52h = None
        w52l = None
        pct_high = None
        pct_low = None
        if ticker in week52_data:
            w52h = week52_data[ticker]['high']
            w52l = week52_data[ticker]['low']
            if price and w52h and w52h > 0:
                pct_high = round((price / w52h - 1) * 100, 2)
            if price and w52l and w52l > 0:
                pct_low = round((price / w52l - 1) * 100, 2)
        
        rows.append({
            "ticker":         ticker,
            "name":           name,
            "sector":         sector,
            "price":          sv(price,  0.01, 1_000_000),
            "market_cap":     sv(mktcap, 0,    1e15),
            "pe":             sv(pe,     -500, 5000),
            "pb":             sv(pb,     -100, 1000),
            "ps":             sv(ps,        0, 1000),
            "peg":            sv(peg,     -50,  200),
            "ev_ebitda":      sv(ev_ebitda, -100, 1000),
            "eps":            sv(eps_ttm, -1e5, 1e5),
            "rev_growth":     rev_g,
            "eps_growth1":    eps_g1,
            "eps_growth5":    eps_g5,
            "roe":            roe,
            "roa":            roa,
            "roic":           roic,
            "gross_margin":   gross_m,
            "net_margin":     net_m,
            "ebitda_margin":  ebit_m,
            "div_yield":      div_yield,
            "debt_equity":    debt_eq,
            "current_ratio":  cur_ratio,
            "interest_cover": int_cov,
            "beta":           None,    # only from Finnhub (optional)
            "week52_high":    w52h,
            "week52_low":     w52l,
            "pct_from_high":  pct_high,
            "pct_from_low":   pct_low,
            "graham_iv":      graham_iv,
            "graham_upside":  graham_up,
        })

    total = len(rows)
    print(f"[SCREENER] Built {total} rows | skipped={skipped}", flush=True)
    
    # Report metric coverage
    if total > 0:
        metric_coverage = {}
        for r in rows:
            for k, v in r.items():
                if v is not None:
                    metric_coverage[k] = metric_coverage.get(k, 0) + 1
        
        print("[SCREENER] Metric coverage (% with data):", flush=True)
        key_metrics = ['pe', 'pb', 'ps', 'ev_ebitda', 'peg', 'roic', 
                       'interest_cover', 'current_ratio', 
                       'eps_growth1', 'eps_growth5', 'ebitda_margin']
        for m in key_metrics:
            count = metric_coverage.get(m, 0)
            pct = count / total * 100
            print(f"  {m}: {count}/{total} ({pct:.1f}%)", flush=True)

    # Sanity check top 10
    top10 = sorted(rows, key=lambda r: r['market_cap'] or 0, reverse=True)[:10]
    for r in top10:
        mc = r['market_cap'] or 0
        mc_str = (f"${mc/1e12:.2f}T" if mc >= 1e12 else
                  f"${mc/1e9:.1f}B"  if mc >= 1e9  else f"${mc/1e6:.0f}M")
        print(f"[TOP] {r['ticker']:<6} mktcap={mc_str:>10} "
              f"pe={str(r['pe']):<8} pb={str(r['pb']):<7} ps={str(r['ps']):<7}"
              f"eps={r['eps']} roe={r['roe']} ev_ebitda={r['ev_ebitda']}", flush=True)

    return rows


# ─── UPSERT ───────────────────────────────────────────────────────────────────
def upsert_screener_rows(db: Session, rows: list):
    if not rows: return
    stmt = pg_insert(models.ScreenerData).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=['ticker'],
        set_={c.name: c for c in stmt.excluded if c.name not in ('id', 'ticker')},
    )
    db.execute(stmt)
    db.commit()


# ─── FINNHUB ENRICHMENT (beta + 52W High/Low + div yield) ────────────────────
_fh_sem  = asyncio.Semaphore(5)
_fh_last = 0.0


async def _fh_get_metrics(client: httpx.AsyncClient, ticker: str) -> dict:
    global _fh_last
    async with _fh_sem:
        wait = 0.15 - (time.monotonic() - _fh_last)
        if wait > 0: await asyncio.sleep(wait)
        _fh_last = time.monotonic()
        try:
            r = await client.get(
                f"{FINNHUB_BASE}/stock/metric",
                params={"symbol": ticker, "metric": "all", "token": FINNHUB_KEY},
                timeout=8,
            )
            if r.status_code == 200:
                m = r.json().get("metric", {})
                return {
                    "beta":  m.get("beta"),
                    "w52h":  m.get("52WeekHigh"),
                    "w52l":  m.get("52WeekLow"),
                    "divy":  m.get("currentDividendYieldTTM"),
                }
        except: pass
    return {}


async def _enrich_with_finnhub(rows: list) -> list:
    """Enriches top N rows with beta + 52W High/Low + dividend yield from Finnhub.
    DISABLED by default - only enable if you have paid Finnhub or small universe."""
    
    if not ENABLE_FINNHUB:
        print(f"[SCREENER] Finnhub enrichment SKIPPED (set ENABLE_FINNHUB=1 to enable)", flush=True)
        return rows
    
    if not FINNHUB_KEY:
        print(f"[SCREENER] Finnhub enrichment SKIPPED (no FINNHUB_API_KEY)", flush=True)
        return rows
    
    # Sortam dupa market cap si luam top N
    sorted_indices = sorted(
        range(len(rows)), 
        key=lambda i: rows[i].get('market_cap') or 0, 
        reverse=True
    )[:TOP_N_FINNHUB]
    
    tickers_to_enrich = [rows[i]["ticker"] for i in sorted_indices]
    print(f"[SCREENER] Finnhub enrichment: top {len(tickers_to_enrich)} companies...", flush=True)

    async with httpx.AsyncClient(timeout=10) as client:
        results = await asyncio.gather(
            *[_fh_get_metrics(client, t) for t in tickers_to_enrich],
            return_exceptions=True,
        )

    enriched = 0
    for idx, res in zip(sorted_indices, results):
        if not isinstance(res, dict): continue
        row   = rows[idx]
        price = row.get("price")

        beta = fv(res.get("beta"))
        if beta is not None: row["beta"] = round(beta, 4)

        w52h = fv(res.get("w52h"))
        w52l = fv(res.get("w52l"))

        if w52h and w52h > 0:
            row["week52_high"] = round(w52h, 2)
            if price: row["pct_from_high"] = round((price / w52h - 1) * 100, 2)

        if w52l and w52l > 0:
            row["week52_low"] = round(w52l, 2)
            if price: row["pct_from_low"]  = round((price / w52l - 1) * 100, 2)

        # Div yield din Finnhub suprascriere (mai fiabil)
        divy = fv(res.get("divy"))
        if divy and divy > 0: row["div_yield"] = round(divy * 100, 4)  # Finnhub returneaza 0.015 pentru 1.5%

        enriched += 1

    print(f"[SCREENER] Finnhub enriched: {enriched}/{len(tickers_to_enrich)}", flush=True)
    return rows


# ─── BACKGROUND REFRESH ───────────────────────────────────────────────────────
async def do_refresh(use_cache=False):
    global _refresh_running, _refresh_started_at
    _refresh_running    = True
    _refresh_started_at = time.time()
    t0 = time.time()
    el = lambda: f"{time.time()-t0:.0f}s"

    print(f"[SCREENER] START {datetime.now(timezone.utc).isoformat()} | use_cache={use_cache}", flush=True)
    try:
        # Try to load from CSV cache first
        if use_cache:
            rows = _load_from_csv()
            if rows:
                print(f"[SCREENER] Loaded from CSV cache: {len(rows)} rows | {el()}", flush=True)
                # Still need to save to DB
                db = SessionLocal()
                try:
                    saved = 0
                    for i in range(0, len(rows), 200):
                        upsert_screener_rows(db, rows[i:i + 200])
                        saved += len(rows[i:i + 200])
                    print(f"[SCREENER] SAVED {saved} rows from cache | {el()}", flush=True)
                finally:
                    db.close()
                return

        loop = asyncio.get_event_loop()

        data = await loop.run_in_executor(None, _load_all_simfin_data)
        print(f"[SCREENER] Download OK | {el()}", flush=True)

        rows = await loop.run_in_executor(None, lambda: _compute_screener_metrics(data))
        print(f"[SCREENER] Metrics: {len(rows)} | {el()}", flush=True)

        rows = await _enrich_with_finnhub(rows)
        print(f"[SCREENER] Finnhub done | {el()}", flush=True)
        
        # Save to CSV for fast reload
        await loop.run_in_executor(None, lambda: _save_to_csv(rows))

        db = SessionLocal()
        try:
            saved = 0
            for i in range(0, len(rows), 200):
                upsert_screener_rows(db, rows[i:i + 200])
                saved += len(rows[i:i + 200])
            print(f"[SCREENER] SAVED {saved} rows | {el()}", flush=True)
        finally:
            db.close()

    except Exception as e:
        logger.error(f"Refresh error: {e}", exc_info=True)
        print(f"[SCREENER] ERROR: {type(e).__name__}: {e}", flush=True)
    finally:
        _refresh_running    = False
        _refresh_started_at = None


# ─── OPTIONAL AUTH ────────────────────────────────────────────────────────────
from fastapi.security import OAuth2PasswordBearer
from typing import Optional

oauth2_scheme_optional = OAuth2PasswordBearer(tokenUrl="auth/login", auto_error=False)

def get_optional_user(
    token: Optional[str] = Depends(oauth2_scheme_optional),
    db: Session = Depends(get_db)
) -> Optional[models.User]:
    """Get current user if logged in, otherwise return None (public access)."""
    if not token:
        return None
    try:
        return auth.get_current_user(token, db)
    except:
        return None


# ─── API ENDPOINTS ────────────────────────────────────────────────────────────
@router.get("/stocks")
def get_screener_stocks(
    db: Session = Depends(get_db),
    background_tasks: BackgroundTasks = None,
    current_user: Optional[models.User] = Depends(get_optional_user),
):
    count  = db.query(models.ScreenerData).count()
    latest = db.query(models.ScreenerData.updated_at).order_by(
        models.ScreenerData.updated_at.desc()
    ).first()

    age_hours = 999
    if latest and latest[0]:
        age_hours = (datetime.now(timezone.utc) -
                     latest[0].replace(tzinfo=timezone.utc)).total_seconds() / 3600

    is_stale       = age_hours > 24
    should_refresh = (count == 0 or is_stale) and not _refresh_running

    if count == 0 and should_refresh and background_tasks:
        background_tasks.add_task(do_refresh)
        return {"stocks": [], "count": 0, "cached": False, "refreshing": True,
                "message": "DB goală. Refresh pornit automat."}

    if should_refresh and background_tasks:
        background_tasks.add_task(do_refresh)

    db_rows = db.query(models.ScreenerData).order_by(
        models.ScreenerData.market_cap.desc().nullslast()
    ).all()

    stocks = [{
        "ticker": r.ticker, "name": r.name, "sector": r.sector,
        "price": r.price, "market_cap": r.market_cap,
        "pe": r.pe, "pb": r.pb, "ps": r.ps, "peg": r.peg,
        "ev_ebitda": r.ev_ebitda, "eps": r.eps,
        "eps_growth1": r.eps_growth1, "eps_growth5": r.eps_growth5,
        "rev_growth": r.rev_growth, "roe": r.roe, "roa": r.roa, "roic": r.roic,
        "gross_margin": r.gross_margin, "net_margin": r.net_margin,
        "ebitda_margin": r.ebitda_margin, "div_yield": r.div_yield,
        "debt_equity": r.debt_equity, "current_ratio": r.current_ratio,
        "interest_cover": r.interest_cover, "beta": r.beta,
        "week52_high": r.week52_high, "week52_low": r.week52_low,
        "pct_from_high": r.pct_from_high, "pct_from_low": r.pct_from_low,
        "graham_iv": r.graham_iv, "graham_upside": r.graham_upside,
    } for r in db_rows]

    return {
        "stocks": stocks, "count": len(stocks),
        "cached": True, "refreshing": _refresh_running, "is_stale": is_stale,
        "updated_at": latest[0].isoformat() if latest and latest[0] else None,
    }


@router.get("/prices-live")
async def get_live_prices(
    tickers: str,
    current_user: Optional[models.User] = Depends(get_optional_user),
):
    ticker_list = [t.strip().upper() for t in tickers.split(",") if t.strip()][:50]
    prices = {}
    async with httpx.AsyncClient(timeout=10) as client:
        results = await asyncio.gather(*[
            client.get(f"{FINNHUB_BASE}/quote",
                       params={"symbol": t, "token": FINNHUB_KEY})
            for t in ticker_list
        ], return_exceptions=True)
    for ticker, res in zip(ticker_list, results):
        if isinstance(res, Exception): continue
        if res.status_code == 200:
            d = res.json()
            c, pc = d.get("c"), d.get("pc")
            if c and c > 0:
                prices[ticker] = {
                    "price":      round(c, 2),
                    "change_pct": round((c - pc) / pc * 100, 2) if pc and pc > 0 else None,
                    "prev_close": round(pc, 2) if pc else None,
                }
    return {"prices": prices, "count": len(prices)}


@router.post("/refresh")
async def trigger_refresh(
    background_tasks: BackgroundTasks,
    current_user: Optional[models.User] = Depends(get_optional_user),
):
    # Allow refresh for admin or if no user (public refresh)
    # In production, you might want to restrict this
    global _refresh_running
    if _refresh_running:
        el = round(time.time() - (_refresh_started_at or time.time()))
        return {"status": "already_running", "elapsed_seconds": el}
    background_tasks.add_task(do_refresh)
    return {"status": "started"}


@router.get("/refresh/ping")
def refresh_ping():
    db_count = 0
    try:
        db = SessionLocal()
        db_count = db.query(models.ScreenerData).count()
        db.close()
    except Exception as e:
        return {"error": str(e), "running": _refresh_running}
    return {
        "running": _refresh_running,
        "elapsed_seconds": round(time.time() - _refresh_started_at)
                           if _refresh_running and _refresh_started_at else None,
        "companies_in_db": db_count,
        "status": "syncing" if _refresh_running else ("ready" if db_count > 0 else "empty"),
    }


@router.get("/refresh/status")
def refresh_status(current_user: Optional[models.User] = Depends(get_optional_user)):
    db_count = 0; latest_updated = None
    try:
        db = SessionLocal()
        db_count = db.query(models.ScreenerData).count()
        latest = db.query(models.ScreenerData.updated_at).order_by(
            models.ScreenerData.updated_at.desc()
        ).first()
        if latest and latest[0]: latest_updated = latest[0].isoformat()
        db.close()
    except: pass
    return {
        "running": _refresh_running,
        "elapsed_seconds": round(time.time() - _refresh_started_at)
                           if _refresh_running and _refresh_started_at else None,
        "companies_in_db": db_count,
        "last_updated": latest_updated,
        "status_message": "Sincronizare..." if _refresh_running else
                          (f"{db_count} companii" if db_count > 0 else "DB goală"),
    }


@router.get("/sectors")
def get_sectors(
    db: Session = Depends(get_db),
    current_user: Optional[models.User] = Depends(get_optional_user),
):
    db_rows = db.query(models.ScreenerData.sector).distinct().all()
    sectors = sorted(set(r[0] for r in db_rows
                         if r[0] and r[0] not in ('Unknown', 'None', '')))
    return {"sectors": sectors}


@router.post("/refresh/cron")
async def cron_refresh(
    background_tasks: BackgroundTasks,
    x_cron_secret: str = Header(default="", alias="X-Cron-Secret"),
    current_user: Optional[models.User] = Depends(get_optional_user),
):
    expected = os.getenv("SCREENER_CRON_SECRET", "")
    if not expected or x_cron_secret != expected:
        raise HTTPException(status_code=401, detail="Invalid cron secret")
    global _refresh_running
    if _refresh_running: return {"status": "already_running"}
    background_tasks.add_task(do_refresh)
    return {"status": "started", "triggered_by": "cron"}


@router.post("/refresh/from-cache")
async def refresh_from_cache(
    background_tasks: BackgroundTasks,
    current_user: Optional[models.User] = Depends(get_optional_user),
):
    """Refresh from CSV cache instead of downloading from SimFin."""
    global _refresh_running
    if _refresh_running:
        return {"status": "already_running"}
    if not os.path.exists(CSV_CACHE_FILE):
        raise HTTPException(status_code=404, detail="No CSV cache found. Run full refresh first.")
    background_tasks.add_task(do_refresh, use_cache=True)
    return {"status": "started_from_cache"}


@router.get("/export/csv")
def export_csv(
    current_user: Optional[models.User] = Depends(get_optional_user),
):
    """Download screener data as CSV."""
    if os.path.exists(CSV_CACHE_FILE):
        from fastapi.responses import FileResponse
        return FileResponse(
            CSV_CACHE_FILE,
            media_type="text/csv",
            filename="screener_data.csv"
        )
    raise HTTPException(status_code=404, detail="No CSV export available")


# ─── SAVED SCREENERS CRUD ─────────────────────────────────────────────────────
class ScreenerSaveRequest(BaseModel):
    name: str
    filters: dict
    columns: list


@router.get("/saved")
def get_saved_screeners(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    rows = db.query(models.SavedScreener).filter(
        models.SavedScreener.user_id == current_user.id
    ).order_by(models.SavedScreener.created_at.desc()).all()
    return [{"id": s.id, "name": s.name,
             "filters": json.loads(s.filters) if s.filters else {},
             "columns": json.loads(s.columns) if s.columns else [],
             "created_at": s.created_at.isoformat() if s.created_at else None}
            for s in rows]


@router.post("/saved")
def save_screener(
    payload: ScreenerSaveRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    s = models.SavedScreener(
        user_id=current_user.id, name=payload.name,
        filters=json.dumps(payload.filters), columns=json.dumps(payload.columns),
    )
    db.add(s); db.commit(); db.refresh(s)
    return {"id": s.id, "name": s.name}


@router.delete("/saved/{screener_id}")
def delete_screener(
    screener_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    s = db.query(models.SavedScreener).filter(
        models.SavedScreener.id == screener_id,
        models.SavedScreener.user_id == current_user.id,
    ).first()
    if not s: raise HTTPException(status_code=404, detail="Screener negăsit")
    db.delete(s); db.commit()
    return {"deleted": True}