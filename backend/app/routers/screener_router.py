"""
Screener Router — SimFin bulk data, S&P 500 only for reliability

SimFin Units:
  - Revenue, Net Income, Equity, Assets = MILLIONS USD
  - Shares (Basic) = ACTUAL UNITS (e.g., 7,440,000,000 for MSFT)
  - Price = DOLLARS per share

Formulas:
  shares_M   = Shares_raw / 1,000,000
  market_cap = Price * Shares_raw
  EPS_TTM    = NI_M / shares_M  (NI in millions, shares_M in millions)
  Book PS    = Equity_M / shares_M
  P/B        = Price / Book_PS
  P/S        = Price / (Revenue_M / shares_M)
  ROE        = NI_M / Equity_M * 100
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

# ─── CONSTANTS ────────────────────────────────────────────────────────────────
MIN_MARKET_CAP  = 100_000_000   # Lowered to $100M to include more S&P 500
MIN_FISCAL_YEAR = 2015
MAX_SHARES_RAW  = 50_000_000_000  # 50B
MAX_MARKET_CAP  = 5_000_000_000_000  # 5T max sanity check

# Finnhub enrichment - DISABLED by default
ENABLE_FINNHUB = os.getenv("ENABLE_FINNHUB", "").lower() in ("1", "true", "yes")
TOP_N_FINNHUB = int(os.getenv("TOP_N_FINNHUB", "100"))

# S&P 500 tickers only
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
    """Filter value - convert to float or None"""
    if v is None: return None
    try:
        f = float(v)
        return None if (math.isnan(f) or math.isinf(f)) else f
    except: return None


def sv(v, lo, hi) -> Optional[float]:
    """Sanitize value - bounds check"""
    f = fv(v)
    if f is None: return None
    return round(f, 6) if lo <= f <= hi else None


def safe_div(a, b) -> Optional[float]:
    """Safe division without bounds checking"""
    fa, fb = fv(a), fv(b)
    if fa is None or fb is None or fb == 0: return None
    return fa / fb


# ─── CSV CACHE ────────────────────────────────────────────────────────────────
CSV_CACHE_DIR = "/tmp/simfin_csv_cache"
CSV_CACHE_FILE = os.path.join(CSV_CACHE_DIR, "screener_data.csv")
os.makedirs(CSV_CACHE_DIR, exist_ok=True)

def _save_to_csv(rows: list):
    if not rows: return
    pd.DataFrame(rows).to_csv(CSV_CACHE_FILE, index=False)
    print(f"[SCREENER] Saved {len(rows)} rows to CSV", flush=True)

def _load_from_csv() -> list:
    if not os.path.exists(CSV_CACHE_FILE): return None
    try:
        df = pd.read_csv(CSV_CACHE_FILE)
        df = df.where(pd.notna(df), None)
        return df.to_dict('records')
    except: return None


# ─── LOAD DATA ────────────────────────────────────────────────────────────────
def _load_all_simfin_data() -> dict:
    key = os.getenv("SIMFIN_API_KEY", "")
    if not key: raise ValueError("SIMFIN_API_KEY not set")
    sf.set_api_key(key)
    sf.set_data_dir("/tmp/simfin_data")
    os.makedirs("/tmp/simfin_data", exist_ok=True)
    
    RD = 1

    print(f"[SCREENER] Loading SimFin data for {len(SP500_TICKERS)} S&P 500 stocks...", flush=True)
    
    companies = sf.load_companies(market='us').reset_index()
    # Filter to S&P 500 only
    companies = companies[companies['Ticker'].isin(SP500_TICKERS)]
    print(f"[SCREENER] S&P 500 companies found: {len(companies)}", flush=True)

    industries = sf.load_industries().reset_index()
    companies = companies.merge(industries, on='IndustryId', how='left')

    income = sf.load_income(variant='quarterly', market='us', refresh_days=RD).reset_index()
    income = income[income['Ticker'].isin(SP500_TICKERS)]
    
    balance = sf.load_balance(variant='quarterly', market='us', refresh_days=RD).reset_index()
    balance = balance[balance['Ticker'].isin(SP500_TICKERS)]
    
    cashflow = sf.load_cashflow(variant='quarterly', market='us', refresh_days=RD).reset_index()
    cashflow = cashflow[cashflow['Ticker'].isin(SP500_TICKERS)]
    
    prices = sf.load_shareprices(variant='latest', market='us', refresh_days=RD).reset_index()
    prices = prices[prices['Ticker'].isin(SP500_TICKERS)]

    print(f"[SCREENER] Data loaded: income={len(income)}, balance={len(balance)}, prices={len(prices)}", flush=True)

    return dict(companies=companies, income=income, balance=balance, 
                cashflow=cashflow, prices=prices)


# ─── COMPUTE METRICS ──────────────────────────────────────────────────────────
def _compute_screener_metrics(data: dict) -> list:
    companies = data["companies"]
    income    = data["income"]
    balance   = data["balance"]
    cashflow  = data["cashflow"]
    prices    = data["prices"]

    # Company info
    name_col = next((c for c in ["Company Name", "Name"] if c in companies.columns), None)
    sector_col = "Sector" if "Sector" in companies.columns else None

    cinfo = companies[["Ticker"]].copy()
    if name_col:   cinfo["_name"]   = companies[name_col]
    if sector_col: cinfo["_sector"] = companies[sector_col]

    # Prep data
    QUARTERS = ['Q1','Q2','Q3','Q4']
    QMAP = {'Q1':1,'Q2':2,'Q3':3,'Q4':4}

    def prep(df, want_cols):
        base = ['Ticker','Fiscal Year','Fiscal Period']
        available = [c for c in want_cols if c in df.columns]
        keep = base + available
        out = df[keep].copy()
        out = out[out['Fiscal Period'].isin(QUARTERS)]
        out = out[out['Fiscal Year'] >= MIN_FISCAL_YEAR]
        out['qn'] = out['Fiscal Period'].map(QMAP)
        out['PK'] = out['Fiscal Year'] * 10 + out['qn']
        return out.drop(columns=['qn']), available

    inc, inc_cols = prep(income, [
        'Revenue', 'Net Income', 'Gross Profit',
        'Operating Income (Loss)', 'Interest Expense, Net',
        'Shares (Basic)', 'Shares (Diluted)',
    ])
    
    bal, bal_cols = prep(balance, [
        'Total Equity', 'Total Assets', 'Total Liabilities',
        'Total Current Assets', 'Total Current Liabilities',
        'Long Term Debt', 'Short Term Debt',
        'Cash, Cash Equivalents & Short Term Investments',
        'Shares (Basic)', 'Shares (Diluted)'
    ])
    
    cf, cf_cols = prep(cashflow, [
        'Net Cash from Operating Activities',
        'Change in Fixed Assets & Intangibles', 'Dividends Paid'
    ])

    print(f"[SCREENER] Income cols: {inc_cols}", flush=True)
    print(f"[SCREENER] Balance cols: {bal_cols}", flush=True)

    # Merge
    MK = ['Ticker','Fiscal Year','Fiscal Period','PK']
    
    # Rename overlapping columns in balance
    bal_rename = {c: f'b_{c}' for c in bal.columns if c not in MK and c in inc.columns}
    bal = bal.rename(columns=bal_rename)
    
    df = inc.merge(bal, on=MK, how='outer')  # Outer join to keep all data
    cf_extra = [c for c in cf.columns if c not in MK + list(df.columns)]
    df = df.merge(cf[MK + cf_extra], on=MK, how='left')
    df = df.sort_values(['Ticker','PK']).reset_index(drop=True)

    print(f"[SCREENER] Merged: {len(df)} rows, {df['Ticker'].nunique()} tickers", flush=True)

    # Identify columns
    print(f"[SCREENER] All columns in merged df: {list(df.columns)}", flush=True)
    
    def first_col(candidates):
        for c in candidates:
            if c in df.columns: 
                print(f"[SCREENER] Found column: {c}", flush=True)
                return c
        print(f"[SCREENER] None of {candidates} found", flush=True)
        return None

    shares_col = first_col(['Shares (Basic)', 'Shares (Diluted)', 'b_Shares (Basic)', 'b_Shares (Diluted)'])
    equity_col = first_col(['Total Equity', 'b_Total Equity'])
    assets_col = first_col(['Total Assets', 'b_Total Assets'])
    cur_a_col  = first_col(['Total Current Assets', 'b_Total Current Assets'])
    cur_l_col  = first_col(['Total Current Liabilities', 'b_Total Current Liabilities'])
    lt_debt_col = first_col(['Long Term Debt', 'b_Long Term Debt'])
    st_debt_col = first_col(['Short Term Debt', 'b_Short Term Debt'])
    cash_col = first_col(['Cash, Cash Equivalents & Short Term Investments', 
                          'b_Cash, Cash Equivalents & Short Term Investments'])
    ebit_col = first_col(['Operating Income (Loss)'])
    int_col = first_col(['Interest Expense, Net'])

    price_col = first_col(['Adj. Close', 'Close'])
    print(f"[SCREENER] Selected columns: shares={shares_col}, equity={equity_col}, price={price_col}", flush=True)

    # TTM Calculations
    flow_cols = ['Revenue', 'Net Income', 'Gross Profit', 
                 'Net Cash from Operating Activities',
                 'Change in Fixed Assets & Intangibles', 'Dividends Paid']
    for col in flow_cols:
        if col in df.columns:
            df[f'ttm_{col}'] = df.groupby('Ticker')[col].transform(lambda x: x.rolling(4, min_periods=4).sum())

    # EBITDA TTM
    if ebit_col:
        df['ttm_EBIT'] = df.groupby('Ticker')[ebit_col].transform(lambda x: x.rolling(4, min_periods=4).sum())
        if int_col:
            int_ttm = df.groupby('Ticker')[int_col].transform(lambda x: x.rolling(4, min_periods=4).sum()).fillna(0).abs()
        else:
            int_ttm = 0
        df['ttm_EBITDA'] = df['ttm_EBIT'] + int_ttm

    # EPS TTM
    if shares_col and 'Net Income' in df.columns:
        sh = df[shares_col].replace(0, np.nan)
        df['eps_q'] = df['Net Income'] * 1_000_000 / sh  # NI_M * 1M / shares
        df['ttm_EPS'] = df.groupby('Ticker')['eps_q'].transform(lambda x: x.rolling(4, min_periods=4).sum())

    # Growth rates
    if 'ttm_Revenue' in df.columns:
        r4 = df.groupby('Ticker')['ttm_Revenue'].shift(4)
        df['rev_growth'] = np.where(r4 > 0, (df['ttm_Revenue'] / r4 - 1) * 100, np.nan)
    
    if 'ttm_EPS' in df.columns:
        e4 = df.groupby('Ticker')['ttm_EPS'].shift(4)
        df['eps_growth1'] = np.where(e4.abs() > 0.001, (df['ttm_EPS'] / e4.abs() - 1) * 100, np.nan)

    # Latest snapshot
    latest = df.groupby('Ticker').last().reset_index()
    
    # Merge prices
    px_last = prices.groupby('Ticker').last().reset_index()
    price_col_name = price_col if price_col else 'Close'
    latest = latest.merge(px_last[['Ticker', price_col_name]], on='Ticker', how='left')
    latest = latest.merge(cinfo, on='Ticker', how='left')

    print(f"[SCREENER] Building metrics for {len(latest)} tickers...", flush=True)

    rows = []
    skipped = {'no_price': 0, 'no_shares': 0, 'bad_data': 0}

    for _, row in latest.iterrows():
        ticker = row.get('Ticker')
        if not isinstance(ticker, str): continue

        name = str(row.get('_name') or ticker)
        sector = SECTOR_NORMALIZE.get(str(row.get('_sector')), str(row.get('_sector'))) if row.get('_sector') else 'Unknown'

        price = fv(row.get(price_col_name))
        if not price or price <= 0:
            skipped['no_price'] += 1
            continue

        # Shares
        shares_raw = fv(row.get(shares_col)) if shares_col else None
        if not shares_raw or shares_raw <= 0:
            skipped['no_shares'] += 1
            continue
        
        # Fix shares unit
        if shares_raw < 1_000_000:
            shares_raw = shares_raw * 1_000_000
        if shares_raw > MAX_SHARES_RAW:
            shares_raw = shares_raw / 1_000_000
            
        shares_M = shares_raw / 1_000_000
        mktcap = price * shares_raw

        if mktcap > MAX_MARKET_CAP or mktcap < MIN_MARKET_CAP:
            skipped['bad_data'] += 1
            continue

        # Fundamentals (millions USD)
        ni_M = fv(row.get('ttm_Net Income'))
        rev_M = fv(row.get('ttm_Revenue'))
        gp_M = fv(row.get('ttm_Gross Profit'))
        equity_M = fv(row.get(equity_col)) if equity_col else None
        assets_M = fv(row.get(assets_col)) if assets_col else None
        cur_a_M = fv(row.get(cur_a_col)) if cur_a_col else None
        cur_l_M = fv(row.get(cur_l_col)) if cur_l_col else None
        lt_debt_M = fv(row.get(lt_debt_col)) if lt_debt_col else None
        st_debt_M = fv(row.get(st_debt_col)) if st_debt_col else None
        cash_M = fv(row.get(cash_col)) if cash_col else None
        ebit_M = fv(row.get('ttm_EBIT'))
        ebitda_M = fv(row.get('ttm_EBITDA'))
        eps_ttm = fv(row.get('ttm_EPS'))

        # Per-share values
        book_ps = safe_div(equity_M, shares_M)  # Equity_M / shares_M = $/share
        rev_ps = safe_div(rev_M, shares_M)
        
        # DEBUG: Check P/B and P/S for sample tickers
        if ticker in ['AAPL', 'MSFT', 'AMZN', 'NVDA', 'GOOGL']:
            print(f"[DEBUG_PBS] {ticker}: price={price}, equity_M={equity_M}, shares_M={shares_M}, book_ps={book_ps}, rev_M={rev_M}, rev_ps={rev_ps}", flush=True)

        # Valuation ratios
        pe = sv(price / eps_ttm, -500, 5000) if eps_ttm else None
        pb_calc = price / book_ps if book_ps else None
        ps_calc = price / rev_ps if rev_ps else None
        pb = sv(pb_calc, -100, 1000)
        ps = sv(ps_calc, 0, 1000)
        
        if ticker in ['AAPL', 'MSFT', 'AMZN', 'NVDA', 'GOOGL']:
            print(f"[DEBUG_PBS] {ticker}: pb_calc={pb_calc}, pb={pb}, ps_calc={ps_calc}, ps={ps}", flush=True)

        # EV/EBITDA
        ev_ebitda = None
        if ebitda_M and ebitda_M > 0:
            total_debt_M = (lt_debt_M or 0) + (st_debt_M or 0)
            ev = mktcap + (total_debt_M * 1_000_000) - ((cash_M or 0) * 1_000_000)
            ev_ebitda = sv(ev / (ebitda_M * 1_000_000), -100, 1000)

        # Profitability (%)
        roe = sv((ni_M / equity_M) * 100, -500, 5000) if (ni_M and equity_M) else None
        roa = sv((ni_M / assets_M) * 100, -500, 5000) if (ni_M and assets_M) else None
        gross_margin = sv((gp_M / rev_M) * 100, -100, 100) if (gp_M and rev_M) else None
        net_margin = sv((ni_M / rev_M) * 100, -100, 100) if (ni_M and rev_M) else None

        # Financial health
        cur_ratio = sv(cur_a_M / cur_l_M, 0, 100) if (cur_a_M and cur_l_M and cur_l_M > 0) else None
        debt_equity = sv((lt_debt_M + st_debt_M) / equity_M, -100, 1000) if equity_M else None

        # Growth
        rev_g = fv(row.get('rev_growth'))
        eps_g1 = fv(row.get('eps_growth1'))

        # Dividend yield
        div_yield = None
        if price and shares_M > 0:
            div_M = fv(row.get('ttm_Dividends Paid'))
            if div_M and div_M > 0:
                div_ps = div_M / shares_M
                div_yield = sv((div_ps / price) * 100, 0, 50)

        rows.append({
            "ticker": ticker,
            "name": name,
            "sector": sector,
            "price": round(price, 2),
            "market_cap": mktcap,
            "pe": pe,
            "pb": pb,
            "ps": ps,
            "ev_ebitda": ev_ebitda,
            "eps": eps_ttm,
            "rev_growth": rev_g,
            "eps_growth1": eps_g1,
            "roe": roe,
            "roa": roa,
            "gross_margin": gross_margin,
            "net_margin": net_margin,
            "div_yield": div_yield,
            "debt_equity": debt_equity,
            "current_ratio": cur_ratio,
            "beta": None,
            "week52_high": None,
            "week52_low": None,
            "pct_from_high": None,
            "pct_from_low": None,
            "graham_iv": None,
            "graham_upside": None,
        })

    print(f"[SCREENER] Built {len(rows)} rows, skipped: {skipped}", flush=True)
    
    # Check P/B and P/S coverage
    pb_count = sum(1 for r in rows if r['pb'] is not None)
    ps_count = sum(1 for r in rows if r['ps'] is not None)
    pe_count = sum(1 for r in rows if r['pe'] is not None)
    print(f"[SCREENER] COVERAGE REPORT: PE={pe_count}/{len(rows)}, PB={pb_count}/{len(rows)}, PS={ps_count}/{len(rows)}", flush=True)
    
    # Show sample rows with their metrics
    for r in rows[:5]:
        print(f"[SCREENER] SAMPLE {r['ticker']}: price={r['price']}, PE={r['pe']}, PB={r['pb']}, PS={r['ps']}, mktcap={r['market_cap']/1e9:.1f}B", flush=True)
    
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

def clear_screener_data(db: Session):
    """Clear all screener data - use when switching to S&P 500 only"""
    db.query(models.ScreenerData).delete()
    db.commit()
    print("[SCREENER] Database cleared", flush=True)


# ─── FINNHUB ENRICHMENT ───────────────────────────────────────────────────────
_fh_sem = asyncio.Semaphore(5)
_fh_last = 0.0

async def _fh_get_metrics(client: httpx.AsyncClient, ticker: str) -> dict:
    global _fh_last
    async with _fh_sem:
        wait = 0.15 - (time.monotonic() - _fh_last)
        if wait > 0: await asyncio.sleep(wait)
        _fh_last = time.monotonic()
        try:
            r = await client.get(f"{FINNHUB_BASE}/stock/metric",
                params={"symbol": ticker, "metric": "all", "token": FINNHUB_KEY}, timeout=8)
            if r.status_code == 200:
                m = r.json().get("metric", {})
                return {"beta": m.get("beta"), "w52h": m.get("52WeekHigh"), "w52l": m.get("52WeekLow")}
        except: pass
    return {}

async def _enrich_with_finnhub(rows: list) -> list:
    if not ENABLE_FINNHUB or not FINNHUB_KEY:
        return rows
    
    sorted_indices = sorted(range(len(rows)), key=lambda i: rows[i].get('market_cap') or 0, reverse=True)[:TOP_N_FINNHUB]
    tickers = [rows[i]["ticker"] for i in sorted_indices]
    
    async with httpx.AsyncClient(timeout=10) as client:
        results = await asyncio.gather(*[_fh_get_metrics(client, t) for t in tickers], return_exceptions=True)

    for idx, res in zip(sorted_indices, results):
        if isinstance(res, dict):
            row = rows[idx]
            price = row.get("price")
            if res.get("beta"): row["beta"] = round(res["beta"], 4)
            if res.get("w52h") and price: 
                row["week52_high"] = round(res["w52h"], 2)
                row["pct_from_high"] = round((price / res["w52h"] - 1) * 100, 2)
            if res.get("w52l") and price:
                row["week52_low"] = round(res["w52l"], 2)
                row["pct_from_low"] = round((price / res["w52l"] - 1) * 100, 2)
    return rows


# ─── BACKGROUND REFRESH ───────────────────────────────────────────────────────
async def do_refresh(use_cache=False):
    global _refresh_running, _refresh_started_at
    _refresh_running = True
    _refresh_started_at = time.time()
    t0 = time.time()

    print(f"[SCREENER] START {datetime.now(timezone.utc).isoformat()}", flush=True)
    try:
        if use_cache:
            rows = _load_from_csv()
            if rows:
                db = SessionLocal()
                try:
                    for i in range(0, len(rows), 200):
                        upsert_screener_rows(db, rows[i:i + 200])
                finally:
                    db.close()
                return

        loop = asyncio.get_event_loop()
        data = await loop.run_in_executor(None, _load_all_simfin_data)
        rows = await loop.run_in_executor(None, lambda: _compute_screener_metrics(data))
        rows = await _enrich_with_finnhub(rows)
        await loop.run_in_executor(None, lambda: _save_to_csv(rows))

        db = SessionLocal()
        try:
            # Clear old data (non-S&P 500 stocks)
            clear_screener_data(db)
            # Insert new S&P 500 data
            for i in range(0, len(rows), 200):
                upsert_screener_rows(db, rows[i:i + 200])
            print(f"[SCREENER] Saved {len(rows)} S&P 500 rows", flush=True)
        finally:
            db.close()

    except Exception as e:
        logger.error(f"Refresh error: {e}", exc_info=True)
        print(f"[SCREENER] ERROR: {e}", flush=True)
    finally:
        _refresh_running = False
        _refresh_started_at = None


# ─── OPTIONAL AUTH ────────────────────────────────────────────────────────────
from fastapi.security import OAuth2PasswordBearer
oauth2_scheme_optional = OAuth2PasswordBearer(tokenUrl="auth/login", auto_error=False)

def get_optional_user(token: Optional[str] = Depends(oauth2_scheme_optional), db: Session = Depends(get_db)) -> Optional[models.User]:
    if not token: return None
    try: return auth.get_current_user(token, db)
    except: return None


# ─── API ENDPOINTS ────────────────────────────────────────────────────────────
@router.post("/clear")
def clear_all_screener_data(
    db: Session = Depends(get_db),
    current_user: Optional[models.User] = Depends(get_optional_user)
):
    """Clear all screener data - useful when switching from full universe to S&P 500"""
    clear_screener_data(db)
    return {"status": "cleared", "message": "All screener data cleared. Run refresh to reload."}


@router.get("/stocks")
def get_screener_stocks(db: Session = Depends(get_db), background_tasks: BackgroundTasks = None,
    current_user: Optional[models.User] = Depends(get_optional_user)):
    
    # Filter to S&P 500 only (in case old data is still in DB)
    count = db.query(models.ScreenerData).filter(models.ScreenerData.ticker.in_(SP500_TICKERS)).count()
    latest = db.query(models.ScreenerData.updated_at).order_by(models.ScreenerData.updated_at.desc()).first()

    age_hours = 999
    if latest and latest[0]:
        age_hours = (datetime.now(timezone.utc) - latest[0].replace(tzinfo=timezone.utc)).total_seconds() / 3600

    should_refresh = (count == 0 or age_hours > 24) and not _refresh_running

    if count == 0 and should_refresh and background_tasks:
        background_tasks.add_task(do_refresh)
        return {"stocks": [], "count": 0, "cached": False, "refreshing": True, "message": "Loading S&P 500 data..."}

    if should_refresh and background_tasks:
        background_tasks.add_task(do_refresh)

    # Only return S&P 500 stocks
    db_rows = db.query(models.ScreenerData).filter(
        models.ScreenerData.ticker.in_(SP500_TICKERS)
    ).order_by(models.ScreenerData.market_cap.desc().nullslast()).all()

    stocks = [{"ticker": r.ticker, "name": r.name, "sector": r.sector, "price": r.price,
               "market_cap": r.market_cap, "pe": r.pe, "pb": r.pb, "ps": r.ps, "peg": r.peg,
               "ev_ebitda": r.ev_ebitda, "eps": r.eps, "eps_growth1": r.eps_growth1,
               "eps_growth5": r.eps_growth5, "rev_growth": r.rev_growth, "roe": r.roe,
               "roa": r.roa, "roic": r.roic, "gross_margin": r.gross_margin,
               "net_margin": r.net_margin, "ebitda_margin": r.ebitda_margin,
               "div_yield": r.div_yield, "debt_equity": r.debt_equity,
               "current_ratio": r.current_ratio, "interest_cover": r.interest_cover,
               "beta": r.beta, "week52_high": r.week52_high, "week52_low": r.week52_low,
               "pct_from_high": r.pct_from_high, "pct_from_low": r.pct_from_low,
               "graham_iv": r.graham_iv, "graham_upside": r.graham_upside} for r in db_rows]

    return {"stocks": stocks, "count": len(stocks), "cached": True, "refreshing": _refresh_running,
            "updated_at": latest[0].isoformat() if latest and latest[0] else None}


@router.get("/prices-live")
async def get_live_prices(tickers: str, current_user: Optional[models.User] = Depends(get_optional_user)):
    ticker_list = [t.strip().upper() for t in tickers.split(",") if t.strip()][:50]
    prices = {}
    async with httpx.AsyncClient(timeout=10) as client:
        results = await asyncio.gather(*[client.get(f"{FINNHUB_BASE}/quote",
            params={"symbol": t, "token": FINNHUB_KEY}) for t in ticker_list], return_exceptions=True)
    for ticker, res in zip(ticker_list, results):
        if isinstance(res, Exception): continue
        if res.status_code == 200:
            d = res.json()
            c, pc = d.get("c"), d.get("pc")
            if c and c > 0:
                prices[ticker] = {"price": round(c, 2), "change_pct": round((c - pc) / pc * 100, 2) if pc else None}
    return {"prices": prices}


@router.post("/refresh")
async def trigger_refresh(background_tasks: BackgroundTasks, current_user: Optional[models.User] = Depends(get_optional_user)):
    if _refresh_running:
        return {"status": "already_running"}
    background_tasks.add_task(do_refresh)
    return {"status": "started"}


@router.get("/refresh/status")
def refresh_status(current_user: Optional[models.User] = Depends(get_optional_user)):
    db_count = 0
    try:
        db = SessionLocal()
        db_count = db.query(models.ScreenerData).count()
        db.close()
    except: pass
    return {"running": _refresh_running, "companies_in_db": db_count,
            "status": "syncing" if _refresh_running else ("ready" if db_count > 0 else "empty")}


@router.get("/sectors")
def get_sectors(db: Session = Depends(get_db), current_user: Optional[models.User] = Depends(get_optional_user)):
    db_rows = db.query(models.ScreenerData.sector).distinct().all()
    sectors = sorted(set(r[0] for r in db_rows if r[0] and r[0] not in ('Unknown', 'None', '')))
    return {"sectors": sectors}


# ─── SAVED SCREENERS CRUD ─────────────────────────────────────────────────────
class ScreenerSaveRequest(BaseModel):
    name: str
    filters: dict
    columns: list

@router.get("/saved")
def get_saved_screeners(db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    rows = db.query(models.SavedScreener).filter(models.SavedScreener.user_id == current_user.id).order_by(models.SavedScreener.created_at.desc()).all()
    return [{"id": s.id, "name": s.name, "filters": json.loads(s.filters) if s.filters else {},
             "columns": json.loads(s.columns) if s.columns else [],
             "created_at": s.created_at.isoformat() if s.created_at else None} for s in rows]

@router.post("/saved")
def save_screener(payload: ScreenerSaveRequest, db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    s = models.SavedScreener(user_id=current_user.id, name=payload.name,
                             filters=json.dumps(payload.filters), columns=json.dumps(payload.columns))
    db.add(s); db.commit(); db.refresh(s)
    return {"id": s.id, "name": s.name}

@router.delete("/saved/{screener_id}")
def delete_screener(screener_id: int, db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    s = db.query(models.SavedScreener).filter(models.SavedScreener.id == screener_id, models.SavedScreener.user_id == current_user.id).first()
    if not s: raise HTTPException(status_code=404, detail="Not found")
    db.delete(s); db.commit()
    return {"deleted": True}
