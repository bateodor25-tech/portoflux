"""
Screener Router — Complete S&P 500 with ALL metrics + Calculated fields
"""

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy.orm import Session
import os, time, math, json, logging
from typing import Optional, Dict, List
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import numpy as np

import models, auth
from database import get_db, SessionLocal

router = APIRouter(prefix="/screener", tags=["Screener"])
logger = logging.getLogger(__name__)

CSV_PATH = Path("/tmp/screener_data.csv")

# Complete S&P 500 with sectors
SP500_TICKERS = list(set([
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
    "VRTX"
]))

# Sector mapping
SECTOR_MAP = {
    "AAPL": "Technology", "MSFT": "Technology", "GOOGL": "Communication Services",
    "GOOG": "Communication Services", "AMZN": "Consumer Discretionary",
    "NVDA": "Technology", "META": "Communication Services", "TSLA": "Consumer Discretionary",
    "AVGO": "Technology", "BRK.B": "Financials", "WMT": "Consumer Staples",
    "LLY": "Health Care", "JPM": "Financials", "V": "Financials", "UNH": "Health Care",
    "XOM": "Energy", "MA": "Financials", "PG": "Consumer Staples", "JNJ": "Health Care",
    "HD": "Consumer Discretionary", "COST": "Consumer Staples", "ABBV": "Health Care",
    "BAC": "Financials", "KO": "Consumer Staples", "MRK": "Health Care", "CVX": "Energy",
    "PEP": "Consumer Staples", "ADBE": "Technology", "WFC": "Financials", "TMO": "Health Care",
    "CSCO": "Technology", "ACN": "Technology", "ABT": "Health Care", "MCD": "Consumer Discretionary",
    "CRM": "Technology", "LIN": "Materials", "NKE": "Consumer Discretionary",
    "DIS": "Communication Services", "TXN": "Technology", "VZ": "Communication Services",
    "NEE": "Utilities", "PM": "Consumer Staples", "RTX": "Industrials", "HON": "Industrials",
    "BMY": "Health Care", "QCOM": "Technology", "UNP": "Industrials", "LOW": "Consumer Discretionary",
    "SPGI": "Financials", "IBM": "Technology", "UPS": "Industrials", "INTC": "Technology",
    "GS": "Financials", "LMT": "Industrials", "AMGN": "Health Care", "ELV": "Health Care",
    "CAT": "Industrials", "SYK": "Health Care", "AMAT": "Technology", "T": "Communication Services",
    "BLK": "Financials", "GILD": "Health Care", "PLD": "Real Estate", "DUK": "Utilities",
    "MDT": "Health Care", "BA": "Industrials", "AXP": "Financials", "GE": "Industrials",
    "NOW": "Technology", "ISRG": "Health Care", "PFE": "Health Care", "MS": "Financials",
    "VRTX": "Health Care", "REGN": "Health Care", "SO": "Utilities", "MMC": "Financials",
    "ZTS": "Health Care", "CCI": "Real Estate", "BSX": "Health Care", "SLB": "Energy",
    "HUM": "Health Care", "MO": "Consumer Staples", "F": "Consumer Discretionary",
    "ETN": "Industrials", "CI": "Health Care", "MU": "Technology", "C": "Financials",
    "APD": "Materials", "ICE": "Financials", "PGR": "Financials", "TGT": "Consumer Discretionary",
    "PNC": "Financials", "TJX": "Consumer Discretionary", "USB": "Financials",
    "ITW": "Industrials", "CB": "Financials", "MDLZ": "Consumer Staples",
    "CL": "Consumer Staples", "CME": "Financials", "NSC": "Industrials", "ADP": "Technology",
    "ECL": "Materials", "GM": "Consumer Discretionary", "EW": "Health Care",
    "AON": "Financials", "BDX": "Health Care", "MNST": "Consumer Staples",
    "CSX": "Industrials", "AIG": "Financials", "EMR": "Industrials", "WM": "Industrials",
    "MET": "Financials", "COF": "Financials", "AJG": "Financials", "ROP": "Industrials",
    "HCA": "Health Care", "MCO": "Financials", "FCX": "Materials", "PSA": "Real Estate",
    "SCHW": "Financials", "FDX": "Industrials", "NOC": "Industrials", "OXY": "Energy",
    "TFC": "Financials", "TRV": "Financials", "STZ": "Consumer Staples", "AEP": "Utilities",
    "MSI": "Technology", "DXCM": "Health Care", "D": "Utilities", "MAR": "Consumer Discretionary",
    "NEM": "Materials", "GPN": "Technology", "KMI": "Energy", "HSY": "Consumer Staples",
    "IDXX": "Health Care", "EXC": "Utilities", "KHC": "Consumer Staples", "LHX": "Industrials",
    "WELL": "Real Estate", "PEG": "Utilities", "YUM": "Consumer Discretionary",
    "PCAR": "Industrials", "CTVA": "Materials", "ROST": "Consumer Discretionary",
    "HLT": "Consumer Discretionary", "CNC": "Health Care", "VLO": "Energy",
    "ED": "Utilities", "SRE": "Utilities", "AVB": "Real Estate", "WEC": "Utilities",
    "KR": "Consumer Staples", "GIS": "Consumer Staples", "VST": "Utilities",
    "CAG": "Consumer Staples", "MCK": "Health Care", "WAB": "Industrials",
    "DHI": "Consumer Discretionary", "BIIB": "Health Care", "AMP": "Financials",
    "PPG": "Materials", "GLW": "Technology", "APTV": "Consumer Discretionary",
    "LYB": "Materials", "CPRT": "Industrials", "EBAY": "Consumer Discretionary",
    "IFF": "Materials", "WBD": "Communication Services", "MTD": "Health Care",
    "WAT": "Health Care", "STT": "Financials", "HES": "Energy", "CDW": "Technology",
    "KEYS": "Technology", "NUE": "Materials", "FITB": "Financials", "DAL": "Industrials",
    "WY": "Real Estate", "VRSN": "Technology", "WST": "Health Care", "TFX": "Health Care",
    "HPE": "Technology", "EQR": "Real Estate", "DOV": "Industrials", "OKE": "Energy",
    "CCL": "Consumer Discretionary", "HPQ": "Technology", "PCG": "Utilities",
    "VTR": "Real Estate", "AEE": "Utilities", "VRSK": "Industrials", "AWK": "Utilities",
    "WDC": "Technology", "WRB": "Financials", "BAX": "Health Care", "EXR": "Real Estate",
    "FE": "Utilities", "CNP": "Utilities", "HBAN": "Financials", "IRM": "Real Estate",
    "LUV": "Industrials", "RF": "Financials", "ATO": "Utilities", "HOLX": "Health Care",
    "NTRS": "Financials", "TYL": "Technology", "NVR": "Consumer Discretionary",
    "PPL": "Utilities", "MKC": "Consumer Staples", "CMS": "Utilities", "DTE": "Utilities",
    "ES": "Utilities", "FAST": "Industrials", "CTAS": "Industrials", "CDNS": "Technology",
    "DRI": "Consumer Discretionary", "PHM": "Consumer Discretionary", "RJF": "Financials",
    "TDG": "Industrials", "VMC": "Materials", "NDAQ": "Financials",
    "BBY": "Consumer Discretionary", "CEG": "Utilities", "EIX": "Utilities",
    "LH": "Health Care", "GRMN": "Technology", "LRCX": "Technology",
    "KMX": "Consumer Discretionary", "LW": "Consumer Staples", "CPT": "Real Estate",
    "RCL": "Consumer Discretionary", "CLX": "Consumer Staples", "EFX": "Industrials",
    "CFG": "Financials", "EPAM": "Technology", "HIG": "Financials", "MRO": "Energy",
    "NRG": "Utilities", "UDR": "Real Estate", "JKHY": "Technology", "SYF": "Financials",
    "IPG": "Communication Services", "AZO": "Consumer Discretionary", "DGX": "Health Care",
    "INCY": "Health Care", "K": "Consumer Staples", "ULTA": "Consumer Discretionary",
    "BKR": "Energy", "PAYC": "Technology", "ALLE": "Industrials", "RE": "Financials",
    "RSG": "Industrials", "TRMB": "Technology", "ETR": "Utilities", "AOS": "Industrials",
    "GPC": "Consumer Discretionary", "MGM": "Consumer Discretionary", "EVRG": "Utilities",
    "EXPE": "Consumer Discretionary", "CZR": "Consumer Discretionary", "FANG": "Energy",
    "NDSN": "Technology", "RL": "Consumer Discretionary", "HST": "Real Estate",
    "BXP": "Real Estate", "LNT": "Utilities", "AES": "Utilities", "MTCH": "Technology",
    "ALGN": "Health Care", "ANET": "Technology", "TTWO": "Communication Services",
    "ENPH": "Technology", "JBHT": "Industrials", "ILMN": "Health Care",
    "SJM": "Consumer Staples", "KEY": "Financials", "QRVO": "Technology",
    "JNPR": "Technology", "IP": "Materials", "FOXA": "Communication Services",
    "NI": "Utilities", "SNA": "Industrials", "REG": "Real Estate", "DVN": "Energy",
    "PFG": "Financials", "KIM": "Real Estate", "PKG": "Materials", "MAS": "Industrials",
    "LDOS": "Industrials", "CINF": "Financials", "WYNN": "Consumer Discretionary",
    "BEN": "Financials", "WRK": "Materials", "UHS": "Health Care", "CMA": "Financials",
    "FFIV": "Technology", "BWA": "Consumer Discretionary", "SWK": "Industrials",
    "EMN": "Materials", "RHI": "Industrials", "TAP": "Consumer Staples",
    "AAL": "Industrials", "TPR": "Consumer Discretionary", "CPB": "Consumer Staples",
    "IVZ": "Financials", "ROL": "Industrials", "FDS": "Technology", "CG": "Financials",
    "FRT": "Real Estate", "CBOE": "Financials", "OMC": "Communication Services",
    "APA": "Energy", "TXT": "Industrials", "HWM": "Industrials", "COLB": "Financials",
    "NWS": "Communication Services", "NWSA": "Communication Services",
    "BF.B": "Consumer Staples", "CPAY": "Technology", "SOLV": "Health Care",
    "VICI": "Real Estate", "FSLR": "Technology", "EXPD": "Industrials",
    "CHD": "Consumer Staples", "AMCR": "Materials", "MKTX": "Financials",
    "TER": "Technology", "MPWR": "Technology", "DVA": "Health Care",
    "FOX": "Communication Services", "BALL": "Materials", "LYV": "Communication Services",
    "BLDR": "Industrials", "MRNA": "Health Care", "VTRS": "Health Care",
    "HAS": "Consumer Discretionary", "INVH": "Real Estate", "WBA": "Consumer Staples",
    "MOS": "Materials", "SYY": "Consumer Discretionary", "DE": "Industrials",
    "CVS": "Health Care", "PLTR": "Technology", "PANW": "Technology", "SBAC": "Real Estate"
}


def safe_float(val):
    if val is None or val == '' or str(val).lower() in ('nan', 'none', 'nat'):
        return None
    try:
        f = float(val)
        if math.isnan(f) or math.isinf(f):
            return None
        return f
    except:
        return None


def calculate_graham_iv(eps, book_value_ps):
    """Graham Intrinsic Value = sqrt(22.5 * EPS * Book Value per Share)"""
    if not eps or eps <= 0 or not book_value_ps or book_value_ps <= 0:
        return None
    return math.sqrt(22.5 * eps * book_value_ps)


def get_simfin_data():
    """Load all SimFin bulk data with more sources"""
    import simfin as sf
    
    sf.set_api_key(os.getenv("SIMFIN_API_KEY", ""))
    sf.set_data_dir("/tmp/simfin_data")
    
    print("[SCREENER-DEBUG] Loading SimFin bulk data...", flush=True)
    
    # Core data
    companies = sf.load_companies(market='us').reset_index()
    print(f"[SCREENER-DEBUG] Companies: {len(companies)}, cols: {list(companies.columns)}", flush=True)
    
    # Try to get company info with beta
    try:
        companies_full = sf.load_companies_info(market='us').reset_index()
        print(f"[SCREENER-DEBUG] Companies Info: {len(companies_full)}, cols: {list(companies_full.columns)}", flush=True)
    except:
        companies_full = None
    
    # Multiple income variants
    income_ttm = sf.load_income(variant='ttm', market='us', refresh_days=1).reset_index()
    print(f"[SCREENER-DEBUG] Income TTM: {len(income_ttm)}", flush=True)
    
    # Try quarterly for more recent data
    income_q = sf.load_income(variant='quarterly', market='us', refresh_days=1).reset_index()
    print(f"[SCREENER-DEBUG] Income Q: {len(income_q)}, cols: {list(income_q.columns)[:10]}...", flush=True)
    
    # Balance sheets
    balance_q = sf.load_balance(variant='quarterly', market='us', refresh_days=1).reset_index()
    print(f"[SCREENER-DEBUG] Balance Q: {len(balance_q)}", flush=True)
    
    # Prices with more history for 52-week
    prices_latest = sf.load_shareprices(variant='latest', market='us', refresh_days=1).reset_index()
    print(f"[SCREENER-DEBUG] Prices Latest: {len(prices_latest)}", flush=True)
    
    # Try daily for 52-week data
    try:
        prices_daily = sf.load_shareprices(variant='daily', market='us', refresh_days=1).reset_index()
        print(f"[SCREENER-DEBUG] Prices Daily: {len(prices_daily)}, cols: {list(prices_daily.columns)}", flush=True)
    except:
        prices_daily = None
    
    # Cash flow for more metrics
    try:
        cashflow = sf.load_cashflow(variant='ttm', market='us', refresh_days=1).reset_index()
        print(f"[SCREENER-DEBUG] Cashflow TTM: {len(cashflow)}, cols: {list(cashflow.columns)}", flush=True)
    except Exception as e:
        cashflow = None
        print(f"[SCREENER-DEBUG] Cashflow not available: {e}", flush=True)
    
    return {
        'companies': companies,
        'companies_full': companies_full,
        'income_ttm': income_ttm,
        'income_q': income_q,
        'balance_q': balance_q,
        'prices_latest': prices_latest,
        'prices_daily': prices_daily,
        'cashflow': cashflow
    }


def process_sp500_data(data_dict: Dict) -> List[Dict]:
    """Process S&P 500 with ALL calculated metrics"""
    
    companies = data_dict['companies']
    companies_full = data_dict.get('companies_full')
    income_ttm = data_dict['income_ttm']
    income_q = data_dict['income_q']
    balance_q = data_dict['balance_q']
    prices_latest = data_dict['prices_latest']
    prices_daily = data_dict.get('prices_daily')
    cashflow = data_dict.get('cashflow')
    
    # Filter to S&P 500
    sp500_in_db = companies[companies['Ticker'].isin(SP500_TICKERS)]['Ticker'].unique()
    print(f"[SCREENER-DEBUG] Found {len(sp500_in_db)} S&P 500 tickers in SimFin", flush=True)
    
    # Build price map with 52-week high/low calculation
    price_map = {}
    if prices_daily is not None and len(prices_daily) > 0:
        # Calculate 52-week high/low from daily prices
        one_year_ago = pd.Timestamp.now() - pd.DateOffset(days=365)
        recent_prices = prices_daily[prices_daily['Date'] >= one_year_ago]
        
        for ticker in sp500_in_db:
            ticker_prices = recent_prices[recent_prices['Ticker'] == ticker]
            if len(ticker_prices) > 0:
                latest = ticker_prices.iloc[-1]
                price_map[ticker] = {
                    'price': safe_float(latest.get('Adj. Close') or latest.get('Close')),
                    'shares': safe_float(latest.get('Shares Outstanding')),
                    'high_52w': safe_float(ticker_prices['Adj. Close'].max()),
                    'low_52w': safe_float(ticker_prices['Adj. Close'].min())
                }
    
    # Fallback to latest prices if daily not available
    if not price_map:
        latest_prices = prices_latest.groupby('Ticker').last().reset_index()
        for _, row in latest_prices.iterrows():
            ticker = row['Ticker']
            if ticker in sp500_in_db:
                price_map[ticker] = {
                    'price': safe_float(row.get('Adj. Close') or row.get('Close')),
                    'shares': safe_float(row.get('Shares Outstanding')),
                    'high_52w': safe_float(row.get('High') or row.get('52 Week High')),
                    'low_52w': safe_float(row.get('Low') or row.get('52 Week Low'))
                }
    
    results = []
    missing_reasons = []
    
    for ticker in sp500_in_db:
        try:
            # Price data
            pdata = price_map.get(ticker, {})
            price = pdata.get('price')
            shares = pdata.get('shares')
            high_52w = pdata.get('high_52w')
            low_52w = pdata.get('low_52w')
            
            if not price or price <= 0 or not shares or shares <= 0:
                missing_reasons.append(f"{ticker}: no valid price/shares")
                continue
            
            if shares < 1_000_000:
                shares = shares * 1_000_000
            
            mktcap = price * shares
            
            # Company info
            comp_row = companies[companies['Ticker'] == ticker].iloc[0]
            name = comp_row.get('Company Name') or comp_row.get('Name') or ticker
            sector = SECTOR_MAP.get(ticker, "Unknown")
            
            # Beta from companies_full if available
            beta = None
            if companies_full is not None:
                beta_rows = companies_full[companies_full['Ticker'] == ticker]
                if len(beta_rows) > 0:
                    beta = safe_float(beta_rows.iloc[0].get('Beta'))
            if beta is None:
                beta = safe_float(comp_row.get('Beta'))
            
            # Income data - TTM preferred, fallback to quarterly sum
            t_inc = income_ttm[income_ttm['Ticker'] == ticker]
            if len(t_inc) > 0:
                inc_row = t_inc.iloc[-1]
                revenue = safe_float(inc_row.get('Revenue'))
                net_income = safe_float(inc_row.get('Net Income'))
                gross_profit = safe_float(inc_row.get('Gross Profit'))
                operating_income = safe_float(inc_row.get('Operating Income'))
                interest_expense = safe_float(inc_row.get('Interest Expense'))
                ebitda = safe_float(inc_row.get('EBITDA'))
            else:
                # Sum last 4 quarters
                t_inc_q = income_q[income_q['Ticker'] == ticker].tail(4)
                if len(t_inc_q) > 0:
                    revenue = safe_float(t_inc_q['Revenue'].sum())
                    net_income = safe_float(t_inc_q['Net Income'].sum())
                    gross_profit = safe_float(t_inc_q['Gross Profit'].sum())
                    operating_income = safe_float(t_inc_q['Operating Income'].sum())
                    interest_expense = safe_float(t_inc_q['Interest Expense'].sum())
                    ebitda = safe_float(t_inc_q['EBITDA'].sum())
                else:
                    missing_reasons.append(f"{ticker}: no income data")
                    continue
            
            # Balance sheet data
            t_bal = balance_q[balance_q['Ticker'] == ticker]
            if len(t_bal) == 0:
                missing_reasons.append(f"{ticker}: no balance data")
                continue
            
            bal_row = t_bal.iloc[-1]
            equity = safe_float(bal_row.get('Total Equity'))
            assets = safe_float(bal_row.get('Total Assets'))
            total_debt = safe_float(bal_row.get('Total Debt') or bal_row.get('Total Liabilities'))
            current_assets = safe_float(bal_row.get('Total Current Assets'))
            current_liab = safe_float(bal_row.get('Total Current Liabilities'))
            cash = safe_float(bal_row.get('Cash & Cash Equivalents') or bal_row.get('Cash'))
            
            # Calculate all metrics
            eps = net_income / shares if net_income and shares > 0 else None
            book_value_ps = equity / shares if equity and shares > 0 else None
            
            # Price ratios
            pe = price / eps if eps and eps > 0 else None
            pb = price / book_value_ps if book_value_ps and book_value_ps > 0 else None
            ps = price / (revenue / shares) if revenue and revenue > 0 and shares > 0 else None
            
            # Profitability ratios
            roe = (net_income / equity * 100) if net_income and equity and equity > 0 else None
            roa = (net_income / assets * 100) if net_income and assets and assets > 0 else None
            
            # ROIC = EBIT * (1 - tax_rate) / (Debt + Equity - Cash)
            # Simplified: Operating Income / (Total Debt + Equity)
            roic = None
            if operating_income and operating_income > 0 and total_debt is not None and equity:
                invested_capital = total_debt + equity - (cash or 0)
                if invested_capital > 0:
                    roic = (operating_income / invested_capital * 100)
            
            # Margins
            gross_margin = (gross_profit / revenue * 100) if gross_profit and revenue and revenue > 0 else None
            net_margin = (net_income / revenue * 100) if net_income and revenue and revenue > 0 else None
            ebitda_margin = (ebitda / revenue * 100) if ebitda and revenue and revenue > 0 else None
            
            # Financial health
            debt_equity = (total_debt / equity) if total_debt and equity and equity > 0 else None
            current_ratio = (current_assets / current_liab) if current_assets and current_liab and current_liab > 0 else None
            
            # Interest Coverage = Operating Income / Interest Expense
            interest_cover = None
            if operating_income and interest_expense and interest_expense > 0:
                interest_cover = operating_income / interest_expense
            
            # EV/EBITDA calculation
            ev_ebitda = None
            if ebitda and ebitda > 0 and total_debt is not None and cash is not None:
                enterprise_value = mktcap + total_debt - cash
                ev_ebitda = enterprise_value / ebitda
            
            # 52-week percentages
            pct_from_high = ((high_52w - price) / high_52w * 100) if high_52w and high_52w > 0 else None
            pct_from_low = ((price - low_52w) / low_52w * 100) if low_52w and low_52w > 0 else None
            
            # Growth estimates - try to calculate from historical data
            # Get EPS from 4 quarters ago vs current for growth
            t_inc_q = income_q[income_q['Ticker'] == ticker]
            eps_growth1 = None
            if len(t_inc_q) >= 4:
                recent_4q = t_inc_q.tail(4)['Net Income'].sum()
                prior_4q = t_inc_q.tail(8).head(4)['Net Income'].sum() if len(t_inc_q) >= 8 else None
                if prior_4q and prior_4q > 0:
                    eps_growth1 = ((recent_4q - prior_4q) / prior_4q * 100)
            
            # PEG Ratio = PE / Growth Rate
            peg = None
            if pe and pe > 0 and eps_growth1 and eps_growth1 > 0:
                peg = pe / eps_growth1
            elif pe and pe > 0 and eps_growth1 and eps_growth1 < 0:
                # Negative growth - set PEG to a high value or None
                peg = None
            
            # Dividend yield - try to get from cashflow
            div_yield = None
            if cashflow is not None:
                t_cf = cashflow[cashflow['Ticker'] == ticker]
                if len(t_cf) > 0:
                    dividends = safe_float(t_cf.iloc[-1].get('Dividends Paid'))
                    if dividends and dividends > 0:
                        # dividends is negative in cash flow, convert to positive
                        div_per_share = abs(dividends) / shares
                        div_yield = (div_per_share / price * 100)
            
            # GRAHAM ANALYSIS
            graham_iv = calculate_graham_iv(eps, book_value_ps)
            graham_upside = ((graham_iv - price) / price * 100) if graham_iv and price > 0 else None
            
            results.append({
                'ticker': ticker,
                'name': name,
                'sector': sector,
                'price': round(price, 2),
                'market_cap': mktcap,
                'pe': round(pe, 2) if pe else None,
                'pb': round(pb, 2) if pb else None,
                'ps': round(ps, 2) if ps else None,
                'peg': round(peg, 2) if peg else None,
                'eps': round(eps, 2) if eps else None,
                'ev_ebitda': round(ev_ebitda, 2) if ev_ebitda else None,
                'eps_growth1': round(eps_growth1, 2) if eps_growth1 else None,
                'rev_growth': None,  # Will add from growth data if available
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
                'div_yield': round(div_yield, 2) if div_yield else None,
                'week52_high': round(high_52w, 2) if high_52w else None,
                'week52_low': round(low_52w, 2) if low_52w else None,
                'pct_from_high': round(pct_from_high, 2) if pct_from_high else None,
                'pct_from_low': round(pct_from_low, 2) if pct_from_low else None,
                'graham_iv': round(graham_iv, 2) if graham_iv else None,
                'graham_upside': round(graham_upside, 2) if graham_upside else None,
            })
            
        except Exception as e:
            missing_reasons.append(f"{ticker}: {str(e)[:50]}")
            continue
    
    print(f"[SCREENER-DEBUG] Processed {len(results)} companies", flush=True)
    if missing_reasons[:5]:
        print(f"[SCREENER-DEBUG] Sample issues: {missing_reasons[:5]}", flush=True)
    
    # Report metric coverage
    metrics_report = {}
    for key in ['pe', 'pb', 'ps', 'peg', 'ev_ebitda', 'eps_growth1', 'roe', 'roic', 
                'gross_margin', 'ebitda_margin', 'debt_equity', 'interest_cover', 
                'beta', 'div_yield', 'graham_iv', 'graham_upside']:
        count = sum(1 for r in results if r.get(key) is not None)
        metrics_report[key] = count
    
    print(f"[SCREENER-DEBUG] Coverage: {metrics_report}", flush=True)
    
    return results


def save_to_csv(data: list) -> bool:
    """Save data to CSV"""
    if not data:
        return False
    try:
        CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
        df = pd.DataFrame(data)
        df.to_csv(CSV_PATH, index=False)
        return CSV_PATH.exists()
    except Exception as e:
        print(f"[SCREENER-DEBUG] CSV save error: {e}", flush=True)
        return False


def load_from_csv() -> list:
    if not CSV_PATH.exists():
        return []
    try:
        df = pd.read_csv(CSV_PATH)
        df = df.replace({np.nan: None})
        return df.to_dict('records')
    except:
        return []


def save_to_database(data: list):
    if not data:
        return
    db = SessionLocal()
    try:
        db.query(models.ScreenerData).delete()
        db.commit()
        for item in data:
            db.add(models.ScreenerData(**item))
        db.commit()
    except Exception as e:
        db.rollback()
        print(f"[SCREENER-DEBUG] DB error: {e}", flush=True)
    finally:
        db.close()


_refresh_running = False


def do_refresh_sync():
    global _refresh_running
    if _refresh_running:
        return
    
    _refresh_running = True
    print(f"[SCREENER-DEBUG] === REFRESH START {datetime.now(timezone.utc).isoformat()} ===", flush=True)
    
    try:
        data_dict = get_simfin_data()
        results = process_sp500_data(data_dict)
        
        save_to_csv(results)
        save_to_database(results)
        
        print(f"[SCREENER-DEBUG] === REFRESH COMPLETE: {len(results)} companies ===", flush=True)
    except Exception as e:
        print(f"[SCREENER-DEBUG] === REFRESH ERROR: {e} ===", exc_info=True, flush=True)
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
    data = load_from_csv()
    source = "csv"
    
    if not data:
        db_rows = db.query(models.ScreenerData).order_by(models.ScreenerData.market_cap.desc().nullslast()).all()
        data = [{k: getattr(r, k, None) for k in r.__dict__ if not k.startswith('_')} for r in db_rows]
        source = "db"
    
    if not data and not _refresh_running:
        if background_tasks:
            background_tasks.add_task(do_refresh_sync)
        return {"stocks": [], "count": 0, "cached": False, "refreshing": True, "message": "Loading S&P 500..."}
    
    return {"stocks": data, "count": len(data), "cached": True, "refreshing": _refresh_running, "source": source}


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
            csv_rows = len(pd.read_csv(CSV_PATH))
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
            sectors = sorted([s for s in df['sector'].dropna().unique() if s and s != "Unknown"])
            return {"sectors": sectors}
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
    return [{"id": s.id, "name": s.name, "filters": json.loads(s.filters) if s.filters else {}, "columns": json.loads(s.columns) if s.columns else []} for s in rows]

@router.post("/saved")
def save_screener(payload: ScreenerSaveRequest, db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    s = models.SavedScreener(user_id=current_user.id, name=payload.name, filters=json.dumps(payload.filters), columns=json.dumps(payload.columns))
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
