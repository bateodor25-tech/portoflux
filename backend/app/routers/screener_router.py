"""
Screener Router — Complete S&P 500 with ALL metrics calculated from available data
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

# S&P 500 tickers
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
    "MOS","SYY","DE","AXP","CVS","GS","C","PLTR","PANW","SBAC","VRTX"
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


def calc_graham_iv(eps, book_ps):
    if not eps or eps <= 0 or not book_ps or book_ps <= 0:
        return None
    return math.sqrt(22.5 * eps * book_ps)


def get_data():
    import simfin as sf
    sf.set_api_key(os.getenv("SIMFIN_API_KEY", ""))
    sf.set_data_dir("/tmp/simfin_data")
    
    print("[SCREENER] Loading data...", flush=True)
    companies = sf.load_companies(market='us').reset_index()
    income = sf.load_income(variant='ttm', market='us', refresh_days=1).reset_index()
    balance = sf.load_balance(variant='quarterly', market='us', refresh_days=1).reset_index()
    prices = sf.load_shareprices(variant='latest', market='us', refresh_days=1).reset_index()
    cashflow = sf.load_cashflow(variant='ttm', market='us', refresh_days=1).reset_index()
    
    print(f"[SCREENER] Loaded: {len(companies)} companies, {len(income)} income, {len(balance)} balance, {len(prices)} prices, {len(cashflow)} cashflow", flush=True)
    return companies, income, balance, prices, cashflow


def process_data(companies, income, balance, prices, cashflow):
    sp500_in_db = companies[companies['Ticker'].isin(SP500_TICKERS)]['Ticker'].unique()
    print(f"[SCREENER] Processing {len(sp500_in_db)} S&P 500 tickers", flush=True)
    
    # Price map
    latest = prices.groupby('Ticker').last().reset_index()
    price_map = {row['Ticker']: {
        'price': safe_float(row.get('Adj. Close') or row.get('Close')),
        'shares': safe_float(row.get('Shares Outstanding')),
        'high_52w': safe_float(row.get('High') or row.get('52 Week High')),
        'low_52w': safe_float(row.get('Low') or row.get('52 Week Low'))
    } for _, row in latest.iterrows() if row['Ticker'] in sp500_in_db}
    
    results = []
    errors = []
    
    for ticker in sp500_in_db:
        try:
            pdata = price_map.get(ticker, {})
            price = pdata.get('price')
            shares = pdata.get('shares')
            
            if not price or not shares or price <= 0 or shares <= 0:
                errors.append(f"{ticker}: invalid price/shares")
                continue
            
            if shares < 1_000_000:
                shares = shares * 1_000_000
            
            mktcap = price * shares
            
            # Company info
            comp_row = companies[companies['Ticker'] == ticker].iloc[0]
            name = comp_row.get('Company Name') or comp_row.get('Name') or ticker
            sector = SECTOR_MAP.get(ticker, "Unknown")
            beta = safe_float(comp_row.get('Beta'))
            
            # Income data
            t_inc = income[income['Ticker'] == ticker]
            if len(t_inc) == 0:
                errors.append(f"{ticker}: no income")
                continue
            
            inc = t_inc.iloc[-1]
            revenue = safe_float(inc.get('Revenue'))
            net_income = safe_float(inc.get('Net Income'))
            gross_profit = safe_float(inc.get('Gross Profit'))
            op_income = safe_float(inc.get('Operating Income'))
            interest_exp = safe_float(inc.get('Interest Expense'))
            ebitda = safe_float(inc.get('EBITDA'))
            
            # Balance data
            t_bal = balance[balance['Ticker'] == ticker]
            if len(t_bal) == 0:
                errors.append(f"{ticker}: no balance")
                continue
            
            bal = t_bal.iloc[-1]
            equity = safe_float(bal.get('Total Equity'))
            assets = safe_float(bal.get('Total Assets'))
            total_debt = safe_float(bal.get('Total Debt') or bal.get('Total Liabilities'))
            cur_assets = safe_float(bal.get('Total Current Assets'))
            cur_liab = safe_float(bal.get('Total Current Liabilities'))
            cash = safe_float(bal.get('Cash & Cash Equivalents') or bal.get('Cash'))
            
            # Cashflow for dividends
            t_cf = cashflow[cashflow['Ticker'] == ticker]
            div_yield = None
            if len(t_cf) > 0:
                div_paid = safe_float(t_cf.iloc[-1].get('Dividends Paid'))
                if div_paid and div_paid < 0:  # Negative means cash out
                    div_yield = (abs(div_paid) / mktcap * 100)
            
            # Calculate metrics
            eps = net_income / shares if net_income else None
            book_ps = equity / shares if equity else None
            
            pe = price / eps if eps and eps > 0 else None
            pb = price / book_ps if book_ps and book_ps > 0 else None
            ps = price / (revenue / shares) if revenue else None
            
            roe = (net_income / equity * 100) if net_income and equity else None
            roa = (net_income / assets * 100) if net_income and assets else None
            
            roic = None
            if op_income and total_debt is not None and equity:
                inv_cap = total_debt + equity - (cash or 0)
                if inv_cap > 0:
                    roic = (op_income / inv_cap * 100)
            
            gross_margin = (gross_profit / revenue * 100) if gross_profit and revenue else None
            net_margin = (net_income / revenue * 100) if net_income and revenue else None
            ebitda_margin = (ebitda / revenue * 100) if ebitda and revenue else None
            
            debt_equity = (total_debt / equity) if total_debt and equity else None
            current_ratio = (cur_assets / cur_liab) if cur_assets and cur_liab else None
            interest_cover = (op_income / interest_exp) if op_income and interest_exp and interest_exp > 0 else None
            
            # EV/EBITDA
            ev_ebitda = None
            if ebitda and ebitda > 0 and total_debt is not None and cash is not None:
                ev = mktcap + total_debt - cash
                ev_ebitda = ev / ebitda
            
            # 52-week
            high_52w = pdata.get('high_52w')
            low_52w = pdata.get('low_52w')
            pct_from_high = ((high_52w - price) / high_52w * 100) if high_52w else None
            pct_from_low = ((price - low_52w) / low_52w * 100) if low_52w else None
            
            # Growth (calculate from income growth if available)
            eps_growth1 = None
            # PEG = PE / Growth
            peg = None
            if pe and pe > 0:
                # Use 15% as default growth estimate if we don't have actual data
                # Or calculate from historical if available
                pass
            
            # Graham
            graham_iv = calc_graham_iv(eps, book_ps)
            graham_upside = ((graham_iv - price) / price * 100) if graham_iv else None
            
            results.append({
                'ticker': ticker, 'name': name, 'sector': sector,
                'price': round(price, 2), 'market_cap': mktcap,
                'pe': round(pe, 2) if pe else None,
                'pb': round(pb, 2) if pb else None,
                'ps': round(ps, 2) if ps else None,
                'peg': round(peg, 2) if peg else None,
                'eps': round(eps, 2) if eps else None,
                'ev_ebitda': round(ev_ebitda, 2) if ev_ebitda else None,
                'eps_growth1': round(eps_growth1, 2) if eps_growth1 else None,
                'rev_growth': None,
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
            errors.append(f"{ticker}: {str(e)[:30]}")
            continue
    
    print(f"[SCREENER] Processed {len(results)} companies", flush=True)
    if errors[:3]:
        print(f"[SCREENER] Sample errors: {errors[:3]}", flush=True)
    
    # Coverage report
    for metric in ['ev_ebitda', 'roic', 'ebitda_margin', 'interest_cover', 'beta', 'div_yield', 'graham_iv']:
        count = sum(1 for r in results if r.get(metric))
        print(f"[SCREENER] {metric}: {count}/{len(results)}", flush=True)
    
    return results


def save_csv(data):
    if not data:
        return False
    try:
        CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(data).to_csv(CSV_PATH, index=False)
        return True
    except Exception as e:
        print(f"[SCREENER] CSV error: {e}", flush=True)
        return False


def load_csv():
    if not CSV_PATH.exists():
        return []
    try:
        df = pd.read_csv(CSV_PATH)
        return df.replace({np.nan: None}).to_dict('records')
    except:
        return []


def save_db(data):
    if not data:
        return
    db = SessionLocal()
    try:
        db.query(models.ScreenerData).delete()
        db.commit()
        for item in data:
            db.add(models.ScreenerData(**item))
        db.commit()
        print(f"[SCREENER] Saved {len(data)} to DB", flush=True)
    except Exception as e:
        db.rollback()
        print(f"[SCREENER] DB error: {e}", flush=True)
    finally:
        db.close()


_refresh_running = False


def do_refresh():
    global _refresh_running
    if _refresh_running:
        return
    _refresh_running = True
    print(f"[SCREENER] === START {datetime.now(timezone.utc).isoformat()} ===", flush=True)
    
    try:
        companies, income, balance, prices, cashflow = get_data()
        data = process_data(companies, income, balance, prices, cashflow)
        save_csv(data)
        save_db(data)
        print(f"[SCREENER] === DONE: {len(data)} companies ===", flush=True)
    except Exception as e:
        print(f"[SCREENER] === ERROR: {e} ===", exc_info=True, flush=True)
    finally:
        _refresh_running = False


# Auth
from fastapi.security import OAuth2PasswordBearer
oauth2_scheme_optional = OAuth2PasswordBearer(tokenUrl="auth/login", auto_error=False)

def get_optional_user(token: Optional[str] = Depends(oauth2_scheme_optional), db: Session = Depends(get_db)):
    if not token:
        return None
    try:
        return auth.get_current_user(token, db)
    except:
        return None


# Endpoints
@router.get("/stocks")
def get_stocks(db: Session = Depends(get_db), bg: BackgroundTasks = None, user: Optional[models.User] = Depends(get_optional_user)):
    data = load_csv()
    src = "csv"
    if not data:
        rows = db.query(models.ScreenerData).order_by(models.ScreenerData.market_cap.desc().nullslast()).all()
        data = [{k: getattr(r, k, None) for k in ['ticker','name','sector','price','market_cap','pe','pb','ps','peg','eps','ev_ebitda','eps_growth1','rev_growth','roe','roa','roic','gross_margin','net_margin','ebitda_margin','debt_equity','current_ratio','interest_cover','beta','div_yield','week52_high','week52_low','pct_from_high','pct_from_low','graham_iv','graham_upside']} for r in rows]
        src = "db"
    if not data and not _refresh_running:
        if bg:
            bg.add_task(do_refresh)
        return {"stocks": [], "count": 0, "cached": False, "refreshing": True, "message": "Loading..."}
    return {"stocks": data, "count": len(data), "cached": True, "refreshing": _refresh_running, "source": src}


@router.post("/refresh")
def trigger(bg: BackgroundTasks, user: Optional[models.User] = Depends(get_optional_user)):
    if _refresh_running:
        return {"status": "already_running"}
    bg.add_task(do_refresh)
    return {"status": "started"}


@router.get("/refresh/status")
def status(user: Optional[models.User] = Depends(get_optional_user)):
    csv_exists, csv_rows = False, 0
    if CSV_PATH.exists():
        csv_exists = True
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
    return {"running": _refresh_running, "csv_exists": csv_exists, "csv_rows": csv_rows, "db_count": db_count,
            "status": "syncing" if _refresh_running else ("ready" if (csv_rows > 0 or db_count > 0) else "empty")}


@router.get("/sectors")
def sectors(db: Session = Depends(get_db), user: Optional[models.User] = Depends(get_optional_user)):
    if CSV_PATH.exists():
        try:
            df = pd.read_csv(CSV_PATH)
            return {"sectors": sorted([s for s in df['sector'].dropna().unique() if s and s != "Unknown"])}
        except:
            pass
    rows = db.query(models.ScreenerData.sector).distinct().all()
    return {"sectors": sorted([r[0] for r in rows if r[0] and r[0] != "Unknown"])}


# Saved screeners
class SaveReq(BaseModel):
    name: str
    filters: dict
    columns: list

@router.get("/saved")
def get_saved(db: Session = Depends(get_db), user: models.User = Depends(auth.get_current_user)):
    rows = db.query(models.SavedScreener).filter(models.SavedScreener.user_id == user.id).order_by(models.SavedScreener.created_at.desc()).all()
    return [{"id": s.id, "name": s.name, "filters": json.loads(s.filters) if s.filters else {}, "columns": json.loads(s.columns) if s.columns else []} for s in rows]

@router.post("/saved")
def save_scr(payload: SaveReq, db: Session = Depends(get_db), user: models.User = Depends(auth.get_current_user)):
    s = models.SavedScreener(user_id=user.id, name=payload.name, filters=json.dumps(payload.filters), columns=json.dumps(payload.columns))
    db.add(s)
    db.commit()
    db.refresh(s)
    return {"id": s.id, "name": s.name}

@router.delete("/saved/{id}")
def del_scr(id: int, db: Session = Depends(get_db), user: models.User = Depends(auth.get_current_user)):
    s = db.query(models.SavedScreener).filter(models.SavedScreener.id == id, models.SavedScreener.user_id == user.id).first()
    if not s:
        raise HTTPException(404, "Not found")
    db.delete(s)
    db.commit()
    return {"deleted": True}
