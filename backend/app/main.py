from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from database import engine
import models

models.Base.metadata.create_all(bind=engine)

app = FastAPI(title="Portoflux API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "https://portoflux.vercel.app",
        "https://portoflux-*.vercel.app",
        "https://portoflux.com",
        "https://www.portoflux.com",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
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