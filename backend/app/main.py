from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from database import engine
import models
from routers import auth_router, portfolio_router, watchlist_router, stocks_router, analysis_router
# Cream tabelele in baza de date
models.Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Finance Portfolio API",
    description="API pentru gestionarea portofoliului de actiuni",
    version="1.0.0"
)

# CORS - permite React sa comunice cu FastAPI
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Inregistram routerele
app.include_router(auth_router.router)
app.include_router(portfolio_router.router)
app.include_router(watchlist_router.router)
app.include_router(stocks_router.router)
app.include_router(analysis_router.router)

@app.get("/")
def root():
    return {"message": "Finance Portfolio API functioneaza!"}