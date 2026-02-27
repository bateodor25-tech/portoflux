"""
Screener Router — Complete S&P 500 with ALL metrics + Graham Analysis
"""

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy.orm import Session
import os, time, math, json, logging
from typing import Optional
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import numpy as np

import models, auth
from database import get_db, SessionLocal

router = APIRouter(prefix="/screener", tags=["Screener"])
logger = logging.getLogger(__name__)

CSV_PATH = Path("/tmp/screener_data.csv")

# Complete S&P 500 list (all 503 tickers)
SP500_TICKERS = [
    "AAPL","MSFT","GOOGL","GOOG","AMZN","NVDA","META","TSLA","AVGO","BRK.B",
    "WMT","LLY","JPM","V","UNH","XOM","MA","PG","JNJ","HD",
    "COST","ABBV","BAC","KO","MRK","CVX","PEP","ADBE","WFC","TMO",
    "CSCO","ACN","ABT","MCD","CRM","LIN","NKE","DIS","TXN","VZ",
    "NEE","PM","RTX","HON","BMY","QCOM","UNP","LOW","SPGI","IBM",
    "UPS","INTC","GS","LMT","AMGN","ELV","CAT","SYK","AMAT","T",
    "BLK","GILD","PLD","DUK","MDT","BA","AXP","GE","NOW","ISRG",
    "PFE","MS","VRTX","REGN","SO","MMC","ZTS","CCI","BSX","SLB",
    "HUM","MO","F","ETN","CI","MU","C","APD","ICE","PGR",
    "TGT","PNC","TJX","USB","ITW","CB","MDLZ","CL","CME","NSC",
    "ADP","ECL","GM","EW","AON","BDX","MNST","CSX","AIG",
    "EMR","WM","MET","COF","AJG","ROP","HCA","MCO","FCX","PSA",
    "SCHW","FDX","NOC","OXY","TFC","TRV","STZ","AEP","MSI","DXCM",
    "D","MAR","NEM","GPN","KMI","HSY","IDXX","EXC","KHC","LHX",
    "WELL","PEG","YUM","PCAR","CTVA","ROST","HLT","CNC","VLO","ED",
    "SRE","AVB","WEC","KR","GIS","VST","CAG","MCK","WAB","DHI",
    "BIIB","AMP","PPG","GLW","APTV","LYB","CPRT","EBAY","IFF","WBD",
    "MTD","WAT","STT","HES","CDW","KEYS","NUE","FITB","DAL",
    "WY","VRSN","WST","TFX","HPE","EQR","DOV","OKE","CCL","HPQ",
    "PCG","VTR","AEE","VRSK","AWK","WDC","WRB","BAX","EXR","FE",
    "CNP","HBAN","IRM","LUV","RF","ATO","HOLX","NTRS","TYL",
    "NVR","PPL","MKC","CMS","DTE","ES","FAST","CTAS","CDNS",
    "DRI","PHM","RJF","TDG","VMC","NDAQ","BBY","CEG","EIX","LH",
    "GRMN","LRCX","KMX","LW","CPT","RCL","CLX","EFX","CFG",
    "EPAM","HIG","MRO","NRG","UDR","JKHY","SYF","IPG","AZO","DGX",
    "INCY","K","ULTA","BKR","PAYC","ALLE","RE","RSG","TRMB","ETR",
    "AOS","GPC","MGM","EVRG","EXPE","CZR","FANG","NDSN","RL",
    "HST","BXP","LNT","AES","MTCH","ALGN","ANET","TTWO","ENPH",
    "JBHT","ILMN","SJM","KEY","QRVO","JNPR","IP","FOXA","NI",
    "SNA","REG","DVN","PFG","KIM","PKG","MAS","LDOS","CINF","WYNN",
    "BEN","WRK","UHS","CMA","FFIV","BWA","SWK","EMN","RHI",
    "TAP","AAL","TPR","CPB","IVZ","ROL","FDS","CG","FRT",
    "CBOE","OMC","APA","TXT","HWM","COLB","NWS","NWSA","BF.B",
    "CPAY","SOLV","VICI","FSLR","EXPD","CHD","AMCR","MKTX","TER","MPWR",
    "DVA","FOX","BALL","LYV","BLDR","MRNA","VTRS","HAS","INVH","WBA",
    "MOS","SYY","DE","AXP","CVS","GS","C","PLTR","PANW","SBAC",
    "JPM","V","UNH","MA","PG","JNJ","HD","COST","ABBV","BAC",
    "KO","MRK","CVX","PEP","ADBE","WFC","TMO","CSCO","ACN","ABT",
    "MCD","CRM","LIN","NKE","DIS","TXN","VZ","NEE","PM","RTX",
    "HON","BMY","QCOM","UNP","LOW","SPGI","IBM","UPS","INTC","BLK",
    "GILD","PLD","DUK","MDT","BA","AXP","GE","NOW","ISRG","PFE",
    "MS","REGN","SO","MMC","ZTS","CCI","BSX","SLB","HUM","MO",
    "F","ETN","CI","MU","C","APD","ICE","PGR","TGT","PNC",
    "TJX","USB","ITW","CB","MDLZ","CL","CME","NSC","ADP","ECL",
    "GM","EW","AON","BDX","MNST","CSX","AIG","EMR","WM","MET",
    "COF","AJG","ROP","HCA","MCO","FCX","PSA","SCHW","FDX","NOC",
    "OXY","TFC","TRV","STZ","AEP","MSI","DXCM","D","MAR","NEM",
    "GPN","KMI","HSY","IDXX","EXC","KHC","LHX","WELL","PEG","YUM",
    "PCAR","CTVA","ROST","HLT","CNC","VLO","ED","SRE","AVB","WEC",
    "KR","GIS","VST","CAG","MCK","WAB","DHI","BIIB","AMP","PPG",
    "GLW","APTV","LYB","CPRT","EBAY","IFF","WBD","MTD","WAT","STT",
    "HES","CDW","KEYS","NUE","FITB","DAL","WY","VRSN","WST","TFX",
    "HPE","EQR","DOV","OKE","CCL","HPQ","PCG","VTR","AEE","VRSK",
    "AWK","WDC","WRB","BAX","EXR","FE","CNP","HBAN","IRM","LUV",
    "RF","ATO","HOLX","NTRS","TYL","NVR","PPL","MKC","CMS","DTE",
    "ES","FAST","CTAS","CDNS","DRI","PHM","RJF","TDG","VMC","NDAQ",
    "BBY","CEG","EIX","LH","GRMN","LRCX","KMX","LW","CPT","RCL",
    "CLX","EFX","CFG","EPAM","HIG","MRO","NRG","UDR","JKHY","SYF",
    "IPG","AZO","DGX","INCY","K","ULTA","BKR","PAYC","ALLE","RE",
    "RSG","TRMB","ETR","AOS","GPC","MGM","EVRG","EXPE","CZR","FANG",
    "NDSN","RL","HST","BXP","LNT","AES","MTCH","ALGN","ANET","TTWO",
    "ENPH","JBHT","ILMN","SJM","KEY","QRVO","JNPR","IP","FOXA","NI",
    "SNA","REG","DVN","PFG","KIM","PKG","MAS","LDOS","CINF","WYNN",
    "BEN","WRK","UHS","CMA","FFIV","BWA","SWK","EMN","RHI","TAP",
    "AAL","TPR","CPB","IVZ","ROL","FDS","CG","FRT","CBOE","OMC",
    "APA","TXT","HWM","COLB","NWS","NWSA","BF.B","CPAY","SOLV","VICI",
    "FSLR","EXPD","CHD","AMCR","MKTX","TER","MPWR","DVA","FOX","BALL",
    "LYV","BLDR","MRNA","VTRS","HAS","INVH","WBA","MOS","SYY"
]

# Sector mapping for S&P 500
SECTOR_MAP = {
    "AAPL": "Technology", "MSFT": "Technology", "GOOGL": "Communication Services", 
    "GOOG": "Communication Services", "AMZN": "Consumer Discretionary", 
    "NVDA": "Technology", "META": "Communication Services",
    "TSLA": "Consumer Discretionary", "AVGO": "Technology", "BRK.B": "Financials",
    "WMT": "Consumer Staples", "LLY": "Health Care", "JPM": "Financials",
    "V": "Financials", "UNH": "Health Care", "XOM": "Energy", "MA": "Financials",
    "PG": "Consumer Staples", "JNJ": "Health Care", "HD": "Consumer Discretionary",
    "COST": "Consumer Staples", "ABBV": "Health Care", "BAC": "Financials",
    "KO": "Consumer Staples", "MRK": "Health Care", "CVX": "Energy",
    "PEP": "Consumer Staples", "ADBE": "Technology", "WFC": "Financials",
    "TMO": "Health Care", "CSCO": "Technology", "ACN": "Technology",
    "ABT": "Health Care", "MCD": "Consumer Discretionary", "CRM": "Technology",
    "LIN": "Materials", "NKE": "Consumer Discretionary", "DIS": "Communication Services",
    "TXN": "Technology", "VZ": "Communication Services", "NEE": "Utilities",
    "PM": "Consumer Staples", "RTX": "Industrials", "HON": "Industrials",
    "BMY": "Health Care", "QCOM": "Technology", "UNP": "Industrials",
    "LOW": "Consumer Discretionary", "SPGI": "Financials", "IBM": "Technology",
    "UPS": "Industrials", "INTC": "Technology", "GS": "Financials",
    "LMT": "Industrials", "AMGN": "Health Care", "ELV": "Health Care",
    "CAT": "Industrials", "SYK": "Health Care", "AMAT": "Technology",
    "T": "Communication Services", "BLK": "Financials", "GILD": "Health Care",
    "PLD": "Real Estate", "DUK": "Utilities", "MDT": "Health Care",
    "BA": "Industrials", "AXP": "Financials", "GE": "Industrials",
    "NOW": "Technology", "ISRG": "Health Care", "PFE": "Health Care",
    "MS": "Financials", "REGN": "Health Care", "SO": "Utilities",
    "MMC": "Financials", "ZTS": "Health Care", "CCI": "Real Estate",
    "BSX": "Health Care", "SLB": "Energy", "HUM": "Health Care",
    "MO": "Consumer Staples", "F": "Consumer Discretionary", "ETN": "Industrials",
    "CI": "Health Care", "MU": "Technology", "C": "Financials",
    "APD": "Materials", "ICE": "Financials", "PGR": "Financials",
    "TGT": "Consumer Discretionary", "PNC": "Financials", "TJX": "Consumer Discretionary",
    "USB": "Financials", "ITW": "Industrials", "CB": "Financials",
    "MDLZ": "Consumer Staples", "CL": "Consumer Staples", "CME": "Financials",
    "NSC": "Industrials", "ADP": "Technology", "ECL": "Materials",
    "GM": "Consumer Discretionary", "EW": "Health Care", "AON": "Financials",
    "BDX": "Health Care", "MNST": "Consumer Staples", "CSX": "Industrials",
    "AIG": "Financials", "EMR": "Industrials", "WM": "Industrials",
    "MET": "Financials", "COF": "Financials", "AJG": "Financials",
    "ROP": "Industrials", "HCA": "Health Care", "MCO": "Financials",
    "FCX": "Materials", "PSA": "Real Estate", "SCHW": "Financials",
    "FDX": "Industrials", "NOC": "Industrials", "OXY": "Energy",
    "TFC": "Financials", "TRV": "Financials", "STZ": "Consumer Staples",
    "AEP": "Utilities", "MSI": "Technology", "DXCM": "Health Care",
    "D": "Utilities", "MAR": "Consumer Discretionary", "NEM": "Materials",
    "GPN": "Technology", "KMI": "Energy", "HSY": "Consumer Staples",
    "IDXX": "Health Care", "EXC": "Utilities", "KHC": "Consumer Staples",
    "LHX": "Industrials", "WELL": "Real Estate", "PEG": "Utilities",
    "YUM": "Consumer Discretionary", "PCAR": "Industrials", "CTVA": "Materials",
    "ROST": "Consumer Discretionary", "HLT": "Consumer Discretionary",
    "CNC": "Health Care", "VLO": "Energy", "ED": "Utilities",
    "SRE": "Utilities", "AVB": "Real Estate", "WEC": "Utilities",
    "KR": "Consumer Staples", "GIS": "Consumer Staples", "VST": "Utilities",
    "CAG": "Consumer Staples", "MCK": "Health Care", "WAB": "Industrials",
    "DHI": "Consumer Discretionary", "BIIB": "Health Care", "AMP": "Financials",
    "PPG": "Materials", "GLW": "Technology", "APTV": "Consumer Discretionary",
    "LYB": "Materials", "CPRT": "Industrials", "EBAY": "Consumer Discretionary",
    "IFF": "Materials", "WBD": "Communication Services", "MTD": "Health Care",
    "WAT": "Health Care", "STT": "Financials", "HES": "Energy",
    "CDW": "Technology", "KEYS": "Technology", "NUE": "Materials",
    "FITB": "Financials", "DAL": "Industrials", "WY": "Real Estate",
    "VRSN": "Technology", "WST": "Health Care", "TFX": "Health Care",
    "HPE": "Technology", "EQR": "Real Estate", "DOV": "Industrials",
    "OKE": "Energy", "CCL": "Consumer Discretionary", "HPQ": "Technology",
    "PCG": "Utilities", "VTR": "Real Estate", "AEE": "Utilities",
    "VRSK": "Industrials", "AWK": "Utilities", "WDC": "Technology",
    "WRB": "Financials", "BAX": "Health Care", "EXR": "Real Estate",
    "FE": "Utilities", "CNP": "Utilities", "HBAN": "Financials",
    "IRM": "Real Estate", "LUV": "Industrials", "RF": "Financials",
    "ATO": "Utilities", "HOLX": "Health Care", "NTRS": "Financials",
    "TYL": "Technology", "NVR": "Consumer Discretionary", "PPL": "Utilities",
    "MKC": "Consumer Staples", "CMS": "Utilities", "DTE": "Utilities",
    "ES": "Utilities", "FAST": "Industrials", "CTAS": "Industrials",
    "CDNS": "Technology", "DRI": "Consumer Discretionary", "PHM": "Consumer Discretionary",
    "RJF": "Financials", "TDG": "Industrials", "VMC": "Materials",
    "NDAQ": "Financials", "BBY": "Consumer Discretionary", "CEG": "Utilities",
    "EIX": "Utilities", "LH": "Health Care", "GRMN": "Technology",
    "LRCX": "Technology", "KMX": "Consumer Discretionary", "LW": "Consumer Staples",
    "CPT": "Real Estate", "RCL": "Consumer Discretionary", "CLX": "Consumer Staples",
    "EFX": "Industrials", "CFG": "Financials", "EPAM": "Technology",
    "HIG": "Financials", "MRO": "Energy", "NRG": "Utilities",
    "UDR": "Real Estate", "JKHY": "Technology", "SYF": "Financials",
    "IPG": "Communication Services", "AZO": "Consumer Discretionary",
    "DGX": "Health Care", "INCY": "Health Care", "K": "Consumer Staples",
    "ULTA": "Consumer Discretionary", "BKR": "Energy", "PAYC": "Technology",
    "ALLE": "Industrials", "RE": "Financials", "RSG": "Industrials",
    "TRMB": "Technology", "ETR": "Utilities", "AOS": "Industrials",
    "GPC": "Consumer Discretionary", "MGM": "Consumer Discretionary",
    "EVRG": "Utilities", "EXPE": "Consumer Discretionary", "CZR": "Consumer Discretionary",
    "FANG": "Energy", "NDSN": "Technology", "RL": "Consumer Discretionary",
    "HST": "Real Estate", "BXP": "Real Estate", "LNT": "Utilities",
    "AES": "Utilities", "MTCH": "Technology", "ALGN": "Health Care",
    "ANET": "Technology", "TTWO": "Communication Services", "ENPH": "Technology",
    "JBHT": "Industrials", "ILMN": "Health Care", "SJM": "Consumer Staples",
    "KEY": "Financials", "QRVO": "Technology", "JNPR": "Technology",
    "IP": "Materials", "FOXA": "Communication Services", "NI": "Utilities",
    "SNA": "Industrials", "REG": "Real Estate", "DVN": "Energy",
    "PFG": "Financials", "KIM": "Real Estate", "PKG": "Materials",
    "MAS": "Industrials", "LDOS": "Industrials", "CINF": "Financials",
    "WYNN": "Consumer Discretionary", "BEN": "Financials", "WRK": "Materials",
    "UHS": "Health Care", "CMA": "Financials", "FFIV": "Technology",
    "BWA": "Consumer Discretionary", "SWK": "Industrials", "EMN": "Materials",
    "RHI": "Industrials", "TAP": "Consumer Staples", "AAL": "Industrials",
    "TPR": "Consumer Discretionary", "CPB": "Consumer Staples", "IVZ": "Financials",
    "ROL": "Industrials", "FDS": "Technology", "CG": "Financials",
    "FRT": "Real Estate", "CBOE": "Financials", "OMC": "Communication Services",
    "APA": "Energy", "TXT": "Industrials", "HWM": "Industrials",
    "COLB": "Financials", "NWS": "Communication Services", "NWSA": "Communication Services",
    "BF.B": "Consumer Staples", "CPAY": "Technology", "SOLV": "Health Care",
    "VICI": "Real Estate", "FSLR": "Technology", "EXPD": "Industrials",
    "CHD": "Consumer Staples", "AMCR": "Materials", "MKTX": "Financials",
    "TER": "Technology", "MPWR": "Technology", "DVA": "Health Care",
    "FOX": "Communication Services", "BALL": "Materials", "LYV": "Communication Services",
    "BLDR": "Industrials", "MRNA": "Health Care", "VTRS": "Health Care",
    "HAS": "Consumer Discretionary", "INVH": "Real Estate", "WBA": "Consumer Staples",
    "MOS": "Materials", "SYY": "Consumer Discretionary", "DE": "Industrials",
    "AXP": "Financials", "CVS": "Health Care", "GS": "Financials",
    "C": "Financials", "PLTR": "Technology", "PANW": "Technology",
    "SBAC": "Real Estate", "VRTX": "Health Care"
}

def safe_float(val):
    """Convert to float safely"""
    if val is None or val == '' or str(val).lower() in ('nan', 'none', 'nat'):
        return None
    try:
        f = float(val)
        if math.isnan(f) or math.isinf(f):
            return None
        return f
    except:
        return None


def get_simfin_data():
    """Load ALL SimFin bulk data"""
    import simfin as sf
    
    sf.set_api_key(os.getenv("SIMFIN_API_KEY", ""))
    sf.set_data_dir("/tmp/simfin_data")
    
    print("[SCREENER-DEBUG] Loading SimFin bulk data...", flush=True)
    
    # Load all data sources
    companies = sf.load_companies(market='us').reset_index()
    print(f"[SCREENER-DEBUG] Companies: {len(companies)}", flush=True)
    print(f"[SCREENER-DEBUG] Company columns: {list(companies.columns)}", flush=True)
    
    income_ttm = sf.load_income(variant='ttm', market='us', refresh_days=1).reset_index()
    print(f"[SCREENER-DEBUG] Income TTM: {len(income_ttm)}, columns: {list(income_ttm.columns)}", flush=True)
    
    balance_q = sf.load_balance(variant='quarterly', market='us', refresh_days=1).reset_index()
    print(f"[SCREENER-DEBUG] Balance Q: {len(balance_q)}, columns: {list(balance_q.columns)}", flush=True)
    
    prices = sf.load_shareprices(variant='latest', market='us', refresh_days=1).reset_index()
    print(f"[SCREENER-DEBUG] Prices: {len(prices)}, columns: {list(prices.columns)}", flush=True)
    
    # Try to load growth data
    try:
        growth = sf.load_growth(variant='quarterly', market='us', refresh_days=1).reset_index()
        print(f"[SCREENER-DEBUG] Growth: {len(growth)}, columns: {list(growth.columns)}", flush=True)
    except Exception as e:
        print(f"[SCREENER-DEBUG] Growth data not available: {e}", flush=True)
        growth = None
    
    # Try to load derived data (has margins, ratios)
    try:
        derived = sf.load_derived(variant='quarterly', market='us', refresh_days=1).reset_index()
        print(f"[SCREENER-DEBUG] Derived: {len(derived)}, columns: {list(derived.columns)}", flush=True)
    except Exception as e:
        print(f"[SCREENER-DEBUG] Derived data not available: {e}", flush=True)
        derived = None
    
    return companies, income_ttm, balance_q, prices, growth, derived


def calculate_graham_intrinsic_value(eps, book_value, aaa_bond_rate=4.4):
    """
    Graham's Formula: IV = (EPS * (8.5 + 2g) * 4.4) / Y
    Where:
    - 8.5 is the P/E for a no-growth stock
    - 2g is 2 times expected growth rate
    - 4.4 is the historical AAA bond rate
    - Y is current AAA bond rate
    
    Simplified version: IV = sqrt(22.5 * EPS * Book Value per Share)
    """
    if not eps or eps <= 0 or not book_value or book_value <= 0:
        return None
    
    # Graham Number formula
    iv = math.sqrt(22.5 * eps * book_value)
    return iv


def process_sp500_data(companies_df, income_df, balance_df, prices_df, growth_df, derived_df):
    """Process S&P 500 data with ALL metrics"""
    
    sp500_set = set([t for t in SP500_TICKERS if t in SECTOR_MAP])
    print(f"[SCREENER-DEBUG] Processing {len(sp500_set)} S&P 500 tickers with sector mapping", flush=True)
    
    # Filter to S&P 500
    companies_df = companies_df[companies_df['Ticker'].isin(sp500_set)].copy()
    print(f"[SCREENER-DEBUG] Found {len(companies_df)} companies in SimFin data", flush=True)
    
    # Get latest price per ticker
    latest_prices = prices_df.groupby('Ticker').last().reset_index()
    price_map = {}
    for _, row in latest_prices.iterrows():
        ticker = row['Ticker']
        price = safe_float(row.get('Adj. Close') or row.get('Close'))
        shares = safe_float(row.get('Shares Outstanding'))
        high_52w = safe_float(row.get('High') or row.get('52 Week High'))
        low_52w = safe_float(row.get('Low') or row.get('52 Week Low'))
        price_map[ticker] = {
            'price': price, 
            'shares': shares,
            'high_52w': high_52w,
            'low_52w': low_52w
        }
    
    results = []
    missing_data = []
    
    for ticker in sp500_set:
        try:
            # Get price data
            pdata = price_map.get(ticker, {})
            price = pdata.get('price')
            shares = pdata.get('shares')
            high_52w = pdata.get('high_52w')
            low_52w = pdata.get('low_52w')
            
            if not price or not shares or price <= 0 or shares <= 0:
                missing_data.append(f"{ticker}: no price/shares")
                continue
            
            # Fix shares if in millions
            if shares < 1_000_000:
                shares = shares * 1_000_000
            
            mktcap = price * shares
            book_value_ps = None
            
            # Get company info
            name = SECTOR_MAP.get(ticker, ticker)
            sector = SECTOR_MAP.get(ticker, "Unknown")
            
            # Try to get better name from SimFin
            comp_rows = companies_df[companies_df['Ticker'] == ticker]
            if len(comp_rows) > 0:
                comp_row = comp_rows.iloc[0]
                sf_name = comp_row.get('Company Name') or comp_row.get('Name')
                if sf_name:
                    name = sf_name
            
            # Get TTM income data
            t_inc = income_df[income_df['Ticker'] == ticker]
            net_income = revenue = gross_profit = ebitda = None
            if len(t_inc) > 0:
                inc_row = t_inc.iloc[-1]
                net_income = safe_float(inc_row.get('Net Income'))
                revenue = safe_float(inc_row.get('Revenue'))
                gross_profit = safe_float(inc_row.get('Gross Profit'))
                ebitda = safe_float(inc_row.get('EBITDA'))
            
            # Get balance sheet data
            t_bal = balance_df[balance_df['Ticker'] == ticker]
            equity = assets = total_debt = current_assets = current_liab = None
            if len(t_bal) > 0:
                bal_row = t_bal.iloc[-1]
                equity = safe_float(bal_row.get('Total Equity'))
                assets = safe_float(bal_row.get('Total Assets'))
                total_debt = safe_float(bal_row.get('Total Debt') or bal_row.get('Total Liabilities'))
                current_assets = safe_float(bal_row.get('Total Current Assets'))
                current_liab = safe_float(bal_row.get('Total Current Liabilities'))
            
            # Calculate basic ratios
            eps = net_income / shares if net_income and shares > 0 else None
            pe = price / eps if eps and eps > 0 else None
            
            # Book value per share and P/B
            if equity and equity > 0 and shares > 0:
                book_value_ps = equity / shares
                pb = price / book_value_ps
            else:
                pb = None
            
            # P/S
            ps = price / (revenue / shares) if revenue and revenue > 0 and shares > 0 else None
            
            # ROE, ROA
            roe = (net_income / equity * 100) if net_income and equity and equity > 0 else None
            roa = (net_income / assets * 100) if net_income and assets and assets > 0 else None
            
            # ROIC (Return on Invested Capital)
            roic = None
            if net_income and total_debt is not None and equity and (total_debt + equity) > 0:
                invested_capital = total_debt + equity
                roic = (net_income / invested_capital * 100)
            
            # Margins
            gross_margin = (gross_profit / revenue * 100) if gross_profit and revenue and revenue > 0 else None
            net_margin = (net_income / revenue * 100) if net_income and revenue and revenue > 0 else None
            ebitda_margin = (ebitda / revenue * 100) if ebitda and revenue and revenue > 0 else None
            
            # Debt/Equity and Current Ratio
            debt_equity = (total_debt / equity) if total_debt and equity and equity > 0 else None
            current_ratio = (current_assets / current_liab) if current_assets and current_liab and current_liab > 0 else None
            
            # Interest Coverage (if available in derived data)
            interest_cover = None
            if derived_df is not None:
                t_der = derived_df[derived_df['Ticker'] == ticker]
                if len(t_der) > 0:
                    der_row = t_der.iloc[-1]
                    interest_cover = safe_float(der_row.get('Interest Coverage'))
            
            # Beta (from companies data)
            beta = None
            if len(comp_rows) > 0:
                beta = safe_float(comp_row.get('Beta'))
            
            # Growth metrics from growth data
            rev_growth = eps_growth_1y = eps_growth_5y = None
            if growth_df is not None:
                t_growth = growth_df[growth_df['Ticker'] == ticker]
                if len(t_growth) > 0:
                    growth_row = t_growth.iloc[-1]
                    rev_growth = safe_float(growth_row.get('Revenue Growth'))
                    eps_growth_1y = safe_float(growth_row.get('EPS Growth'))
                    # 5-year growth might not be available
                    eps_growth_5y = safe_float(growth_row.get('EPS Growth (5Y)'))
            
            # PEG ratio (P/E divided by growth rate)
            peg = None
            if pe and pe > 0 and eps_growth_1y and eps_growth_1y > 0:
                peg = pe / eps_growth_1y
            
            # EV/EBITDA (simplified - using Market Cap as EV proxy if no debt data)
            ev_ebitda = None
            if ebitda and ebitda > 0:
                ev = mktcap + (total_debt or 0)  # Simplified EV
                ev_ebitda = ev / ebitda
            
            # Dividend Yield (if available)
            div_yield = None
            if derived_df is not None:
                t_der = derived_df[derived_df['Ticker'] == ticker]
                if len(t_der) > 0:
                    der_row = t_der.iloc[-1]
                    div_yield = safe_float(der_row.get('Dividend Yield'))
            
            # 52-week high/low percent from current price
            pct_from_high = ((high_52w - price) / high_52w * 100) if high_52w and high_52w > 0 else None
            pct_from_low = ((price - low_52w) / low_52w * 100) if low_52w and low_52w > 0 else None
            
            # GRAHAM ANALYSIS
            graham_iv = None
            graham_upside = None
            if eps and eps > 0 and book_value_ps and book_value_ps > 0:
                graham_iv = calculate_graham_intrinsic_value(eps, book_value_ps)
                if graham_iv and graham_iv > 0:
                    graham_upside = ((graham_iv - price) / price * 100)
            
            results.append({
                'ticker': ticker,
                'name': name,
                'sector': sector,
                'price': round(price, 2) if price else None,
                'market_cap': mktcap,
                'pe': round(pe, 2) if pe else None,
                'pb': round(pb, 2) if pb else None,
                'ps': round(ps, 2) if ps else None,
                'eps': round(eps, 2) if eps else None,
                'peg': round(peg, 2) if peg else None,
                'ev_ebitda': round(ev_ebitda, 2) if ev_ebitda else None,
                'eps_growth1': round(eps_growth_1y, 2) if eps_growth_1y else None,
                'eps_growth5': round(eps_growth_5y, 2) if eps_growth_5y else None,
                'rev_growth': round(rev_growth, 2) if rev_growth else None,
                'roe': round(roe, 2) if roe else None,
                'roa': round(roa, 2) if roa else None,
                'roic': round(roic, 2) if roic else None,
                'gross_margin': round(gross_margin, 2) if gross_margin else None,
                'net_margin': round(net_margin, 2) if net_margin else None,
                'ebitda_margin': round(ebitda_margin, 2) if ebitda_margin else None,
                'debt_equity': round(debt_equity, 2) if debt_equity else None,
                'current_ratio': round(current_ratio, 2) if current_ratio else None,
                'interest_cover': round(interest_cover, 2) if interest_cover else None,
                'beta': round(beta, 2) if beta else None,
                'div_yield': round(div_yield * 100, 2) if div_yield else None,  # Convert to %
                'week52_high': round(high_52w, 2) if high_52w else None,
                'week52_low': round(low_52w, 2) if low_52w else None,
                'pct_from_high': round(pct_from_high, 2) if pct_from_high else None,
                'pct_from_low': round(pct_from_low, 2) if pct_from_low else None,
                'graham_iv': round(graham_iv, 2) if graham_iv else None,
                'graham_upside': round(graham_upside, 2) if graham_upside else None,
            })
            
        except Exception as e:
            missing_data.append(f"{ticker}: {str(e)}")
            continue
    
    print(f"[SCREENER-DEBUG] Processed {len(results)} companies successfully", flush=True)
    if missing_data[:10]:
        print(f"[SCREENER-DEBUG] Sample missing: {missing_data[:10]}", flush=True)
    
    # Report coverage for key metrics
    metrics = ['pe', 'pb', 'ps', 'peg', 'ev_ebitda', 'eps_growth1', 'rev_growth', 
               'roe', 'roic', 'gross_margin', 'beta', 'debt_equity', 'div_yield',
               'week52_high', 'graham_iv', 'graham_upside']
    for m in metrics:
        count = sum(1 for r in results if r.get(m) is not None)
        print(f"[SCREENER-DEBUG] {m}: {count}/{len(results)}", flush=True)
    
    return results


def save_to_csv(data: list):
    """Save data to CSV file"""
    if not data:
        print("[SCREENER-DEBUG] No data to save to CSV", flush=True)
        return False
    
    try:
        # Ensure directory exists
        CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
        
        df = pd.DataFrame(data)
        df.to_csv(CSV_PATH, index=False)
        
        # Verify file was created
        if CSV_PATH.exists():
            file_size = CSV_PATH.stat().st_size
            print(f"[SCREENER-DEBUG] Saved {len(data)} companies to CSV: {CSV_PATH} ({file_size} bytes)", flush=True)
            return True
        else:
            print(f"[SCREENER-DEBUG] ERROR: CSV file not found after save", flush=True)
            return False
    except Exception as e:
        print(f"[SCREENER-DEBUG] ERROR saving CSV: {e}", exc_info=True, flush=True)
        return False


def load_from_csv() -> list:
    """Load data from CSV file"""
    if not CSV_PATH.exists():
        return []
    
    try:
        df = pd.read_csv(CSV_PATH)
        df = df.replace({np.nan: None})
        return df.to_dict('records')
    except Exception as e:
        print(f"[SCREENER-DEBUG] ERROR loading CSV: {e}", flush=True)
        return []


def save_to_database(data: list):
    """Save data to PostgreSQL database"""
    if not data:
        return
    
    db = SessionLocal()
    try:
        db.query(models.ScreenerData).delete()
        db.commit()
        
        for item in data:
            row = models.ScreenerData(**item)
            db.add(row)
        
        db.commit()
        print(f"[SCREENER-DEBUG] Saved {len(data)} companies to database", flush=True)
    except Exception as e:
        db.rollback()
        print(f"[SCREENER-DEBUG] ERROR saving to DB: {e}", flush=True)
    finally:
        db.close()


_refresh_running = False


def do_refresh_sync():
    """Synchronous refresh function"""
    global _refresh_running
    
    if _refresh_running:
        return
    
    _refresh_running = True
    print(f"[SCREENER-DEBUG] === STARTING REFRESH at {datetime.now(timezone.utc).isoformat()} ===", flush=True)
    
    try:
        companies, income, balance, prices, growth, derived = get_simfin_data()
        data = process_sp500_data(companies, income, balance, prices, growth, derived)
        
        save_to_csv(data)
        save_to_database(data)
        
        print(f"[SCREENER-DEBUG] === REFRESH COMPLETE: {len(data)} companies ===", flush=True)
        
    except Exception as e:
        print(f"[SCREENER-DEBUG] === REFRESH FAILED: {e} ===", exc_info=True, flush=True)
    finally:
        _refresh_running = False


# Auth helper
from fastapi.security import OAuth2PasswordBearer
oauth2_scheme_optional = OAuth2PasswordBearer(tokenUrl="auth/login", auto_error=False)

def get_optional_user(token: Optional[str] = Depends(oauth2_scheme_optional), db: Session = Depends(get_db)) -> Optional[models.User]:
    if not token:
        return None
    try:
        return auth.get_current_user(token, db)
    except:
        return None


# API Endpoints
@router.get("/stocks")
def get_screener_stocks(
    db: Session = Depends(get_db),
    background_tasks: BackgroundTasks = None,
    current_user: Optional[models.User] = Depends(get_optional_user)
):
    """Get all S&P 500 stocks with ALL metrics"""
    
    data = load_from_csv()
    source = "csv"
    
    if not data:
        print("[SCREENER-DEBUG] CSV empty, falling back to DB", flush=True)
        db_rows = db.query(models.ScreenerData).order_by(models.ScreenerData.market_cap.desc().nullslast()).all()
        data = [{
            "ticker": r.ticker, "name": r.name, "sector": r.sector,
            "price": r.price, "market_cap": r.market_cap,
            "pe": r.pe, "pb": r.pb, "ps": r.ps, "eps": r.eps,
            "peg": getattr(r, 'peg', None), "ev_ebitda": getattr(r, 'ev_ebitda', None),
            "eps_growth1": getattr(r, 'eps_growth1', None),
            "eps_growth5": getattr(r, 'eps_growth5', None),
            "rev_growth": getattr(r, 'rev_growth', None),
            "roe": r.roe, "roa": r.roa, "roic": getattr(r, 'roic', None),
            "gross_margin": getattr(r, 'gross_margin', None),
            "net_margin": getattr(r, 'net_margin', None),
            "ebitda_margin": getattr(r, 'ebitda_margin', None),
            "debt_equity": r.debt_equity, "current_ratio": r.current_ratio,
            "interest_cover": getattr(r, 'interest_cover', None),
            "beta": r.beta, "div_yield": getattr(r, 'div_yield', None),
            "week52_high": getattr(r, 'week52_high', None),
            "week52_low": getattr(r, 'week52_low', None),
            "pct_from_high": getattr(r, 'pct_from_high', None),
            "pct_from_low": getattr(r, 'pct_from_low', None),
            "graham_iv": getattr(r, 'graham_iv', None),
            "graham_upside": getattr(r, 'graham_upside', None),
        } for r in db_rows]
        source = "db"
    
    if not data and not _refresh_running:
        if background_tasks:
            background_tasks.add_task(do_refresh_sync)
        return {"stocks": [], "count": 0, "cached": False, "refreshing": True, 
                "message": "Loading S&P 500 data..."}
    
    return {"stocks": data, "count": len(data), "cached": True, 
            "refreshing": _refresh_running, "source": source}


@router.post("/refresh")
def trigger_refresh(background_tasks: BackgroundTasks, current_user: Optional[models.User] = Depends(get_optional_user)):
    if _refresh_running:
        return {"status": "already_running"}
    background_tasks.add_task(do_refresh_sync)
    return {"status": "started"}


@router.get("/refresh/status")
def refresh_status(current_user: Optional[models.User] = Depends(get_optional_user)):
    csv_exists = CSV_PATH.exists()
    csv_rows = 0
    
    if csv_exists:
        try:
            df = pd.read_csv(CSV_PATH)
            csv_rows = len(df)
        except:
            pass
    
    db_count = 0
    try:
        db = SessionLocal()
        db_count = db.query(models.ScreenerData).count()
        db.close()
    except:
        pass
    
    return {
        "running": _refresh_running,
        "csv_exists": csv_exists,
        "csv_rows": csv_rows,
        "db_count": db_count,
        "status": "syncing" if _refresh_running else ("ready" if (csv_rows > 0 or db_count > 0) else "empty")
    }


@router.get("/sectors")
def get_sectors(db: Session = Depends(get_db), current_user: Optional[models.User] = Depends(get_optional_user)):
    if CSV_PATH.exists():
        try:
            df = pd.read_csv(CSV_PATH)
            sectors = sorted(df['sector'].dropna().unique())
            return {"sectors": [s for s in sectors if s and s != "Unknown"]}
        except:
            pass
    
    rows = db.query(models.ScreenerData.sector).distinct().all()
    return {"sectors": sorted([r[0] for r in rows if r[0] and r[0] != "Unknown"])}


# Saved screeners
class ScreenerSaveRequest(BaseModel):
    name: str
    filters: dict
    columns: list

@router.get("/saved")
def get_saved_screeners(db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    rows = db.query(models.SavedScreener).filter(models.SavedScreener.user_id == current_user.id).order_by(models.SavedScreener.created_at.desc()).all()
    return [{"id": s.id, "name": s.name, "filters": json.loads(s.filters) if s.filters else {},
             "columns": json.loads(s.columns) if s.columns else []} for s in rows]

@router.post("/saved")
def save_screener(payload: ScreenerSaveRequest, db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    s = models.SavedScreener(user_id=current_user.id, name=payload.name,
                             filters=json.dumps(payload.filters), columns=json.dumps(payload.columns))
    db.add(s)
    db.commit()
    db.refresh(s)
    return {"id": s.id, "name": s.name}

@router.delete("/saved/{screener_id}")
def delete_screener(screener_id: int, db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    s = db.query(models.SavedScreener).filter(models.SavedScreener.id == screener_id, models.SavedScreener.user_id == current_user.id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Not found")
    db.delete(s)
    db.commit()
    return {"deleted": True}
