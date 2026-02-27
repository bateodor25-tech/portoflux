"""
Screener Router — S&P 500 with proper ratio calculations from SimFin bulk data
"""

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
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

SIMFIN_KEY = os.getenv("SIMFIN_API_KEY", "")
FINNHUB_KEY = os.getenv("FINNHUB_API_KEY", "")
FINNHUB_BASE = "https://finnhub.io/api/v1"

_refresh_running = False
_refresh_started_at: Optional[float] = None

# S&P 500 tickers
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


# Helper functions
def fv(v):
    """Filter value - convert to float or None"""
    if v is None:
        return None
    try:
        f = float(v)
        if math.isnan(f) or math.isinf(f):
            return None
        return f
    except:
        return None


def safe_div(a, b):
    """Safe division"""
    fa, fb = fv(a), fv(b)
    if fa is None or fb is None or fb == 0:
        return None
    return fa / fb


def load_sp500_data():
    """Load S&P 500 companies with all metrics from SimFin bulk data"""
    print("[SCREENER] Loading SimFin bulk data...", flush=True)
    
    sf.set_api_key(SIMFIN_KEY)
    sf.set_data_dir("/tmp/simfin_data")
    
    # Load all data
    companies = sf.load_companies(market='us').reset_index()
    income = sf.load_income(variant='quarterly', market='us', refresh_days=1).reset_index()
    balance = sf.load_balance(variant='quarterly', market='us', refresh_days=1).reset_index()
    prices = sf.load_shareprices(variant='latest', market='us', refresh_days=1).reset_index()
    
    # Filter to S&P 500
    companies = companies[companies['Ticker'].isin(SP500_TICKERS)]
    income = income[income['Ticker'].isin(SP500_TICKERS)]
    balance = balance[balance['Ticker'].isin(SP500_TICKERS)]
    prices = prices[prices['Ticker'].isin(SP500_TICKERS)]
    
    print(f"[SCREENER] S&P 500 companies: {len(companies)}", flush=True)
    print(f"[SCREENER] Income rows: {len(income)}, Balance rows: {len(balance)}, Prices: {len(prices)}", flush=True)
    
    # Process quarterly data - get TTM (last 4 quarters)
    QUARTERS = ['Q1', 'Q2', 'Q3', 'Q4']
    
    # Filter valid quarters and recent years
    income = income[income['Fiscal Period'].isin(QUARTERS)]
    income = income[income['Fiscal Year'] >= 2020]
    balance = balance[balance['Fiscal Period'].isin(QUARTERS)]
    balance = balance[balance['Fiscal Year'] >= 2020]
    
    # Sort by ticker and date
    income = income.sort_values(['Ticker', 'Fiscal Year', 'Fiscal Period'])
    balance = balance.sort_values(['Ticker', 'Fiscal Year', 'Fiscal Period'])
    
    # Get latest price per ticker
    latest_prices = prices.groupby('Ticker').last().reset_index()
    price_map = {}
    for _, row in latest_prices.iterrows():
        ticker = row['Ticker']
        price = fv(row.get('Adj. Close') or row.get('Close'))
        shares = fv(row.get('Shares Outstanding'))
        price_map[ticker] = {'price': price, 'shares': shares}
    
    # Calculate TTM metrics per ticker
    results = []
    
    for ticker in companies['Ticker'].unique():
        try:
            # Get price data
            pdata = price_map.get(ticker, {})
            price = pdata.get('price')
            shares = pdata.get('shares')
            
            if not price or not shares or price <= 0 or shares <= 0:
                continue
            
            # Fix shares if in millions
            if shares < 1_000_000:
                shares = shares * 1_000_000
            
            mktcap = price * shares
            shares_M = shares / 1_000_000
            
            # Get income data for this ticker
            t_inc = income[income['Ticker'] == ticker]
            if len(t_inc) == 0:
                continue
            
            # Get last 4 quarters for TTM
            t_inc = t_inc.tail(4)
            
            # TTM sums
            ni_ttm = t_inc['Net Income'].sum() if 'Net Income' in t_inc.columns else None
            rev_ttm = t_inc['Revenue'].sum() if 'Revenue' in t_inc.columns else None
            gp_ttm = t_inc['Gross Profit'].sum() if 'Gross Profit' in t_inc.columns else None
            
            # EPS TTM - ni_ttm is in actual dollars, shares is actual count
            eps_ttm = None
            if ni_ttm is not None and shares > 0:
                eps_ttm = ni_ttm / shares
            
            # Get latest balance sheet data
            t_bal = balance[balance['Ticker'] == ticker]
            if len(t_bal) == 0:
                continue
            
            latest_bal = t_bal.iloc[-1]
            
            equity = fv(latest_bal.get('Total Equity'))
            assets = fv(latest_bal.get('Total Assets'))
            cur_assets = fv(latest_bal.get('Total Current Assets'))
            cur_liab = fv(latest_bal.get('Total Current Liabilities'))
            lt_debt = fv(latest_bal.get('Long Term Debt'))
            st_debt = fv(latest_bal.get('Short Term Debt'))
            cash = fv(latest_bal.get('Cash, Cash Equivalents & Short Term Investments'))
            
            # Calculate per-share values (equity and rev_ttm are in actual dollars)
            book_ps = safe_div(equity, shares) if equity else None
            rev_ps = safe_div(rev_ttm, shares) if rev_ttm else None
            
            # Calculate ratios
            pe = None
            if eps_ttm and eps_ttm > 0:
                pe = price / eps_ttm
            
            pb = None
            if book_ps and book_ps > 0:
                pb = price / book_ps
            
            ps = None
            if rev_ps and rev_ps > 0:
                ps = price / rev_ps
            
            # Profitability
            roe = None
            if ni_ttm is not None and equity and equity > 0:
                roe = (ni_ttm / equity) * 100
            
            roa = None
            if ni_ttm is not None and assets and assets > 0:
                roa = (ni_ttm / assets) * 100
            
            gross_margin = None
            if gp_ttm is not None and rev_ttm and rev_ttm > 0:
                gross_margin = (gp_ttm / rev_ttm) * 100
            
            net_margin = None
            if ni_ttm is not None and rev_ttm and rev_ttm > 0:
                net_margin = (ni_ttm / rev_ttm) * 100
            
            # Financial health
            current_ratio = None
            if cur_assets is not None and cur_liab is not None and cur_liab > 0:
                current_ratio = cur_assets / cur_liab
            
            debt_equity = None
            if equity and equity > 0:
                total_debt = (lt_debt or 0) + (st_debt or 0)
                if total_debt > 0:
                    debt_equity = total_debt / equity
            
            # Company info - try different column names
            comp_row = companies[companies['Ticker'] == ticker].iloc[0]
            name = comp_row.get('Company Name') or comp_row.get('Name') or ticker
            # Try multiple possible sector column names
            sector = (comp_row.get('Sector') or 
                     comp_row.get('Industry') or 
                     comp_row.get('industry') or 
                     comp_row.get('sector') or 'Unknown')
            
            results.append({
                'ticker': ticker,
                'name': name,
                'sector': sector,
                'price': round(price, 2),
                'market_cap': mktcap,
                'pe': round(pe, 2) if pe else None,
                'pb': round(pb, 2) if pb else None,
                'ps': round(ps, 2) if ps else None,
                'eps': round(eps_ttm, 2) if eps_ttm else None,
                'roe': round(roe, 2) if roe else None,
                'roa': round(roa, 2) if roa else None,
                'gross_margin': round(gross_margin, 2) if gross_margin else None,
                'net_margin': round(net_margin, 2) if net_margin else None,
                'current_ratio': round(current_ratio, 2) if current_ratio else None,
                'debt_equity': round(debt_equity, 2) if debt_equity else None,
            })
            
        except Exception as e:
            print(f"[SCREENER_ERROR] {ticker}: {e}", flush=True)
            continue
    
    print(f"[SCREENER] Processed {len(results)} companies", flush=True)
    
    # Report coverage
    pb_count = sum(1 for r in results if r['pb'] is not None)
    ps_count = sum(1 for r in results if r['ps'] is not None)
    pe_count = sum(1 for r in results if r['pe'] is not None)
    print(f"[SCREENER] Coverage: PE={pe_count}/{len(results)}, PB={pb_count}/{len(results)}, PS={ps_count}/{len(results)}", flush=True)
    
    return results


def upsert_screener_rows(db: Session, rows: list):
    """Clear old data and insert new"""
    if not rows:
        return
    
    # Clear old data
    db.query(models.ScreenerData).delete()
    db.commit()
    
    # Insert new data
    stmt = pg_insert(models.ScreenerData).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=['ticker'],
        set_={c.name: c for c in stmt.excluded if c.name not in ('id', 'ticker')},
    )
    db.execute(stmt)
    db.commit()


async def do_refresh():
    """Background refresh task"""
    global _refresh_running, _refresh_started_at
    _refresh_running = True
    _refresh_started_at = time.time()
    
    print(f"[SCREENER] START {datetime.now(timezone.utc).isoformat()}", flush=True)
    
    try:
        # Load data
        data = await asyncio.to_thread(load_sp500_data)
        
        # Save to database
        db = SessionLocal()
        try:
            upsert_screener_rows(db, data)
            print(f"[SCREENER] Saved {len(data)} S&P 500 companies", flush=True)
        finally:
            db.close()
            
    except Exception as e:
        logger.error(f"Refresh error: {e}", exc_info=True)
        print(f"[SCREENER] ERROR: {e}", flush=True)
    finally:
        _refresh_running = False
        _refresh_started_at = None


# Auth helper
from fastapi.security import OAuth2PasswordBearer
oauth2_scheme_optional = OAuth2PasswordBearer(tokenUrl="auth/login", auto_error=False)

def get_optional_user(token: Optional[str] = Depends(oauth2_scheme_optional), db: Session = Depends(get_db)):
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
    """Get all S&P 500 stocks with metrics"""
    count = db.query(models.ScreenerData).count()
    
    if count == 0 and not _refresh_running:
        if background_tasks:
            background_tasks.add_task(do_refresh)
        return {
            "stocks": [],
            "count": 0,
            "cached": False,
            "refreshing": True,
            "message": "Loading S&P 500 data..."
        }
    
    db_rows = db.query(models.ScreenerData).order_by(models.ScreenerData.market_cap.desc().nullslast()).all()
    
    stocks = [{
        "ticker": r.ticker,
        "name": r.name,
        "sector": r.sector,
        "price": r.price,
        "market_cap": r.market_cap,
        "pe": r.pe,
        "pb": r.pb,
        "ps": r.ps,
        "eps": r.eps,
        "roe": r.roe,
        "roa": r.roa,
        "gross_margin": r.gross_margin,
        "net_margin": r.net_margin,
        "current_ratio": r.current_ratio,
        "debt_equity": r.debt_equity,
    } for r in db_rows]
    
    return {
        "stocks": stocks,
        "count": len(stocks),
        "cached": True,
        "refreshing": _refresh_running
    }


@router.post("/refresh")
async def trigger_refresh(
    background_tasks: BackgroundTasks,
    current_user: Optional[models.User] = Depends(get_optional_user)
):
    """Trigger manual refresh"""
    if _refresh_running:
        return {"status": "already_running"}
    background_tasks.add_task(do_refresh)
    return {"status": "started"}


@router.get("/refresh/status")
def refresh_status(current_user: Optional[models.User] = Depends(get_optional_user)):
    """Get refresh status"""
    db_count = 0
    try:
        db = SessionLocal()
        db_count = db.query(models.ScreenerData).count()
        db.close()
    except:
        pass
    
    return {
        "running": _refresh_running,
        "companies_in_db": db_count,
        "status": "syncing" if _refresh_running else ("ready" if db_count > 0 else "empty")
    }


@router.get("/sectors")
def get_sectors(
    db: Session = Depends(get_db),
    current_user: Optional[models.User] = Depends(get_optional_user)
):
    """Get all unique sectors"""
    rows = db.query(models.ScreenerData.sector).distinct().all()
    sectors = sorted(set(r[0] for r in rows if r[0] and r[0] not in ('Unknown', 'None', '')))
    return {"sectors": sectors}


# Saved screeners
class ScreenerSaveRequest(BaseModel):
    name: str
    filters: dict
    columns: list

@router.get("/saved")
def get_saved_screeners(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    rows = db.query(models.SavedScreener).filter(
        models.SavedScreener.user_id == current_user.id
    ).order_by(models.SavedScreener.created_at.desc()).all()
    return [{
        "id": s.id,
        "name": s.name,
        "filters": json.loads(s.filters) if s.filters else {},
        "columns": json.loads(s.columns) if s.columns else [],
    } for s in rows]

@router.post("/saved")
def save_screener(
    payload: ScreenerSaveRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    s = models.SavedScreener(
        user_id=current_user.id,
        name=payload.name,
        filters=json.dumps(payload.filters),
        columns=json.dumps(payload.columns)
    )
    db.add(s)
    db.commit()
    db.refresh(s)
    return {"id": s.id, "name": s.name}

@router.delete("/saved/{screener_id}")
def delete_screener(
    screener_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    s = db.query(models.SavedScreener).filter(
        models.SavedScreener.id == screener_id,
        models.SavedScreener.user_id == current_user.id
    ).first()
    if not s:
        raise HTTPException(status_code=404, detail="Not found")
    db.delete(s)
    db.commit()
    return {"deleted": True}
