"""Shield and Resolve HTTP contracts with real persistence and tenant authentication."""

import asyncio
import os
from uuid import uuid4

import pytest
from sqlalchemy import select
from test_case_workflow import api as _workflow_api

from rakshak_verify.infrastructure.database.models.protection import (
    DisputeCaseModel,
    ShieldAnalysisModel,
)

SHIELD = "/api/v1/shield"
RESOLVE = "/api/v1/resolve"
workflow_api = _workflow_api


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["actual", "mock"])
async def test_shield_persistence_idempotency_and_scope(workflow_api, mode):
    client, headers, _, _, sessions, _ = workflow_api
    body = {
        "input_type": "sms",
        "text": "Urgent, share your OTP or face legal action",
        "consent": True,
        "data_mode": mode,
    }
    response = await client.post(SHIELD + "/analyze", headers=headers(), json=body)
    assert response.status_code == 201, response.text
    result = response.json()
    assert result["risk_level"] == "HIGH"
    assert result["is_simulated"] == (mode == "mock")
    assert (await client.post(SHIELD + "/analyze", headers=headers(), json=body)).json() == result
    assert (
        await client.post(SHIELD + "/analyze", headers=headers(), json={**body, "text": "changed"})
    ).status_code == 409
    path = SHIELD + "/analyses/" + result["analysis_id"]
    assert (await client.get(path, headers=headers())).json() == result
    assert (await client.get(path, headers=headers("merchant_b"))).status_code == 404
    assert (await client.get(path)).status_code == 401
    assert len((await client.get(path + "/history", headers=headers())).json()["items"]) == 1
    async with sessions() as session:
        assert await session.scalar(select(ShieldAnalysisModel.id)) == result["analysis_id"]


@pytest.mark.asyncio
async def test_shield_amount_and_qr_have_honest_data_sources(workflow_api):
    client, headers, _, _, _, _ = workflow_api
    for mode, expected in [("actual", "INSUFFICIENT_INFORMATION"), ("mock", "MEDIUM")]:
        result = await client.post(
            SHIELD + "/analyze",
            headers=headers(key=str(uuid4())),
            json={
                "input_type": "amount",
                "amount_paise": 500000,
                "consent": True,
                "data_mode": mode,
            },
        )
        assert result.status_code == 201, result.text
        assert result.json()["risk_level"] == expected
    result = await client.post(
        SHIELD + "/analyze",
        headers=headers(key=str(uuid4())),
        json={
            "input_type": "qr_context",
            "text": "upi://pay?pa=shop@bank&am=10.01",
            "consent": True,
        },
    )
    assert result.json()["details"]["amount"] == 1001
    assert result.json()["risk_level"] == "INSUFFICIENT_INFORMATION"


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["actual", "mock"])
async def test_resolve_intake_review_history_and_replay(workflow_api, mode):
    client, headers, _, _, sessions, _ = workflow_api
    body = {"complaint_text": "refund not received", "consent": True, "data_mode": mode}
    created = await client.post(RESOLVE + "/cases", headers=headers(), json=body)
    assert created.status_code == 201, created.text
    case = created.json()
    assert case["category"] == "refund_not_received"
    assert case["is_simulated"] == (mode == "mock")
    assert case["policy"]["tat_deadline"] is None
    assert case["policy"]["compensation_eligible"] is None
    assert (await client.post(RESOLVE + "/cases", headers=headers(), json=body)).json() == case
    path = RESOLVE + "/cases/" + case["case_id"]
    assert (await client.get(path, headers=headers("merchant_b"))).status_code == 404
    payload = {
        "action": "resolve",
        "reason": "Confirmed resolution with customer",
        "expected_version": 0,
    }
    assert (
        await client.post(path + "/actions", headers=headers(), json=payload)
    ).status_code == 403
    result = await client.post(
        path + "/actions", headers=headers(role="administrator"), json=payload
    )
    assert result.status_code == 200, result.text
    assert result.json()["state"] == "RESOLVED"
    assert (
        await client.post(path + "/actions", headers=headers(role="administrator"), json=payload)
    ).json() == result.json()
    stale = await client.post(
        path + "/actions",
        headers=headers(role="administrator", key=str(uuid4())),
        json={**payload, "action": "close"},
    )
    assert stale.status_code == 409
    closed = await client.post(
        path + "/actions",
        headers=headers(role="administrator", key=str(uuid4())),
        json={**payload, "action": "close", "expected_version": 1},
    )
    assert closed.json()["state"] == "CLOSED"
    assert closed.json()["available_actions"] == []
    history = (await client.get(path + "/history", headers=headers())).json()["items"]
    assert len(history) == 5
    assert history[-1]["actor"] == "merchant_a_administrator"
    async with sessions() as session:
        assert (await session.get(DisputeCaseModel, case["case_id"])).state == "CLOSED"


@pytest.mark.asyncio
async def test_proposal_requires_another_reviewer(workflow_api):
    client, headers, _, _, _, _ = workflow_api
    case = (
        await client.post(
            RESOLVE + "/cases",
            headers=headers(),
            json={"complaint_text": "Payment pending", "consent": True},
        )
    ).json()
    path = RESOLVE + "/cases/" + case["case_id"] + "/actions"
    proposal = {
        "action": "propose",
        "reason": "Close after customer confirmation",
        "expected_version": 0,
    }
    proposed = await client.post(path, headers=headers(role="administrator"), json=proposal)
    assert proposed.status_code == 200, proposed.text
    decision = {
        "action": "approve",
        "reason": "Evidence and customer confirmation reviewed",
        "expected_version": 1,
    }
    denied = await client.post(
        path, headers=headers(role="administrator", key=str(uuid4())), json=decision
    )
    assert denied.status_code == 403
    approved = await client.post(
        path, headers=headers(role="support_agent", key=str(uuid4())), json=decision
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["state"] == "RESOLVED"


@pytest.mark.asyncio
async def test_mock_restriction_validation_and_foreign_reference(workflow_api):
    client, headers, _, _, _, settings = workflow_api
    foreign = (
        await client.post(
            "/api/v1/verify/cases",
            headers=headers("merchant_b"),
            json={"order_id": "order_foreign", "amount_paise": 1000},
        )
    ).json()["case_id"]
    body = {"complaint_text": "Payment pending", "consent": True, "transaction_reference": foreign}
    assert (await client.post(RESOLVE + "/cases", headers=headers(), json=body)).status_code == 404
    assert (
        await client.post(
            RESOLVE + "/cases", headers=headers(), json={**body, "merchant_id": "merchant_b"}
        )
    ).status_code == 422
    assert (
        await client.post(RESOLVE + "/cases", headers=headers(), json={**body, "consent": False})
    ).status_code == 422
    settings.environment = "production"
    assert (
        await client.post(
            RESOLVE + "/cases",
            headers=headers(),
            json={"complaint_text": "Payment pending", "consent": True, "data_mode": "mock"},
        )
    ).status_code == 403
    assert (
        await client.post(
            SHIELD + "/analyze",
            headers=headers(),
            json={"input_type": "sms", "text": "test", "consent": True, "data_mode": "mock"},
        )
    ).status_code == 403


@pytest.mark.asyncio
async def test_postgres_concurrent_workflow_replay(workflow_api):
    if not os.environ.get("VERIFY_TEST_DATABASE_URL"):
        pytest.skip("PostgreSQL row locking required")
    client, headers, _, _, _, _ = workflow_api
    results = await asyncio.gather(
        *[
            client.post(
                RESOLVE + "/cases",
                headers=headers(),
                json={"complaint_text": "refund not received", "consent": True},
            )
            for _ in range(4)
        ]
    )
    assert {r.status_code for r in results} == {201}
    assert len({r.json()["case_id"] for r in results}) == 1


@pytest.mark.asyncio
async def test_actual_payment_baseline_and_grievance_link(workflow_api):
    from sqlalchemy import update

    from rakshak_verify.infrastructure.database.models.verification_request import (
        VerificationRequestModel,
    )

    client, headers, _, _, sessions, _ = workflow_api
    ids = []
    for i in range(6):
        response = await client.post(
            "/api/v1/verify/cases",
            headers=headers(key=str(uuid4())),
            json={"order_id": f"baseline_{i}", "amount_paise": 1000 + 100 * i},
        )
        assert response.status_code == 201, response.text
        ids.append(response.json()["case_id"])
    async with sessions() as session:
        await session.execute(
            update(VerificationRequestModel)
            .where(VerificationRequestModel.id.in_(ids[:5]))
            .values(state="VERIFIED", is_simulated=False)
        )
        await session.execute(
            update(VerificationRequestModel)
            .where(VerificationRequestModel.id == ids[5])
            .values(state="VERIFIED", amount_paise=9000000)
        )
    result = await client.post(
        SHIELD + "/analyze",
        headers=headers(),
        json={"input_type": "amount", "amount_paise": 1200, "consent": True},
    )
    assert result.status_code == 201, result.text
    assert result.json()["details"]["sample_count"] == 5
    assert result.json()["risk_level"] == "LOW"
    created = await client.post(
        RESOLVE + "/cases",
        headers=headers(),
        json={
            "complaint_text": "Merchant not credited",
            "transaction_reference": ids[0],
            "consent": True,
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["verification_id"] == ids[0]
    assert created.json()["verification_state"] == "VERIFIED"
    assert created.json()["is_simulated"] is False
    wrong_mode = await client.post(
        RESOLVE + "/cases",
        headers=headers(key=str(uuid4())),
        json={
            "complaint_text": "Merchant not credited",
            "transaction_reference": ids[5],
            "consent": True,
        },
    )
    assert wrong_mode.status_code == 409


@pytest.mark.asyncio
async def test_specialized_routes_and_beneficiary_history(workflow_api):
    client, headers, _, _, _, _ = workflow_api
    sms = await client.post(
        "/shield/sms/analyze",
        headers=headers(),
        json={"sms_text": "Urgent share your OTP", "consent": True},
    )
    assert sms.status_code == 201, sms.text
    qr = await client.post(
        "/shield/qr/analyze",
        headers=headers(key=str(uuid4())),
        json={"qr_data": "upi://pay?pa=shop@bank", "consent": True},
    )
    assert qr.status_code == 201
    assert qr.json()["details"]["amount"] is None
    for expected in (0, 1):
        result = await client.post(
            SHIELD + "/analyze",
            headers=headers(key=str(uuid4())),
            json={"input_type": "beneficiary", "text": "Known shop", "consent": True},
        )
        assert result.status_code == 201, result.text
        assert result.json()["details"]["previous_analysis_count"] == expected


@pytest.mark.asyncio
async def test_submitter_can_add_information_but_cannot_approve(workflow_api):
    client, headers, _, _, _, _ = workflow_api
    created = await client.post(
        RESOLVE + "/cases",
        headers=headers(),
        json={"complaint_text": "Payment pending", "consent": True},
    )
    path = RESOLVE + "/cases/" + created.json()["case_id"] + "/actions"
    response = await client.post(
        path,
        headers=headers(),
        json={
            "action": "add_information",
            "reason": "Customer supplied the bank reference",
            "expected_version": 0,
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["version"] == 1
    assert response.json()["state"] == "AWAITING_APPROVAL"
