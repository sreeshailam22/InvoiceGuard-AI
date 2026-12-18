"""Tests for multi-signal duplicate detection and resolution workflows."""

from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _upload(client, file_path: Path, **form_data):
    with file_path.open("rb") as fh:
        return client.post(
            "/api/invoices/upload",
            files={"file": (file_path.name, fh, "application/pdf" if file_path.suffix == ".pdf" else "image/png")},
            data=form_data,
        )


def test_exact_duplicate_blocked_and_quarantine_option(test_env):
    client, _, _, _ = test_env
    first = _upload(client, FIXTURES / "01_normal_clean_invoice.pdf")
    assert first.status_code == 201
    first_id = first.json()["id"]

    # Second identical upload is blocked (409) so a duplicate payable invoice is not silently created
    dup = _upload(client, FIXTURES / "01_normal_clean_invoice.pdf")
    assert dup.status_code == 409
    detail = dup.json()["detail"]
    assert detail["code"] == "EXACT_DUPLICATE_DOCUMENT"
    assert detail["existing_invoice"]["id"] == first_id

    # Clerk can explicitly upload to quarantine for side-by-side investigation
    quarantined = _upload(
        client,
        FIXTURES / "01_normal_clean_invoice.pdf",
        allow_duplicate_quarantine="true",
    )
    assert quarantined.status_code == 201
    q_data = quarantined.json()
    assert q_data["status"] == "Potential Duplicate"
    assert q_data["is_exact_duplicate_quarantined"] is True

    # Approval must be blocked while duplicate is unresolved
    approve_resp = client.post(f"/api/invoices/{q_data['id']}/approve", json={"actor": "Clerk A"})
    assert approve_resp.status_code == 409


def test_reexport_same_vendor_invoice_number_flagged(test_env):
    client, _, _, _ = test_env
    r1 = _upload(client, FIXTURES / "01_normal_clean_invoice.pdf")
    assert r1.status_code == 201

    r2 = _upload(client, FIXTURES / "03_duplicate_reexport_same_vendor.pdf")
    assert r2.status_code == 201
    data = r2.json()
    assert data["status"] == "Potential Duplicate"
    assert any(m["match_type"] == "same_vendor_invoice_number" for m in data["duplicate_matches"])


def test_different_vendor_same_invoice_number_not_blocked_as_duplicate(test_env):
    client, _, _, _ = test_env
    r1 = _upload(client, FIXTURES / "01_normal_clean_invoice.pdf")
    assert r1.status_code == 201

    r2 = _upload(client, FIXTURES / "06_different_vendor_same_inv_num.pdf")
    assert r2.status_code == 201
    data = r2.json()
    # Same invoice number INV-2026-1001, different supplier -> NOT Potential Duplicate!
    assert data["status"] == "Ready for Human Approval"
    cross = [m for m in data["duplicate_matches"] if m["match_type"] == "cross_vendor_invoice_number"]
    assert len(cross) == 1
    assert cross[0]["severity"] == "low"
    assert cross[0]["status"] == "dismissed_not_duplicate"


def test_similar_invoice_number_and_amount_flagged_and_dismissible(test_env):
    client, _, _, _ = test_env
    r1 = _upload(client, FIXTURES / "01_normal_clean_invoice.pdf")
    assert r1.status_code == 201

    r2 = _upload(client, FIXTURES / "07_similar_inv_and_bad_dates.pdf")
    assert r2.status_code == 201
    data = r2.json()
    assert data["status"] == "Potential Duplicate"
    sim_matches = [m for m in data["duplicate_matches"] if m["match_type"] == "similar_details"]
    assert len(sim_matches) == 1

    # Dismissing the duplicate match re-evaluates and exposes remaining validation issues (bad due date)
    match_id = sim_matches[0]["id"]
    resolved = client.post(
        f"/api/invoices/{data['id']}/duplicates/{match_id}/resolve",
        json={"actor": "AP Clerk", "resolution": "dismissed_not_duplicate", "note": "Confirmed separate batch"},
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "Needs Review"
