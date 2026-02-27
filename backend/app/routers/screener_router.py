"""
Screener Router — S&P 500 with ratios from SimFin API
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

import numpy as np

router = APIRouter(prefix="/screener", tags=["Screener"])
logger = logging.getLogger(__name__)

SIMFIN_KEY = os.getenv("SIMFIN_API_KEY", "")
SIMFIN_BASE = "https://backend.simfin.com/api/v3"

_refresh_running = False
_refresh_started_at: Optional[float] = None

# S&P 500 tickers
SP500_TICKERS = [
    "AAPL", "MSFT", "GOOG", "GOOGL", "AMZN", "NVDA", "META", "TSLA", "AVGO", "BRK.B",
    "WMT", "LLY", "JPM", "V", "UNH", "XOM", "MA", "PG", "JNJ", "HD",
    "COST", "ABBV", "BAC", "KO", "MRK", "CVX", "PEP", "ADBE", "WFC", "TMO",
    "CSCO", "ACN", "ABT", "MCD", "CRM", "LIN", "NKE", "DIS", "TXN", "VZ",
    "NEE", "PM", "RTX", "HON", "BMY", "QCOM", "UNP", "LOW", "SPGI", "IBM",
    "UPS", "INTC", "GS", "LMT", "AMGN", "ELV", "CAT", "SYK", "AMAT", "T",
    "BLK", "GILD", "PLD", "DUK", "MDT", "BA", "AXP", "GE", "NOW", "ISRG",
    "PFE", "MS", "VRTX", "REGN", "SO", "MMC", "ZTS", "CCI", "BSX", "SLB",
    "HUM", "MO", "F", "ETN", "CI", "MU", "C", "APD", "ICE", "PGR",
    "TGT", "PNC", "TJX", "USB", "ITW", "CB", "MDLZ", "CL", "CME", "NSC",
    "ADP", "ECL", "GM", "EW", "AON", "BDX", "MNST", "CSX", "VRTX", "AIG",
    "EMR", "WM", "MET", "COF", "AJG", "ROP", "HCA", "MCO", "FCX", "PSA",
    "FIS", "KMB", "ROP", "SCHW", "FDX", "NOC", "HUM", "FCX", "OXY", "TFC",
    "SPGI", "TRV", "STZ", "AEP", "MSI", "DXCM", "D", "PXD", "APH", "JCI",
    "MAR", "NEM", "GPN", "KMI", "HSY", "IDXX", "EXC", "KHC", "LHX", "WELL",
    "PEG", "YUM", "PCAR", "CTVA", "ROST", "HLT", "CNC", "VLO", "ED", "SRE",
    "AVB", "WEC", "KR", "GIS", "VST", "CAG", "MCK", "WAB", "DHI", "BIIB",
    "AMP", "PPG", "GLW", "APTV", "LYB", "CPRT", "EBAY", "IFF", "WBD", "MTD",
    "WAT", "STT", "HES", "CDW", "KEYS", "NUE", "PEG", "FITB", "EBAY", "DAL",
    "WY", "VRSN", "WST", "TFX", "HPE", "EQR", "DOV", "OKE", "CCL", "HPQ",
    "PCG", "VTR", "AEE", "VRSK", "AWK", "WDC", "WRB", "BAX", "EXR", "FE",
    "CNP", "HBAN", "IRM", "LUV", "WPC", "RF", "ATO", "HOLX", "NTRS", "TYL",
    "NVR", "PPL", "MKC", "CMS", "DTE", "WAT", "ES", "FAST", "CTAS", "CDNS",
    "DRI", "PHM", "RJF", "TDG", "VMC", "NDAQ", "BBY", "CEG", "EIX", "LH",
    "GRMN", "LRCX", "KMX", "LW", "PKI", "CPT", "RCL", "CLX", "EFX", "CFG",
    "EPAM", "HIG", "MRO", "NRG", "UDR", "JKHY", "SYF", "IPG", "AZO", "DGX",
    "INCY", "K", "ULTA", "BKR", "PAYC", "ALLE", "RE", "RSG", "TRMB", "ETR",
    "LH", "AOS", "GPC", "MGM", "EVRG", "EXPE", "CZR", "FANG", "NDSN", "RL",
    "TECH", "HST", "BXP", "LNT", "AES", "MTCH", "ALGN", "ANET", "TTWO", "ENPH",
    "JBHT", "ILMN", "SJM", "KEY", "TFX", "QRVO", "JNPR", "IP", "FOXA", "NI",
    "SNA", "REG", "DVN", "PFG", "KIM", "PKG", "MAS", "LDOS", "CINF", "WYNN",
    "BEN", "WRK", "UHS", "CMA", "FFIV", "BWA", "SWK", "ZION", "EMN", "RHI",
    "TAP", "AAL", "TPR", "DAY", "CPB", "IVZ", "ROL", "FDS", "CG", "FRT",
    "CBOE", "OMC", "APA", "TXT", "HWM", "PKG", "COLB", "NWS", "NWSA", "BF.B",
    "CPAY", "SOLV", "VICI", "FSLR", "EXPD", "CHD", "AMCR", "MKTX", "TER", "MPWR",
    "DVA", "FOX", "BALL", "LYV", "BLDR", "MRNA", "VTRS", "HAS", "INVH", "WBA",
    "MOS", "XRAY", "SYY", "COST", "DE", "AXP", "CVS", "WFC", "GS", "C"
]


def clean_value(val):
    """Clean value for database storage"""
    if val is None:
        return None
    if isinstance(val, float) and (np.isnan(val) or np.isinf(val)):
        return None
    return val


def simfin_get(path: str, params: dict = {}):
    """Make authenticated SimFin API request"""
    headers = {"Authorization": f"api-key {SIMFIN_KEY}"}
    try:
        with httpx.Client(timeout=30) as client:
            res = client.get(f"{SIMFIN_BASE}{path}", params=params, headers=headers)
            res.raise_for_status()
            return res.json()
    except Exception as e:
        print(f"[API ERROR] {path}: {e}", flush=True)
        return None


def fetch_company_ratios(ticker: str) -> dict:
    """Fetch P/B, P/S, P/E and other ratios from SimFin API"""
    result = {}
    try:
        sf_ratios = simfin_get("/companies/ratios/compact", {"ticker": ticker})
        if sf_ratios and len(sf_ratios) > 0:
            r = sf_ratios[0]
            cols = r.get("columns", [])
            rows = r.get("data", [])
            if cols and rows:
                rd = dict(zip(cols, rows[-1]))
                
                # P/B ratio
                for key in ["P/B", "Price to Book Value", "Price/Book", "PB Ratio", "pb"]:
                    v = rd.get(key)
                    if v is not None:
                        try:
                            fv = float(v)
                            if not (np.isnan(fv) or np.isinf(fv)) and fv > 0:
                                result["pb"] = fv
                                break
                        except:
                            pass
                
                # P/S ratio
                for key in ["P/S", "Price to Sales", "Price/Sales", "PS Ratio", "ps"]:
                    v = rd.get(key)
                    if v is not None:
                        try:
                            fv = float(v)
                            if not (np.isnan(fv) or np.isinf(fv)) and fv > 0:
                                result["ps"] = fv
                                break
                        except:
                            pass
                
                # P/E ratio
                for key in ["P/E", "Price to Earnings", "PE Ratio", "P/E (Diluted)", "pe"]:
                    v = rd.get(key)
                    if v is not None:
                        try:
                            fv = float(v)
                            if not (np.isnan(fv) or np.isinf(fv)) and fv > 0:
                                result["pe"] = fv
                                break
                        except:
                            pass
                
                # EPS
                for key in ["Earnings per Share, Diluted", "EPS (Diluted)", "EPS", "eps"]:
                    v = rd.get(key)
                    if v is not None:
                        try:
                            fv = float(v)
                            if not (np.isnan(fv) or np.isinf(fv)):
                                result["eps"] = fv
                                break
                        except:
                            pass
                
                # ROE
                for key in ["Return on Equity", "ROE", "roe"]:
                    v = rd.get(key)
                    if v is not None:
                        try:
                            fv = float(v)
                            if not (np.isnan(fv) or np.isinf(fv)):
                                result["roe"] = fv if abs(fv) > 1 else fv * 100
                                break
                        except:
                            pass
                
                # ROA
                for key in ["Return on Assets", "ROA", "roa"]:
                    v = rd.get(key)
                    if v is not None:
                        try:
                            fv = float(v)
                            if not (np.isnan(fv) or np.isinf(fv)):
                                result["roa"] = fv if abs(fv) > 1 else fv * 100
                                break
                        except:
                            pass
                
                # Debt to Equity
                for key in ["Debt to Equity", "D/E", "Debt/Equity", "debt_equity"]:
                    v = rd.get(key)
                    if v is not None:
                        try:
                            fv = float(v)
                            if not (np.isnan(fv) or np.isinf(fv)):
                                result["debt_equity"] = fv
                                break
                        except:
                            pass
                
                # Current Ratio
                for key in ["Current Ratio", "current_ratio"]:
                    v = rd.get(key)
                    if v is not None:
                        try:
                            fv = float(v)
                            if not (np.isnan(fv) or np.isinf(fv)) and fv > 0:
                                result["current_ratio"] = fv
                                break
                        except:
                            pass
                
                # Dividend Yield
                for key in ["Dividend Yield", "Div Yield", "div_yield"]:
                    v = rd.get(key)
                    if v is not None:
                        try:
                            fv = float(v)
                            if not (np.isnan(fv) or np.isinf(fv)) and fv >= 0:
                                result["div_yield"] = fv if fv < 1 else fv / 100
                                break
                        except:
                            pass
    except Exception as e:
        print(f"[RATIO ERROR] {ticker}: {e}", flush=True)
    
    return result


def fetch_company_info(ticker: str) -> dict:
    """Fetch company name and sector from SimFin"""
    try:
        info = simfin_get("/companies/general/compact", {"ticker": ticker})
        if info and len(info) > 0:
            r = info[0]
            cols = r.get("columns", [])
            rows = r.get("data", [])
            if cols and rows:
                rd = dict(zip(cols, rows[-1]))
                return {
                    "name": rd.get("Company Name") or rd.get("Name") or ticker,
                    "sector": rd.get("Industry", "Unknown") or rd.get("Sector", "Unknown")
                }
    except Exception as e:
        print(f"[INFO ERROR] {ticker}: {e}", flush=True)
    
    return {"name": ticker, "sector": "Unknown"}


def fetch_price_data(ticker: str) -> dict:
    """Fetch latest price from SimFin"""
    try:
        prices = simfin_get("/companies/prices/compact", {"ticker": ticker})
        if prices and len(prices) > 0:
            r = prices[0]
            cols = r.get("columns", [])
            rows = r.get("data", [])
            if cols and rows:
                rd = dict(zip(cols, rows[-1]))
                price = rd.get("Close") or rd.get("Adj. Close") or rd.get("Price")
                shares = rd.get("Shares Outstanding")
                return {
                    "price": float(price) if price else None,
                    "shares": float(shares) if shares else None
                }
    except Exception as e:
        print(f"[PRICE ERROR] {ticker}: {e}", flush=True)
    
    return {"price": None, "shares": None}


async def fetch_all_sp500_data() -> list:
    """Fetch all S&P 500 data concurrently"""
    semaphore = asyncio.Semaphore(5)  # Limit concurrent requests
    
    async def fetch_company(ticker):
        async with semaphore:
            await asyncio.sleep(0.1)  # Rate limiting
            
            # Get price data
            price_data = await asyncio.to_thread(fetch_price_data, ticker)
            if not price_data["price"]:
                return None
            
            # Get company info
            info = await asyncio.to_thread(fetch_company_info, ticker)
            
            # Get ratios
            ratios = await asyncio.to_thread(fetch_company_ratios, ticker)
            
            # Calculate market cap
            shares = price_data["shares"] or 0
            if shares < 1_000_000:
                shares = shares * 1_000_000
            
            return {
                "ticker": ticker,
                "name": info["name"],
                "sector": info["sector"],
                "price": price_data["price"],
                "market_cap": price_data["price"] * shares if shares > 0 else 0,
                **ratios
            }
    
    tasks = [fetch_company(t) for t in SP500_TICKERS]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    
    valid_results = []
    for r in results:
        if isinstance(r, dict) and r.get("price"):
            valid_results.append(r)
    
    return valid_results


def upsert_screener_rows(db: Session, rows: list):
    """Clear old data and insert new"""
    if not rows:
        return
    
    # Clear old data
    db.query(models.ScreenerData).delete()
    db.commit()
    
    # Insert new data
    db.bulk_insert_mappings(models.ScreenerData, rows)
    db.commit()


async def do_refresh():
    """Background refresh task for S&P 500"""
    global _refresh_running, _refresh_started_at
    _refresh_running = True
    _refresh_started_at = time.time()
    
    print(f"[SCREENER] START S&P 500 refresh {datetime.now(timezone.utc).isoformat()}", flush=True)
    
    try:
        # Fetch all S&P 500 data
        companies = await fetch_all_sp500_data()
        print(f"[SCREENER] Fetched {len(companies)} companies", flush=True)
        
        # Format for database
        rows = []
        for c in companies:
            rows.append({
                "ticker": c["ticker"],
                "name": c["name"],
                "sector": c["sector"],
                "price": clean_value(c.get("price")),
                "market_cap": clean_value(c.get("market_cap")),
                "pe": clean_value(c.get("pe")),
                "pb": clean_value(c.get("pb")),
                "ps": clean_value(c.get("ps")),
                "eps": clean_value(c.get("eps")),
                "roe": clean_value(c.get("roe")),
                "roa": clean_value(c.get("roa")),
                "debt_equity": clean_value(c.get("debt_equity")),
                "current_ratio": clean_value(c.get("current_ratio")),
                "div_yield": clean_value(c.get("div_yield")),
            })
        
        # Save to database
        db = SessionLocal()
        try:
            upsert_screener_rows(db, rows)
            
            # Report coverage
            pe_count = sum(1 for r in rows if r["pe"])
            pb_count = sum(1 for r in rows if r["pb"])
            ps_count = sum(1 for r in rows if r["ps"])
            print(f"[SCREENER] SAVED {len(rows)} companies - PE:{pe_count} PB:{pb_count} PS:{ps_count}", flush=True)
        finally:
            db.close()
        
    except Exception as e:
        logger.error(f"Refresh error: {e}", exc_info=True)
        print(f"[SCREENER] ERROR: {e}", flush=True)
    finally:
        _refresh_running = False
        _refresh_started_at = None


# Optional auth helper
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
        "debt_equity": r.debt_equity,
        "current_ratio": r.current_ratio,
        "div_yield": r.div_yield,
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
    sectors = sorted(set(r[0] for r in rows if r[0] and r[0] not in ("Unknown", "None", "")))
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
