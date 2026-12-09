from decimal import Decimal


def test_admin_biller_catalog_and_public_listing(client):
    # Create biller
    res = client.post(
        "/api/v1/admin/billers",
        json={"code": "ELECTROCO", "name": "ElectroCo Electricity", "protocol": "REST"},
    )
    assert res.status_code == 201
    biller_id = res.json()["id"]

    # Create service
    srv = client.post(
        "/api/v1/admin/services",
        json={
            "biller_id": biller_id,
            "service_code": "ELEC_HOME",
            "name": "Residential Electricity",
            "min_amount": "5.00",
            "max_amount": "10000.00",
            "required_field_name": "meter_number",
            "fee_type": "FIXED",
            "base_amount": "2.50",
        },
    )
    assert srv.status_code == 201

    # Public catalog lists active billers and services
    cat = client.get("/api/v1/billers")
    assert cat.status_code == 200
    assert len(cat.json()) == 1
    assert cat.json()[0]["services"][0]["required_field_name"] == "meter_number"

    # Disable biller hides it from public active catalog
    disable = client.patch("/api/v1/admin/billers/ELECTROCO", json={"is_active": False})
    assert disable.status_code == 200
    assert disable.json()["is_active"] is False

    cat_after = client.get("/api/v1/billers")
    assert cat_after.status_code == 200
    assert len(cat_after.json()) == 0


def test_admin_runtime_config_and_daily_report(client):
    put = client.put(
        "/api/v1/admin/config/DAILY_LIMIT_BASIC",
        json={"config_value": "6000.00", "description": "Updated basic daily limit"},
    )
    assert put.status_code == 200
    assert put.json()["config_value"] == "6000.00"

    cfg_list = client.get("/api/v1/admin/config")
    assert cfg_list.status_code == 200
    assert any(c["config_key"] == "DAILY_LIMIT_BASIC" for c in cfg_list.json())

    report = client.get("/api/v1/admin/reports/daily")
    assert report.status_code == 200
    assert "total_payments" in report.json()
    assert Decimal(str(report.json()["total_fees_earned"])) >= Decimal("0.00")


def test_support_block_unblock_and_audit_logs(client):
    reg = client.post(
        "/api/v1/accounts/register",
        json={
            "national_id": "29901011234570",
            "phone_number": "+201001234570",
            "email": "sup@example.com",
        },
    ).json()
    account_id = reg["id"]

    blk = client.post(
        f"/api/v1/support/accounts/{account_id}/block",
        json={"reason": "Suspicious activity"},
    )
    assert blk.status_code == 200
    assert blk.json()["status"] == "PERMANENTLY_BLOCKED"

    unblk = client.post(
        f"/api/v1/support/accounts/{account_id}/unblock",
        json={"reason": "Verified by customer"},
    )
    assert unblk.status_code == 200
    assert unblk.json()["status"] == "ACTIVE"

    audits = client.get("/api/v1/support/audit-logs")
    assert audits.status_code == 200
    actions = [a["action_type"] for a in audits.json()]
    assert "ACCOUNT_BLOCKED" in actions
    assert "ACCOUNT_UNBLOCKED" in actions
