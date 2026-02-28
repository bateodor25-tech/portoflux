from contextlib import asynccontextmanager
import asyncio
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from database import engine
import models

models.Base.metadata.create_all(bind=engine)


async def _daily_screener_refresh():
    """
    Background loop: face refresh automat la ora 02:00 UTC in fiecare zi.
    Verifica la fiecare 5 minute daca e momentul.
    """
    # Import tarziu ca sa evitam circular imports
    from routers.screener_router import do_refresh, _refresh_running

    await asyncio.sleep(15)  # Asteapta sa porneasca complet aplicatia
    print("[STARTUP] Daily screener refresh loop started", flush=True)

    while True:
        try:
            now = datetime.now(timezone.utc)
            # Refresh la 02:00-02:04 UTC
            if now.hour == 2 and now.minute < 5:
                # Re-import pentru a obtine valoarea curenta a _refresh_running
                import routers.screener_router as sr
                if not sr._refresh_running:
                    print("[SCHEDULER] Starting daily screener refresh...", flush=True)
                    await sr.do_refresh()
        except Exception as e:
            print(f"[SCHEDULER] Error: {e}", flush=True)

        await asyncio.sleep(300)  # Verifica la fiecare 5 minute


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    task = asyncio.create_task(_daily_screener_refresh())
    yield
    # Shutdown
    task.cancel()


app = FastAPI(title="Portoflux API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:3000",
        "https://portoflux.vercel.app",
        "https://portoflux.com",
        "https://www.portoflux.com",
        "https://*.portoflux.com",
        "https://portoflux-1d3ec.firebaseapp.com",
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
    allow_headers=["*"],
    expose_headers=["*"],
    max_age=3600,
)

from routers import auth_router, portfolio_router, watchlist_router, stocks_router, analysis_router, screener_router

app.include_router(auth_router.router)
app.include_router(portfolio_router.router)
app.include_router(watchlist_router.router)
app.include_router(stocks_router.router)
app.include_router(analysis_router.router)
app.include_router(screener_router.router)


@app.get("/")
def root():
    return {"message": "Portoflux API running"}