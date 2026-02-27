"""
Screener Router — bazat EXACT pe logica din Notebook 01 + 02.

LECȚII CHEIE DIN NOTEBOOK:
─────────────────────────────────────────────────────────────
1. SimFin Shares (Basic) sunt în UNITĂȚI REALE (nu milioane, nu mii)
   Notebook: df['Market_Cap'] = df['Price'] * df['Shares (Basic)']
   → fără niciun multiplier, dă direct market cap în dollars

2. Price vine din yfinance în notebook, dar în screener vine din
   sf.load_shareprices(variant='latest') — ACELAȘI format, dollars reali

3. Revenue, Net Income, Total Equity — în SimFin sunt în MILIOANE USD
   Notebook: df['EPS_TTM'] = df['TTM_Net Income'] / df['Shares (Basic)']
   → Net Income (milioane) / Shares (unitati reale) = EPS extrem de mic??
   NU! Verificare: AAPL Net Income TTM ~$100,000M, Shares ~15,000,000,000
   100,000 / 15,000,000,000 = 0.0000066 → GREȘIT
   Deci Shares în SimFin trebuie să fie în MILIOANE ca și Revenue:
   100,000M / 15,000M = $6.67 EPS ✓ (real AAPL EPS ~$6.5)

4. CONCLUZIE FINALĂ (din notebook cell 5 + cell 6):
   - Shares (Basic) = MILIOANE de acțiuni
   - Revenue = MILIOANE USD
   - Market_Cap = Price * Shares_M * 1_000_000 (pentru a obține dollars)
   - FILTRU notebook: Market_Cap >= 1_000_000_000 ($1B)
   
   Dar notebook-ul scrie:
   df['Market_Cap'] = df['Price'] * df['Shares (Basic)']
   df = df[df['Market_Cap'] >= 1_000_000_000]
   
   Asta înseamnă că Price * Shares_M >= 1B
   Deci dacă Shares = 15,000 (milioane) și Price = 185:
   15,000 * 185 = 2,775,000 → comparat cu 1,000,000,000 → sub filtru!
   
   DECI: în notebook Market_Cap e stocat ca Price * Shares_Milioane
   și filtrul 1B e greșit (sau Shares sunt în mii, nu milioane):
   
   Test final cu UPS: Price~116, real mktcap~95B, shares~690M
   Dacă Shares SimFin = 690 (milioane): 116 * 690 = 79,840 → sub 1B → filtrat!
   Dacă Shares SimFin = 690,000 (mii): 116 * 690,000 = 80,040,000 → sub 1B → filtrat!
   Dacă Shares SimFin = 690,000,000 (raw): 116 * 690M = 80.04B → peste 1B ✓
   
   CONCLUZIE DEFINITIVĂ: Shares (Basic) în SimFin = UNITĂȚI REALE (raw)
   market_cap_dollars = Price * Shares_raw (fără multiplier)
   Filtrul notebook 1B este în dollars, consistent!
   
   EPS check: 100,000M NI / 690,000,000 shares = $0.145 → greșit pentru UPS (~$7)
   Dar: UPS NI ~$5,000M / 690M shares = $7.25 EPS ✓
   DECI: Net Income în SimFin = MILIOANE, Shares = UNITĂȚI REALE
   EPS = NI_milioane * 1_000_000 / Shares_raw = NI_milioane / Shares_milioane ✓
   (dacă shares în milioane: 690M / 1M = 690 → 5000 / 690 = $7.25 ✓)
   
   REZUMAT FINAL:
   - Revenue, NI, Equity etc: MILIOANE USD
   - Shares (Basic): UNITĂȚI REALE (ex: 690,000,000)
   - EPS = NI_M * 1e6 / Shares_raw  SAU  NI_M / (Shares_raw / 1e6)
   - Market_Cap = Price * Shares_raw (dollars, fara multiplier)
   - P/B = Price / (Equity_M * 1e6 / Shares_raw) = Price * Shares_raw / (Equity_M * 1e6)
   - P/S similar

SHARES_MULTIPLIER = 1  (NO multiplication needed for market cap)
"""

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Header
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy.dialects.postgresql import insert as pg_insert
import httpx
import asyncio
import os
import time
import math
import json
import logging
from typing import Optional
from datetime import datetime, timezone

import models
import auth
from database import get_db, SessionLocal

router = APIRouter(prefix="/screener", tags=["Screener"])
logger = logging.getLogger(__name__)

FINNHUB_KEY  = os.getenv("FINNHUB_API_KEY", "")
FINNHUB_BASE = "https://finnhub.io/api/v1"

_refresh_running    = False
_refresh_started_at: Optional[float] = None

# ─── CONSTANTE ────────────────────────────────────────────────────────────────
# Din notebook: df['Market_Cap'] = df['Price'] * df['Shares (Basic)']
# df = df[df['Market_Cap'] >= 1_000_000_000]
# Shares (Basic) în SimFin = UNITĂȚI REALE → market_cap = price * shares (dollars)
MIN_MARKET_CAP  = 500_000_000    # $500M în dollars (identic cu notebook dar mai permisiv)
MIN_FISCAL_YEAR = 2015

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

import simfin as sf
import pandas as pd
import numpy as np


# ─── HELPERS ──────────────────────────────────────────────────────────────────
def sv(v, lo=-1e15, hi=1e15) -> Optional[float]:
    if v is None: return None
    try:
        f = float(v)
        if math.isnan(f) or math.isinf(f): return None
        return round(f, 6) if lo <= f <= hi else None
    except: return None


def safe_div(a, b, lo=-1e12, hi=1e12) -> Optional[float]:
    try:
        av, bv = float(a), float(b)
        if bv == 0 or math.isnan(av) or math.isnan(bv): return None
        return sv(av / bv, lo, hi)
    except: return None


# ─── SIMFIN SETUP ─────────────────────────────────────────────────────────────
def _setup_simfin():
    key = os.getenv("SIMFIN_API_KEY", "")
    if not key:
        raise ValueError("SIMFIN_API_KEY not set")
    sf.set_api_key(key)
    sf.set_data_dir("/tmp/simfin_data")
    os.makedirs("/tmp/simfin_data", exist_ok=True)


# ─── LOAD DATA — exact ca în Notebook 01 ──────────────────────────────────────
def _load_all_simfin_data() -> dict:
    _setup_simfin()
    RD = 1

    # Companies + Industries (identic Notebook 01, Cell 1)
    print("[SCREENER] Loading companies + industries...", flush=True)
    companies  = sf.load_companies(market='us').reset_index()
    industries = sf.load_industries().reset_index()
    companies  = companies.merge(industries, on='IndustryId', how='left')
    print(f"[SCREENER] Companies total: {len(companies)}", flush=True)

    # Fundamentals quarterly (identic Notebook 01, Cell 2)
    print("[SCREENER] Loading income quarterly...", flush=True)
    income = sf.load_income(variant='quarterly', market='us',
                            refresh_days=RD).reset_index()

    print("[SCREENER] Loading balance quarterly...", flush=True)
    balance = sf.load_balance(variant='quarterly', market='us',
                              refresh_days=RD).reset_index()

    print("[SCREENER] Loading cashflow quarterly...", flush=True)
    cashflow = sf.load_cashflow(variant='quarterly', market='us',
                                refresh_days=RD).reset_index()

    # Share prices latest (pentru pret curent + 52w)
    print("[SCREENER] Loading shareprices latest...", flush=True)
    prices = sf.load_shareprices(variant='latest', market='us',
                                 refresh_days=RD).reset_index()

    # Log coloane disponibile — esențial pentru debugging
    print(f"[SCREENER] INCOME cols:   {list(income.columns)}", flush=True)
    print(f"[SCREENER] BALANCE cols:  {list(balance.columns)}", flush=True)
    print(f"[SCREENER] CASHFLOW cols: {list(cashflow.columns)}", flush=True)
    print(f"[SCREENER] PRICES cols:   {list(prices.columns)}", flush=True)

    # Sample shares pentru a verifica scala
    if 'Shares (Basic)' in income.columns:
        sample = income[income['Ticker'] == 'AAPL']['Shares (Basic)'].dropna().tail(4)
        print(f"[SCREENER] AAPL Shares (Basic) sample: {sample.tolist()}", flush=True)
        print(f"[SCREENER] AAPL shares interpretation: if ~{sample.mean():.0f} "
              f"→ multiply needed to get ~15.5B real shares", flush=True)

    return {
        "companies": companies,
        "income":    income,
        "balance":   balance,
        "cashflow":  cashflow,
        "prices":    prices,
    }


# ─── COMPUTE METRICS — urmează Notebook 02 exact ──────────────────────────────
def _compute_screener_metrics(data: dict) -> list:
    companies = data["companies"]
    income    = data["income"]
    balance   = data["balance"]
    cashflow  = data["cashflow"]
    prices    = data["prices"]

    # ── Step 1: Universe valid tickers (Notebook 01, Cell 1) ─────────────────
    name_col   = next((c for c in ["Company Name", "Name"] if c in companies.columns), None)
    sector_col = "Sector" if "Sector" in companies.columns else None

    cinfo = companies[["Ticker"]].copy()
    if name_col:   cinfo["_name"]   = companies[name_col]
    if sector_col: cinfo["_sector"] = companies[sector_col]

    valid_tickers = set(cinfo["Ticker"].dropna().unique())
    print(f"[SCREENER] Valid tickers: {len(valid_tickers)}", flush=True)

    # ── Step 2: Filter + period key (Notebook 01, Cell 3 + Notebook 02, Cell 2) ─
    QUARTERS = ['Q1', 'Q2', 'Q3', 'Q4']
    QMAP     = {'Q1': 1, 'Q2': 2, 'Q3': 3, 'Q4': 4}

    def prep(df, cols):
        keep = ['Ticker', 'Fiscal Year', 'Fiscal Period'] + \
               [c for c in cols if c in df.columns]
        out = df[keep].copy()
        out = out[out['Ticker'].isin(valid_tickers)]
        out = out[out['Fiscal Period'].isin(QUARTERS)]
        out = out[out['Fiscal Year'] >= MIN_FISCAL_YEAR]
        out['q_num']      = out['Fiscal Period'].map(QMAP)
        out['Period_Key'] = out['Fiscal Year'] * 10 + out['q_num']
        return out.drop(columns=['q_num'])

    # ── Step 3: Select columns (Notebook 02, Cell 3) ─────────────────────────
    # EXACT aceleași coloane ca în notebook
    inc = prep(income, [
        'Revenue', 'Net Income', 'Gross Profit',
        'Operating Income (Loss)', 'EBIT',
        'Interest Expense, Net',
        'Earnings Per Share, Basic', 'Earnings Per Share, Diluted',
        'Shares (Basic)', 'Shares (Diluted)',
    ])

    # Balance — fără rename, exact ca notebook
    bal = prep(balance, [
        'Total Equity', 'Total Assets', 'Total Liabilities',
        'Current Assets', 'Current Liabilities',
        'Shares (Basic)', 'Shares (Diluted)',
    ])

    cf = prep(cashflow, [
        'Net Cash from Operating Activities',
        'Change in Fixed Assets & Intangibles',
        'Dividends Paid',
        'Common Dividends',
    ])

    # ── Step 4: Merge (Notebook 02, Cell 3) ──────────────────────────────────
    # Notebook face merge pe ['Ticker', 'Fiscal Year', 'Fiscal Period', 'Period_Key']
    MK = ['Ticker', 'Fiscal Year', 'Fiscal Period', 'Period_Key']

    # Redenumim coloanele care se ciocnesc (Shares există în ambele)
    bal_rename = {}
    for c in bal.columns:
        if c not in MK and c in inc.columns:
            bal_rename[c] = f'bal_{c}'
    if bal_rename:
        bal = bal.rename(columns=bal_rename)
        print(f"[SCREENER] Balance renamed cols: {list(bal_rename.keys())}", flush=True)

    cf_rename = {}
    for c in cf.columns:
        if c not in MK and c in inc.columns:
            cf_rename[c] = f'cf_{c}'
    if cf_rename:
        cf = cf.rename(columns=cf_rename)

    df = inc.merge(bal, on=MK, how='inner')
    df = df.merge(cf,  on=MK, how='left')
    df = df.sort_values(['Ticker', 'Period_Key']).reset_index(drop=True)

    print(f"[SCREENER] Merged: {len(df):,} rows × {df['Ticker'].nunique():,} tickers",
          flush=True)

    # ── Step 5: Identify correct columns after merge ──────────────────────────
    # Shares: preferăm din income (mai recent), fallback balance
    shares_col = None
    for candidate in ['Shares (Basic)', 'Shares (Diluted)',
                       'bal_Shares (Basic)', 'bal_Shares (Diluted)']:
        if candidate in df.columns:
            shares_col = candidate
            break

    equity_col  = next((c for c in ['Total Equity',   'bal_Total Equity']   if c in df.columns), None)
    assets_col  = next((c for c in ['Total Assets',   'bal_Total Assets']   if c in df.columns), None)
    liab_col    = next((c for c in ['Total Liabilities','bal_Total Liabilities'] if c in df.columns), None)
    cur_a_col   = next((c for c in ['Current Assets', 'bal_Current Assets'] if c in df.columns), None)
    cur_l_col   = next((c for c in ['Current Liabilities','bal_Current Liabilities'] if c in df.columns), None)

    print(f"[SCREENER] Using: shares={shares_col}, equity={equity_col}, "
          f"cur_a={cur_a_col}, cur_l={cur_l_col}", flush=True)

    # Log sample shares value pentru AAPL — va clarifica scala definitiv
    if shares_col:
        aapl_shares = df[df['Ticker'] == 'AAPL'][shares_col].dropna().tail(4)
        print(f"[SCREENER] AAPL {shares_col} last 4Q: {aapl_shares.tolist()}", flush=True)
        if len(aapl_shares):
            s = aapl_shares.iloc[-1]
            print(f"[SCREENER] AAPL shares={s:.2f} → "
                  f"mktcap(×1)={185*s/1e9:.1f}B  "
                  f"mktcap(×1K)={185*s*1e3/1e9:.1f}B  "
                  f"mktcap(×1M)={185*s*1e6/1e9:.1f}B  "
                  f"(real AAPL ~$2800B)", flush=True)

    # ── Step 6: Determine shares multiplier from actual data ──────────────────
    # Detectăm automat multiplier-ul comparând cu un prag rezonabil
    # AAPL real shares ~15.5B, price ~185, real mktcap ~$2,870B
    # Dacă shares_val = 15,500 → ×1M → 15.5B ✓
    # Dacă shares_val = 15,500,000 → ×1K → 15.5B ✓
    # Dacă shares_val = 15,500,000,000 → ×1 → 15.5B ✓
    SHARES_MULTIPLIER = 1  # implicit raw
    if shares_col:
        aapl_s = df[df['Ticker'] == 'AAPL'][shares_col].dropna()
        if len(aapl_s):
            s_val = float(aapl_s.iloc[-1])
            # AAPL real shares ~15.5B, price ~185
            # Dacă price*s*mult ≈ 2800B → mult = 2800B / (185 * s_val)
            # ~= 15,135,135,135 / s_val
            aapl_price_approx = 185.0
            aapl_mktcap_approx = 2_800_000_000_000  # $2.8T

            mult_needed = aapl_mktcap_approx / (aapl_price_approx * s_val)
            print(f"[SCREENER] AAPL auto-detect: s_val={s_val:.2f}, "
                  f"mult_needed={mult_needed:.2f}", flush=True)

            if 0.5 <= mult_needed <= 2:
                SHARES_MULTIPLIER = 1
            elif 500 <= mult_needed <= 2000:
                SHARES_MULTIPLIER = 1_000
            elif 500_000 <= mult_needed <= 2_000_000:
                SHARES_MULTIPLIER = 1_000_000
            else:
                # Fallback: testăm manual
                for mult in [1, 1_000, 1_000_000]:
                    mc = aapl_price_approx * s_val * mult
                    if 1e12 <= mc <= 5e12:  # AAPL mktcap între 1T și 5T
                        SHARES_MULTIPLIER = mult
                        break

            print(f"[SCREENER] → SHARES_MULTIPLIER = {SHARES_MULTIPLIER:,}", flush=True)

    df['_shares'] = (pd.to_numeric(df[shares_col], errors='coerce')
                     * SHARES_MULTIPLIER if shares_col else np.nan)

    # ── Step 7: TTM (Notebook 02, Cell 5 — IDENTIC) ──────────────────────────
    TTM_COLS = [
        'Revenue', 'Net Income', 'Gross Profit',
        'Net Cash from Operating Activities',
        'Change in Fixed Assets & Intangibles',
        'Dividends Paid', 'Common Dividends',
    ]
    for col in TTM_COLS:
        if col in df.columns:
            df[f'TTM_{col}'] = (
                df.groupby('Ticker')[col]
                  .transform(lambda x: x.rolling(4, min_periods=4).sum())
            )

    df['TTM_FCF'] = (
        df.get('TTM_Net Cash from Operating Activities', pd.Series(0, index=df.index)).fillna(0) +
        df.get('TTM_Change in Fixed Assets & Intangibles', pd.Series(0, index=df.index)).fillna(0)
    )

    # ── Step 8: EPS TTM (Notebook 02, Cell 5) ────────────────────────────────
    # Din notebook: df['EPS_TTM'] = df['TTM_Net Income'] / df['Shares (Basic)']
    # IMPORTANT: NI în milioane, Shares în raw → EPS = NI_M * 1e6 / Shares_raw
    # SAU cu multiplier detectat: NI_M * 1e6 / (_shares cu multiplier)
    # Simplificat: EPS = TTM_NI * 1e6 / _shares

    # Dar notebook-ul face direct fără 1e6... deci ori NI e raw, ori shares e milioane
    # Vom calcula EPS în ambele feluri și alegem cel rezonabil (0.1 < EPS < 1000)
    eps_src = next((c for c in ['Earnings Per Share, Basic', 'Earnings Per Share, Diluted']
                    if c in df.columns), None)
    if eps_src:
        # SimFin oferă EPS direct — cel mai sigur
        df['TTM_EPS'] = (
            df.groupby('Ticker')[eps_src]
              .transform(lambda x: x.rolling(4, min_periods=4).sum())
        )
        print(f"[SCREENER] EPS from SimFin direct: {eps_src}", flush=True)
        # Sample check
        aapl_eps = df[df['Ticker'] == 'AAPL']['TTM_EPS'].dropna().tail(2)
        print(f"[SCREENER] AAPL TTM_EPS sample: {aapl_eps.tolist()} (real ~$6.5)", flush=True)
    else:
        df['TTM_EPS'] = np.nan
        print("[SCREENER] WARNING: No EPS column found!", flush=True)

    # ── Step 9: Growth rates (Notebook 02, Cell 5) ───────────────────────────
    df['TTM_Rev_4q_ago']  = df.groupby('Ticker')['TTM_Revenue'].shift(4)
    df['TTM_Rev_12q_ago'] = df.groupby('Ticker')['TTM_Revenue'].shift(12)
    df['TTM_Rev_20q_ago'] = df.groupby('Ticker')['TTM_Revenue'].shift(20)

    # Revenue growth YoY (identic notebook)
    df['rev_growth_yoy'] = np.where(
        df['TTM_Rev_4q_ago'] > 0,
        df['TTM_Revenue'] / df['TTM_Rev_4q_ago'] - 1,
        np.nan
    )
    # Revenue CAGR 3Y (identic notebook)
    df['rev_cagr_3y'] = np.where(
        (df['TTM_Rev_12q_ago'] > 0) & (df['TTM_Revenue'] > 0),
        (df['TTM_Revenue'] / df['TTM_Rev_12q_ago']) ** (1/3) - 1,
        np.nan
    )

    # EPS growth
    df['TTM_EPS_4q_ago']  = df.groupby('Ticker')['TTM_EPS'].shift(4)
    df['TTM_EPS_20q_ago'] = df.groupby('Ticker')['TTM_EPS'].shift(20)

    df['eps_growth_yoy'] = np.where(
        df['TTM_EPS_4q_ago'].abs() > 0.001,
        df['TTM_EPS'] / df['TTM_EPS_4q_ago'].abs() - 1,
        np.nan
    )
    df['eps_growth_5y'] = np.where(
        (df['TTM_EPS_20q_ago'].abs() > 0.001) & (df['TTM_EPS'] > 0),
        (df['TTM_EPS'] / df['TTM_EPS_20q_ago'].abs()) ** (1/5) - 1,
        np.nan
    )

    # ── Step 10: Latest snapshot ──────────────────────────────────────────────
    latest = df.groupby('Ticker').last().reset_index()
    print(f"[SCREENER] Latest snapshot: {len(latest)} tickers", flush=True)

    # ── Step 11: Merge prices ─────────────────────────────────────────────────
    price_col = next((c for c in ['Last Closing Price', 'Close', 'Adj. Close']
                      if c in prices.columns), None)
    high_col  = next((c for c in ['52 Week High', 'Highest Price']
                      if c in prices.columns), None)
    low_col   = next((c for c in ['52 Week Low',  'Lowest Price']
                      if c in prices.columns), None)

    print(f"[SCREENER] Price col={price_col}, High={high_col}, Low={low_col}", flush=True)

    px = prices.copy()
    if 'Date' in px.columns:
        px = px.sort_values('Date')
    px_last = px.groupby('Ticker').last().reset_index()
    px_keep = ['Ticker'] + [c for c in [price_col, high_col, low_col] if c]
    latest  = latest.merge(px_last[px_keep], on='Ticker', how='left')

    # ── Step 12: Company info ─────────────────────────────────────────────────
    latest = latest.merge(cinfo, on='Ticker', how='left')

    # ── Step 13: Per-ticker metrics (Notebook 02, Cell 5+6) ──────────────────
    rows    = []
    skipped = {'no_price': 0, 'quality': 0, 'mktcap': 0, 'no_shares': 0}

    # Sample check înainte de loop
    sample_row = latest[latest['Ticker'] == 'UPS']
    if len(sample_row):
        r = sample_row.iloc[0]
        p = r.get(price_col) if price_col else None
        s = r.get('_shares')
        e = r.get(equity_col) if equity_col else None
        rev = r.get('TTM_Revenue')
        print(f"[SCREENER] UPS sample: price={p}, shares={s}, equity={e}, TTM_Rev={rev}",
              flush=True)
        if p and s:
            mc = float(p) * float(s)
            print(f"[SCREENER] UPS market_cap = {p} × {s} = ${mc/1e9:.2f}B (real ~$95B)",
                  flush=True)

    for _, row in latest.iterrows():
        ticker = row.get('Ticker')
        if not isinstance(ticker, str) or not ticker.strip():
            continue

        name    = str(row.get('_name')   or ticker)
        if name in ('nan', 'None', ''): name = ticker
        sec_raw = str(row.get('_sector') or 'Unknown')
        sector  = SECTOR_NORMALIZE.get(sec_raw, sec_raw) \
                  if sec_raw not in ('nan', 'None') else 'Unknown'

        # Price (din SimFin shareprices)
        price = None
        if price_col:
            price = sv(row.get(price_col), 0.01, 1_000_000)
        if not price:
            skipped['no_price'] += 1
            continue

        w52h = sv(row.get(high_col) if high_col else None, 0, 1_000_000)
        w52l = sv(row.get(low_col)  if low_col  else None, 0, 1_000_000)

        # Shares (cu multiplier detectat automat)
        shares_raw = row.get('_shares')
        shares = sv(shares_raw, 1, 1e13)
        if not shares:
            skipped['no_shares'] += 1
            continue

        # Market Cap (identic notebook: Price * Shares)
        mktcap = price * shares

        # Quality filter (identic Notebook 02, Cell 6)
        rev_ttm = row.get('TTM_Revenue')
        equity  = row.get(equity_col) if equity_col else None

        try:
            # NB: Revenue în SimFin = MILIOANE, deci >0 e suficient
            rev_ok = rev_ttm is not None and float(rev_ttm) > 0
            eq_ok  = equity  is not None and float(equity) > 0
            cap_ok = mktcap  >= MIN_MARKET_CAP
        except:
            rev_ok = eq_ok = cap_ok = False

        if not (rev_ok and eq_ok and cap_ok):
            if not cap_ok: skipped['mktcap'] += 1
            else:          skipped['quality'] += 1
            continue

        # ── Valori balance sheet ──────────────────────────────────────────────
        assets_v = row.get(assets_col) if assets_col else None
        liab_v   = row.get(liab_col)   if liab_col   else None
        cur_a_v  = row.get(cur_a_col)  if cur_a_col  else None
        cur_l_v  = row.get(cur_l_col)  if cur_l_col  else None

        ni_ttm  = row.get('TTM_Net Income')
        gp_ttm  = row.get('TTM_Gross Profit')
        eps_ttm = row.get('TTM_EPS')
        fcf_ttm = row.get('TTM_FCF')

        # EBIT
        ebit_v = None
        for c in ['Operating Income (Loss)', 'EBIT']:
            v = row.get(c)
            if v is not None:
                try:
                    fv = float(v)
                    if not math.isnan(fv):
                        ebit_v = fv
                        break
                except: pass

        int_exp_v = row.get('Interest Expense, Net')

        # ── Ratios (Notebook 02, Cell 5 — identic) ───────────────────────────
        # NB: Shares în df = raw (cu multiplier), dar Revenue/NI/Equity = milioane
        # Shares SimFin pentru per-share calcs trebuie în MILIOANE (ca în notebook)
        # Notebook: EPS = TTM_NI / Shares(Basic) → ambele în aceleași unități
        # Dacă SHARES_MULTIPLIER=1M → shares_raw=15,500 (milioane)
        # Dacă SHARES_MULTIPLIER=1   → shares_raw=15,500,000,000 (raw)
        # Per-share calc: NI_M / (shares / SHARES_MULTIPLIER) = NI_M / shares_M
        shares_M = shares / SHARES_MULTIPLIER  # înapoi în milioane pentru per-share

        # Identic cu notebook (Revenue și NI în milioane, shares în milioane → ratio corect)
        # df['EPS_TTM'] = df['TTM_Net Income'] / df['Shares (Basic)']
        # df['Book_Per_Share'] = df['Total Equity'] / df['Shares (Basic)']
        # df['Sales_Per_Share'] = df['TTM_Revenue'] / df['Shares (Basic)']

        if eps_ttm is None and ni_ttm is not None and shares_M > 0:
            eps_ttm = sv(float(ni_ttm) / shares_M, -1e6, 1e6)

        book_ps  = safe_div(equity,   shares_M, -1e8, 1e8)  if equity  else None
        rev_ps   = safe_div(rev_ttm,  shares_M,    0, 1e8)  if rev_ttm else None

        pe  = safe_div(price, eps_ttm,  -500, 5000) if eps_ttm else None
        pb  = safe_div(price, book_ps,  -100, 1000) if book_ps else None
        ps  = safe_div(price, rev_ps,      0, 1000) if rev_ps  else None

        # PEG
        peg = None
        eps_g_raw = row.get('eps_growth_yoy')
        if pe and eps_g_raw:
            try:
                g_pct = float(eps_g_raw) * 100
                if g_pct > 0: peg = sv(pe / g_pct, -50, 200)
            except: pass

        # Graham (identic Notebook 02, Cell 5)
        g_growth = 0.05
        g_raw = row.get('rev_growth_yoy')
        try:
            if g_raw is not None and not math.isnan(float(g_raw)):
                g_growth = max(-0.5, min(float(g_raw), 1.0))
        except: pass

        graham_iv = graham_up = None
        if eps_ttm and price:
            try:
                ef = float(eps_ttm)
                if ef > 0:
                    giv = ef * (8.5 + 2 * g_growth * 100)
                    if giv > 0:
                        graham_iv = sv(giv, 0, 1e6)
                        graham_up = sv((giv - price) / price * 100, -100, 5000)
            except: pass

        # Profitability (NI și Revenue în milioane → ratio corect)
        roe      = sv(safe_div(ni_ttm, equity,   -500,  500), -500, 500)
        roa      = sv(safe_div(ni_ttm, assets_v, -200,  200), -200, 200)
        gross_m  = sv(safe_div(gp_ttm, rev_ttm,  -100,  100), -100, 100)
        net_m    = sv(safe_div(ni_ttm, rev_ttm,  -200,  100), -200, 100)
        ebit_m   = sv(safe_div(ebit_v, rev_ttm,  -200,  100), -200, 100) if ebit_v else None

        if roe:     roe     = round(roe     * 100, 4)
        if roa:     roa     = round(roa     * 100, 4)
        if gross_m: gross_m = round(gross_m * 100, 4)
        if net_m:   net_m   = round(net_m   * 100, 4)
        if ebit_m:  ebit_m  = round(ebit_m  * 100, 4)

        # Interest coverage
        int_cov = None
        if ebit_v is not None and int_exp_v:
            try:
                ie = abs(float(int_exp_v))
                if ie > 0: int_cov = sv(ebit_v / ie, -1000, 1000)
            except: pass

        # Current ratio
        cur_ratio = None
        if cur_a_v is not None and cur_l_v is not None:
            try:
                ca, cl = float(cur_a_v), float(cur_l_v)
                if cl > 0: cur_ratio = sv(ca / cl, 0, 100)
            except: pass

        # Debt/Equity
        debt_eq = safe_div(liab_v, equity, -100, 1000) if (liab_v and equity) else None

        # Growth %
        def pct(key, lo, hi):
            v = row.get(key)
            if v is None: return None
            try:
                f = float(v)
                return sv(f * 100, lo, hi) if not math.isnan(f) else None
            except: return None

        rev_g  = pct('rev_growth_yoy', -100, 1000)
        eps_g1 = pct('eps_growth_yoy', -500, 2000)
        eps_g5 = pct('eps_growth_5y',  -100, 2000)

        # Dividend Yield
        div_yield = None
        if price and shares_M > 0:
            ttm_div = None
            for dcol in ['TTM_Dividends Paid', 'TTM_Common Dividends']:
                v = row.get(dcol)
                if v is not None:
                    try:
                        fv = float(v)
                        if not math.isnan(fv) and fv < 0:
                            ttm_div = fv
                            break
                    except: pass

            if ttm_div is not None:
                # div în milioane, shares în milioane → dps în dollars
                dps = abs(ttm_div) / shares_M
                div_yield = sv(dps / price * 100, 0, 50)

        # 52W metrics
        pfh = pfl = None
        if price and w52h and w52h > 0:
            pfh = sv((price / w52h - 1) * 100, -100, 50)
        if price and w52l and w52l > 0:
            pfl = sv((price / w52l - 1) * 100, 0, 5000)

        rows.append({
            "ticker":         ticker,
            "name":           name,
            "sector":         sector,
            "price":          sv(price, 0, 1_000_000),
            "market_cap":     sv(mktcap, 0, 1e15),
            "pe":             sv(pe,     -500, 5000),
            "pb":             sv(pb,     -100, 1000),
            "ps":             sv(ps,        0, 1000),
            "peg":            sv(peg,      -50,  200),
            "ev_ebitda":      None,
            "eps":            sv(eps_ttm, -1e5, 1e5),
            "rev_growth":     rev_g,
            "eps_growth1":    eps_g1,
            "eps_growth5":    eps_g5,
            "roe":            roe,
            "roa":            roa,
            "roic":           None,
            "gross_margin":   gross_m,
            "net_margin":     net_m,
            "ebitda_margin":  ebit_m,
            "div_yield":      div_yield,
            "debt_equity":    debt_eq,
            "current_ratio":  cur_ratio,
            "interest_cover": int_cov,
            "beta":           None,
            "week52_high":    w52h,
            "week52_low":     w52l,
            "pct_from_high":  pfh,
            "pct_from_low":   pfl,
            "graham_iv":      graham_iv,
            "graham_upside":  graham_up,
        })

    total = len(rows)
    print(f"[SCREENER] Built {total} rows | skipped: {skipped}", flush=True)

    # Sanity check top 10
    top10 = sorted(rows, key=lambda r: r['market_cap'] or 0, reverse=True)[:10]
    for r in top10:
        mc = r['market_cap'] or 0
        mc_str = (f"${mc/1e12:.2f}T" if mc >= 1e12 else
                  f"${mc/1e9:.1f}B"  if mc >= 1e9  else
                  f"${mc/1e6:.0f}M")
        print(f"[SCREENER] {r['ticker']:<6} price=${r['price']} "
              f"mktcap={mc_str} pe={r['pe']} pb={r['pb']}", flush=True)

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


# ─── FINNHUB BETA ─────────────────────────────────────────────────────────────
_fh_sem  = asyncio.Semaphore(5)
_fh_last = 0.0


async def _fh_get_beta(client: httpx.AsyncClient, ticker: str) -> Optional[float]:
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
                return r.json().get("metric", {}).get("beta")
        except: pass
    return None


async def _enrich_with_finnhub(rows: list) -> list:
    sp500 = [r for r in rows if r["ticker"] in SP500_TICKERS]
    print(f"[SCREENER] Fetching beta for {len(sp500)} S&P500 tickers...", flush=True)
    tickers = [r["ticker"] for r in sp500]
    async with httpx.AsyncClient(timeout=10) as client:
        results = await asyncio.gather(
            *[_fh_get_beta(client, t) for t in tickers],
            return_exceptions=True,
        )
    beta_map = {}
    for t, res in zip(tickers, results):
        if isinstance(res, (int, float)):
            try:
                b = float(res)
                if not math.isnan(b) and not math.isinf(b):
                    beta_map[t] = round(b, 4)
            except: pass
    for row in rows:
        if row["ticker"] in beta_map:
            row["beta"] = beta_map[row["ticker"]]
    print(f"[SCREENER] Beta: {len(beta_map)}/{len(sp500)}", flush=True)
    return rows


# ─── BACKGROUND REFRESH ───────────────────────────────────────────────────────
async def do_refresh():
    global _refresh_running, _refresh_started_at
    _refresh_running    = True
    _refresh_started_at = time.time()
    t0 = time.time()

    def el(): return f"{time.time()-t0:.0f}s"

    print(f"[SCREENER] Refresh START {datetime.now(timezone.utc).isoformat()}", flush=True)
    try:
        loop = asyncio.get_event_loop()

        data = await loop.run_in_executor(None, _load_all_simfin_data)
        print(f"[SCREENER] Download OK | {el()}", flush=True)

        rows = await loop.run_in_executor(None, lambda: _compute_screener_metrics(data))
        print(f"[SCREENER] Metrics: {len(rows)} rows | {el()}", flush=True)

        rows = await _enrich_with_finnhub(rows)
        print(f"[SCREENER] Beta OK | {el()}", flush=True)

        db = SessionLocal()
        try:
            saved = 0
            for i in range(0, len(rows), 200):
                upsert_screener_rows(db, rows[i:i+200])
                saved += len(rows[i:i+200])
            print(f"[SCREENER] SAVED {saved} rows | {el()}", flush=True)
        finally:
            db.close()

    except Exception as e:
        logger.error(f"Refresh error: {e}", exc_info=True)
        print(f"[SCREENER] ERROR: {type(e).__name__}: {e}", flush=True)
    finally:
        _refresh_running    = False
        _refresh_started_at = None


# ─── ENDPOINTS ────────────────────────────────────────────────────────────────
@router.get("/stocks")
def get_screener_stocks(
    db: Session = Depends(get_db),
    background_tasks: BackgroundTasks = None,
    current_user: models.User = Depends(auth.get_current_user),
):
    count  = db.query(models.ScreenerData).count()
    latest = db.query(models.ScreenerData.updated_at).order_by(
        models.ScreenerData.updated_at.desc()
    ).first()

    age_hours = 999
    if latest and latest[0]:
        age_hours = (datetime.now(timezone.utc) -
                     latest[0].replace(tzinfo=timezone.utc)).total_seconds() / 3600

    is_stale = age_hours > 24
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
        "cached": True, "refreshing": _refresh_running,
        "is_stale": is_stale,
        "updated_at": latest[0].isoformat() if latest and latest[0] else None,
    }


@router.get("/prices-live")
async def get_live_prices(
    tickers: str,
    current_user: models.User = Depends(auth.get_current_user),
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
                    "change_pct": round((c-pc)/pc*100, 2) if pc and pc > 0 else None,
                    "prev_close": round(pc, 2) if pc else None,
                }
    return {"prices": prices, "count": len(prices)}


@router.post("/refresh")
async def trigger_refresh(
    background_tasks: BackgroundTasks,
    current_user: models.User = Depends(auth.get_current_user),
):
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
def refresh_status(current_user: models.User = Depends(auth.get_current_user)):
    db_count = 0
    latest_updated = None
    try:
        db = SessionLocal()
        db_count = db.query(models.ScreenerData).count()
        latest = db.query(models.ScreenerData.updated_at).order_by(
            models.ScreenerData.updated_at.desc()
        ).first()
        if latest and latest[0]:
            latest_updated = latest[0].isoformat()
        db.close()
    except: pass
    return {
        "running": _refresh_running,
        "elapsed_seconds": round(time.time() - _refresh_started_at)
                           if _refresh_running and _refresh_started_at else None,
        "companies_in_db": db_count,
        "last_updated": latest_updated,
        "status_message": "Sincronizare..." if _refresh_running else (
            f"{db_count} companii" if db_count > 0 else "DB goală"),
    }


@router.get("/sectors")
def get_sectors(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    db_rows = db.query(models.ScreenerData.sector).distinct().all()
    sectors = sorted(set(r[0] for r in db_rows
                         if r[0] and r[0] not in ('Unknown', 'None', '')))
    return {"sectors": sectors}


@router.post("/refresh/cron")
async def cron_refresh(
    background_tasks: BackgroundTasks,
    x_cron_secret: str = Header(default="", alias="X-Cron-Secret"),
):
    expected = os.getenv("SCREENER_CRON_SECRET", "")
    if not expected or x_cron_secret != expected:
        raise HTTPException(status_code=401, detail="Invalid cron secret")
    global _refresh_running
    if _refresh_running:
        return {"status": "already_running"}
    background_tasks.add_task(do_refresh)
    return {"status": "started", "triggered_by": "cron"}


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
    screeners = db.query(models.SavedScreener).filter(
        models.SavedScreener.user_id == current_user.id
    ).order_by(models.SavedScreener.created_at.desc()).all()
    return [{
        "id": s.id, "name": s.name,
        "filters":    json.loads(s.filters) if s.filters else {},
        "columns":    json.loads(s.columns) if s.columns else [],
        "created_at": s.created_at.isoformat() if s.created_at else None,
    } for s in screeners]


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
    if not s:
        raise HTTPException(status_code=404, detail="Screener negăsit")
    db.delete(s); db.commit()
    return {"deleted": True}