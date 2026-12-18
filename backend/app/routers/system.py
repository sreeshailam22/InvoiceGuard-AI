"""Duplicate detection overview, dashboard statistics, audit logs, and runtime settings routers."""

from __future__ import annotations

from collections import defaultdict
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import Settings, get_settings
from app.database import get_db
from app.models import AuditLog, DuplicateMatch, Invoice
from app.routers.invoices import _to_summary
from app.schemas import (
    AppSettingsOut,
    AppSettingsUpdate,
    AuditLogOut,
    DashboardStatsOut,
    DuplicateMatchOut,
)
from app.services.ocr_pdf import get_available_ocr_engines
from app.services.pipeline import get_or_create_app_settings, log_audit, recalculate_invoice_assessment
from app.seed import load_sample_invoices

dashboard_router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])
duplicates_router = APIRouter(prefix="/api/duplicates", tags=["duplicates"])
audit_router = APIRouter(prefix="/api/audit-logs", tags=["audit"])
settings_router = APIRouter(prefix="/api/settings", tags=["settings"])
demo_router = APIRouter(prefix="/api/demo", tags=["demo"])


def _current_ai_mode(config: Settings) -> str:
    return "gemini_ai" if (config.gemini_api_key and config.gemini_api_key.strip()) else "demo_deterministic"


@dashboard_router.get("/stats", response_model=DashboardStatsOut)
def get_dashboard_stats(
    db: Session = Depends(get_db),
    config: Settings = Depends(get_settings),
):
    invoices = db.scalars(
        select(Invoice)
        .options(selectinload(Invoice.duplicate_matches))
        .order_by(Invoice.created_at.desc())
    ).all()

    status_counts: dict[str, int] = defaultdict(int)
    currency_totals: dict[str, float] = defaultdict(float)
    total_value = 0.0
    approved_value = 0.0
    extraction_errors = 0

    for inv in invoices:
        status_counts[inv.status] += 1
        if inv.extraction_mode == "failed" or inv.extraction_error:
            extraction_errors += 1
        if inv.grand_total is not None and inv.status != "Rejected":
            amt = float(inv.grand_total)
            total_value += amt
            curr = inv.currency or "UNSPECIFIED"
            currency_totals[curr] += amt
            if inv.status == "Approved":
                approved_value += amt

    awaiting_review = (
        status_counts.get("Needs Review", 0)
        + status_counts.get("Potential Duplicate", 0)
        + status_counts.get("Ready for Human Approval", 0)
    )

    return DashboardStatsOut(
        total_invoices=len(invoices),
        awaiting_review=awaiting_review,
        potential_duplicates=status_counts.get("Potential Duplicate", 0),
        extraction_errors=extraction_errors,
        ready_for_approval=status_counts.get("Ready for Human Approval", 0),
        approved_count=status_counts.get("Approved", 0),
        rejected_count=status_counts.get("Rejected", 0),
        total_invoice_value=round(total_value, 2),
        approved_value=round(approved_value, 2),
        currency_breakdown={k: round(v, 2) for k, v in currency_totals.items()},
        status_breakdown=dict(status_counts),
        ai_mode=_current_ai_mode(config),
        recent_invoices=[_to_summary(inv) for inv in invoices[:8]],
    )


@duplicates_router.get("", response_model=list[DuplicateMatchOut])
def list_all_duplicates(
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
):
    stmt = (
        select(DuplicateMatch)
        .options(selectinload(DuplicateMatch.matched_invoice))
        .order_by(DuplicateMatch.created_at.desc())
    )
    if status_filter and status_filter != "ALL":
        stmt = stmt.where(DuplicateMatch.status == status_filter)
    return db.scalars(stmt).all()


@audit_router.get("", response_model=list[AuditLogOut])
def list_audit_logs(
    invoice_id: int | None = Query(default=None),
    action: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    stmt = select(AuditLog).order_by(AuditLog.created_at.desc())
    if invoice_id is not None:
        stmt = stmt.where(AuditLog.invoice_id == invoice_id)
    if action and action != "ALL":
        stmt = stmt.where(AuditLog.action == action)
    return db.scalars(stmt.limit(limit)).all()


@settings_router.get("", response_model=AppSettingsOut)
def get_runtime_settings(
    db: Session = Depends(get_db),
    config: Settings = Depends(get_settings),
):
    row = get_or_create_app_settings(db, config)
    db.commit()
    return AppSettingsOut(
        rounding_tolerance=row.rounding_tolerance,
        confidence_threshold=row.confidence_threshold,
        default_currency=row.default_currency,
        ai_mode=_current_ai_mode(config),
        gemini_model=config.gemini_model,
        gemini_configured=bool(config.gemini_api_key and config.gemini_api_key.strip()),
        ocr_available_engines=get_available_ocr_engines(),
        max_file_size_mb=config.max_file_size_mb,
    )


@settings_router.patch("", response_model=AppSettingsOut)
def update_runtime_settings(
    payload: AppSettingsUpdate,
    db: Session = Depends(get_db),
    config: Settings = Depends(get_settings),
):
    row = get_or_create_app_settings(db, config)
    old_values = {
        "rounding_tolerance": row.rounding_tolerance,
        "confidence_threshold": row.confidence_threshold,
        "default_currency": row.default_currency,
    }
    row.rounding_tolerance = payload.rounding_tolerance
    row.confidence_threshold = payload.confidence_threshold
    row.default_currency = payload.default_currency.strip().upper()
    db.flush()

    # Re-evaluate pending invoices under updated thresholds
    pending = db.scalars(
        select(Invoice)
        .where(Invoice.status.notin_(["Approved", "Rejected"]))
        .options(selectinload(Invoice.line_items), selectinload(Invoice.duplicate_matches))
    ).all()
    for inv in pending:
        recalculate_invoice_assessment(db, inv, config, preserve_terminal_status=True)

    log_audit(
        db,
        action="SETTINGS_UPDATED",
        actor=payload.actor,
        details={
            "before": old_values,
            "after": {
                "rounding_tolerance": row.rounding_tolerance,
                "confidence_threshold": row.confidence_threshold,
                "default_currency": row.default_currency,
            },
            "re_evaluated_invoices": len(pending),
        },
    )
    db.commit()
    return AppSettingsOut(
        rounding_tolerance=row.rounding_tolerance,
        confidence_threshold=row.confidence_threshold,
        default_currency=row.default_currency,
        ai_mode=_current_ai_mode(config),
        gemini_model=config.gemini_model,
        gemini_configured=bool(config.gemini_api_key and config.gemini_api_key.strip()),
        ocr_available_engines=get_available_ocr_engines(),
        max_file_size_mb=config.max_file_size_mb,
    )


@demo_router.post("/load-samples")
def trigger_load_sample_invoices(
    db: Session = Depends(get_db),
    config: Settings = Depends(get_settings),
):
    result = load_sample_invoices(db, config, actor="Demo Sample Loader")
    return {"status": "ok", **result}

