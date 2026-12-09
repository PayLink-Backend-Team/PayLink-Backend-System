from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.reconciliation.service import ReconciliationService

reconciliation_router = APIRouter(prefix="/reconciliation", tags=["Reconciliation"])


class SettlementUploadRequest(BaseModel):
    biller_id: str
    file_name: str
    csv_content: str


@reconciliation_router.post("/upload")
def upload_settlement(payload: SettlementUploadRequest, db: Session = Depends(get_db)):
    service = ReconciliationService(db)
    return service.process_settlement_csv(
        biller_id=payload.biller_id,
        file_name=payload.file_name,
        csv_content=payload.csv_content,
    )
