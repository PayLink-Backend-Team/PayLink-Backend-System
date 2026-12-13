from fastapi import FastAPI

from app.core.database import Base, engine
from app.modules.accounts_wallet import accounts_router, wallets_router
from app.modules.biller_catalog import admin_router, billers_router
from app.modules.biller_integration.router import webhooks_router
from app.modules.payment_processing import payments_router
from app.modules.reconciliation import reconciliation_router
from app.modules.support_ops import support_router

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="PayLink API",
    description="Backend System for Digital Wallet and Bill Payments",
    version="0.2.0",
)

app.include_router(accounts_router, prefix="/api/v1")
app.include_router(wallets_router, prefix="/api/v1")
app.include_router(billers_router, prefix="/api/v1")
app.include_router(admin_router, prefix="/api/v1")
app.include_router(support_router, prefix="/api/v1")
app.include_router(payments_router, prefix="/api/v1")
app.include_router(reconciliation_router, prefix="/api/v1")
app.include_router(webhooks_router, prefix="/api/v1")


@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "healthy"}
