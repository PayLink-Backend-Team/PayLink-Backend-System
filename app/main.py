from fastapi import FastAPI

from app.core.database import Base, engine
from app.modules.accounts_wallet import accounts_router, wallets_router

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="PayLink API",
    description="Backend System for Digital Wallet and Bill Payments",
    version="0.2.0",
)

app.include_router(accounts_router, prefix="/api/v1")
app.include_router(wallets_router, prefix="/api/v1")


@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "healthy"}
