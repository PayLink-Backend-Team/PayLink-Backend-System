import json
from datetime import datetime, timezone
from decimal import Decimal
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import (
    AuditLog,
    Biller,
    BillerService,
    FeeConfiguration,
    Payment,
    SystemConfiguration,
)
from app.modules.biller_catalog.schemas import (
    BillerCreateRequest,
    BillerResponse,
    BillerUpdateRequest,
    ConfigResponse,
    ConfigUpdateRequest,
    ServiceCreateRequest,
    ServiceResponse,
    ServiceUpdateRequest,
)

billers_router = APIRouter(prefix="/billers", tags=["Biller Catalog"])
admin_router = APIRouter(prefix="/admin", tags=["Admin Operations"])


@billers_router.get("", response_model=List[BillerResponse])
def list_active_billers(db: Session = Depends(get_db)):
    return db.query(Biller).filter(Biller.is_active == True).all()  # noqa: E712


@billers_router.get("/{code}", response_model=BillerResponse)
def get_biller(code: str, db: Session = Depends(get_db)):
    biller = db.query(Biller).filter(Biller.code == code.upper()).first()
    if not biller:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Biller {code} not found"
        )
    return biller


@admin_router.post("/billers", response_model=BillerResponse, status_code=status.HTTP_201_CREATED)
def create_biller(payload: BillerCreateRequest, db: Session = Depends(get_db)):
    code = payload.code.upper()
    if db.query(Biller).filter(Biller.code == code).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=f"Biller {code} already exists"
        )

    biller = Biller(code=code, name=payload.name, protocol=payload.protocol.upper(), is_active=True)
    db.add(biller)
    db.flush()
    db.add(
        AuditLog(
            action_type="BILLER_CREATED",
            entity_name="BILLERS",
            entity_id=biller.id,
            new_values_json=json.dumps({"code": biller.code, "name": biller.name}),
        )
    )
    db.commit()
    db.refresh(biller)
    return biller


@admin_router.patch("/billers/{code}", response_model=BillerResponse)
def update_biller(code: str, payload: BillerUpdateRequest, db: Session = Depends(get_db)):
    biller = db.query(Biller).filter(Biller.code == code.upper()).first()
    if not biller:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Biller {code} not found"
        )

    if payload.name is not None:
        biller.name = payload.name
    if payload.protocol is not None:
        biller.protocol = payload.protocol.upper()
    if payload.is_active is not None:
        biller.is_active = payload.is_active

    db.add(
        AuditLog(
            action_type="BILLER_UPDATED",
            entity_name="BILLERS",
            entity_id=biller.id,
            new_values_json=json.dumps({"is_active": biller.is_active}),
        )
    )
    db.commit()
    db.refresh(biller)
    return biller


@admin_router.post("/services", response_model=ServiceResponse, status_code=status.HTTP_201_CREATED)
def create_service(payload: ServiceCreateRequest, db: Session = Depends(get_db)):
    if not db.query(Biller).filter(Biller.id == payload.biller_id).first():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Biller not found")

    service = BillerService(
        biller_id=payload.biller_id,
        service_code=payload.service_code.upper(),
        name=payload.name,
        min_amount=payload.min_amount,
        max_amount=payload.max_amount,
        required_field_name=payload.required_field_name,
        is_active=True,
    )
    db.add(service)
    db.flush()

    db.add(
        FeeConfiguration(
            biller_service_id=service.id,
            fee_type=payload.fee_type.upper(),
            base_amount=payload.base_amount,
            percentage_rate=payload.percentage_rate,
            min_fee=payload.min_fee,
        )
    )
    db.commit()
    db.refresh(service)
    return service


@admin_router.patch("/services/{service_code}", response_model=ServiceResponse)
def update_service(service_code: str, payload: ServiceUpdateRequest, db: Session = Depends(get_db)):
    service = (
        db.query(BillerService).filter(BillerService.service_code == service_code.upper()).first()
    )
    if not service:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Service not found")

    if payload.name is not None:
        service.name = payload.name
    if payload.min_amount is not None:
        service.min_amount = payload.min_amount
    if payload.max_amount is not None:
        service.max_amount = payload.max_amount
    if payload.is_active is not None:
        service.is_active = payload.is_active

    db.commit()
    db.refresh(service)
    return service


@admin_router.put("/config/{config_key}", response_model=ConfigResponse)
def upsert_runtime_config(
    config_key: str, payload: ConfigUpdateRequest, db: Session = Depends(get_db)
):
    key = config_key.upper()
    cfg = db.query(SystemConfiguration).filter(SystemConfiguration.config_key == key).first()
    old_val = cfg.config_value if cfg else None
    if cfg:
        cfg.config_value = payload.config_value
        if payload.description is not None:
            cfg.description = payload.description
    else:
        cfg = SystemConfiguration(
            config_key=key,
            config_value=payload.config_value,
            description=payload.description,
        )
        db.add(cfg)

    db.add(
        AuditLog(
            action_type="CONFIG_UPDATED",
            entity_name="SYSTEM_CONFIGURATIONS",
            entity_id=key,
            old_values_json=json.dumps({"config_value": old_val}),
            new_values_json=json.dumps({"config_value": payload.config_value}),
        )
    )
    db.commit()
    db.refresh(cfg)
    return cfg


@admin_router.get("/config", response_model=List[ConfigResponse])
def list_runtime_configs(db: Session = Depends(get_db)):
    return db.query(SystemConfiguration).all()


@admin_router.get("/reports/daily")
def get_daily_report(db: Session = Depends(get_db)):
    today_start = datetime.now(timezone.utc).replace(tzinfo=None, hour=0, minute=0, second=0, microsecond=0)
    payments = db.query(Payment).filter(Payment.created_at >= today_start).all()

    total_volume = sum(
        (p.bill_amount for p in payments if p.status == "COMPLETED"), Decimal("0.00")
    )
    total_fees = sum((p.fee_amount for p in payments if p.status == "COMPLETED"), Decimal("0.00"))
    total_commissions = sum(
        (p.agent_commission for p in payments if p.status == "COMPLETED"), Decimal("0.00")
    )
    failed_count = sum(1 for p in payments if p.status in ("FAILED", "REJECTED", "REFUNDED"))

    failures_per_biller = {}
    rows = (
        db.query(Biller.code, func.count(Payment.id))
        .join(BillerService, BillerService.biller_id == Biller.id)
        .join(Payment, Payment.biller_service_id == BillerService.id)
        .filter(
            Payment.created_at >= today_start,
            Payment.status.in_(["FAILED", "REJECTED", "REFUNDED"]),
        )
        .group_by(Biller.code)
        .all()
    )
    for code, count in rows:
        failures_per_biller[code] = count

    return {
        "date": today_start.date().isoformat(),
        "total_payments": len(payments),
        "total_volume_egp": total_volume,
        "total_fees_earned": total_fees,
        "total_commissions_paid": total_commissions,
        "failed_count": failed_count,
        "failures_per_biller": failures_per_biller,
    }
