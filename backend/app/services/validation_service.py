"""Deterministic cross-document validation and shipment monitoring services."""

from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.database import utc_now
from app.models.document import Document, ExtractedField
from app.models.enterprise import AutomationPolicy
from app.models.exception import ShipmentException
from app.models.shipment import Shipment, ShipmentEvent
from app.schemas.document import DocumentType, ProcessingStatus
from app.schemas.exception import (
    DiscrepancyItem,
    ExceptionCategory,
    ExceptionSeverity,
    ExceptionStatus,
)
from app.services.audit_service import record_audit_event
from app.services.notification_service import create_notification


def _parse_decimal(val: str | None) -> Decimal | None:
    if not val:
        return None
    cleaned = val.replace(",", "").strip()
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def _parse_doc_date(val: str | None) -> date | None:
    if not val:
        return None
    cleaned = val.strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    return None


def _field_evidence(doc: Document, field: ExtractedField, idx: int) -> dict:
    return {
        "evidence_id": f"ev-{doc.id.hex[:8]}-{field.field_name}-{idx}",
        "document_id": str(doc.id),
        "document_type": doc.document_type,
        "filename": doc.original_filename,
        "field_name": field.field_name,
        "extracted_value": field.extracted_value,
        "normalized_value": field.normalized_value,
        "page_number": field.page_number,
        "source_text": field.source_text,
        "confidence": field.confidence,
    }


def evaluate_shipment_documents(
    db: Session,
    *,
    shipment: Shipment,
) -> tuple[int, list[DiscrepancyItem]]:
    """Run deterministic cross-document checks on completed documents for a shipment."""
    docs = db.scalars(
        select(Document)
        .options(joinedload(Document.extracted_fields))
        .execution_options(populate_existing=True)
        .where(
            Document.shipment_id == shipment.id,
            Document.organization_id == shipment.organization_id,
            Document.processing_status == ProcessingStatus.COMPLETED.value,
        )
        .order_by(Document.created_at.asc())
    ).unique().all()

    discrepancies: list[DiscrepancyItem] = []
    if not docs:
        return 0, discrepancies

    policy = db.scalar(
        select(AutomationPolicy).where(AutomationPolicy.organization_id == shipment.organization_id)
    )
    qty_tol_pct = Decimal(str(policy.quantity_tolerance_pct)) if policy else Decimal("0")
    weight_tol_pct = Decimal(str(policy.weight_tolerance_pct)) if policy else Decimal("1")
    delay_threshold_days = int(policy.delay_threshold_days) if policy else 14

    # 1. Flag duplicate documents (same SHA-256 checksum)
    by_checksum: dict[str, list[Document]] = defaultdict(list)
    for doc in docs:
        by_checksum[doc.checksum].append(doc)
    for checksum, dup_docs in by_checksum.items():
        if len(dup_docs) > 1:
            names = ", ".join(d.original_filename for d in dup_docs)
            discrepancies.append(
                DiscrepancyItem(
                    exception_type=ExceptionCategory.DOCUMENT_DISCREPANCY,
                    severity=ExceptionSeverity.MEDIUM,
                    title="Possible duplicate document uploaded",
                    description=f"Multiple documents share identical SHA-256 checksum ({checksum[:12]}...): {names}.",
                    recommended_next_action="Review duplicate uploads and remove redundant document versions.",
                    supporting_evidence=[
                        {
                            "evidence_id": f"ev-dup-{d.id.hex[:8]}",
                            "document_id": str(d.id),
                            "document_type": d.document_type,
                            "filename": d.original_filename,
                            "checksum": d.checksum,
                        }
                        for d in dup_docs
                    ],
                )
            )

    # Keep the latest document per document_type so corrected uploads supersede older versions cleanly
    latest_by_type: dict[str, Document] = {}
    for doc in docs:
        latest_by_type[doc.document_type] = doc

    active_docs = list(latest_by_type.values())

    # 2. Check missing companion core documents (invoice vs packing list / BOL)
    present_types = set(latest_by_type.keys())
    if DocumentType.COMMERCIAL_INVOICE.value in present_types:
        missing = [
            t
            for t in (DocumentType.PACKING_LIST.value, DocumentType.BILL_OF_LADING.value)
            if t not in present_types
        ]
        if missing:
            missing_str = ", ".join(m.replace("_", " ") for m in missing)
            discrepancies.append(
                DiscrepancyItem(
                    exception_type=ExceptionCategory.MISSING_DOCUMENT,
                    severity=ExceptionSeverity.MEDIUM,
                    title=f"Missing companion shipping document(s): {missing_str}",
                    description=f"Shipment has a commercial invoice but is missing {missing_str} for full cross-validation.",
                    recommended_next_action=f"Request and upload {missing_str}.",
                    supporting_evidence=[],
                )
            )

    # Collect field maps for active documents
    qty_entries: list[tuple[Document, ExtractedField, Decimal]] = []
    weight_entries: list[tuple[Document, ExtractedField, Decimal]] = []
    ref_entries: list[tuple[Document, ExtractedField, str]] = []
    date_entries: list[tuple[Document, ExtractedField, str]] = []
    desc_entries: list[tuple[Document, ExtractedField, str]] = []

    for doc in active_docs:
        fmap = {f.field_name: f for f in doc.extracted_fields}
        if "total_quantity" in fmap:
            num = _parse_decimal(fmap["total_quantity"].normalized_value or fmap["total_quantity"].extracted_value)
            if num is not None:
                qty_entries.append((doc, fmap["total_quantity"], num))
        if "gross_weight_kg" in fmap:
            num = _parse_decimal(fmap["gross_weight_kg"].normalized_value or fmap["gross_weight_kg"].extracted_value)
            if num is not None:
                weight_entries.append((doc, fmap["gross_weight_kg"], num))
        if "shipment_reference" in fmap and fmap["shipment_reference"].normalized_value:
            ref_entries.append((doc, fmap["shipment_reference"], fmap["shipment_reference"].normalized_value.strip().upper()))
        if "document_date" in fmap and fmap["document_date"].normalized_value:
            date_entries.append((doc, fmap["document_date"], fmap["document_date"].normalized_value.strip()))
        if "product_description" in fmap and fmap["product_description"].normalized_value:
            desc_entries.append((doc, fmap["product_description"], fmap["product_description"].normalized_value.strip().lower()))

    # 3. Deterministic quantity comparison across documents
    if len(qty_entries) >= 2:
        values = {val for _, _, val in qty_entries}
        if len(values) > 1:
            max_q = max(values)
            min_q = min(values)
            delta = max_q - min_q
            pct = (delta / max_q * Decimal("100")) if max_q > 0 else Decimal("100")
            if pct > qty_tol_pct:
                severity = ExceptionSeverity.CRITICAL if (pct >= Decimal("5") or delta >= Decimal("25")) else ExceptionSeverity.HIGH
                summary_parts = [f"{doc.document_type.replace('_', ' ')}: {val}" for doc, _, val in qty_entries]
                discrepancies.append(
                    DiscrepancyItem(
                        exception_type=ExceptionCategory.QUANTITY_MISMATCH,
                        severity=severity,
                        title=f"Cross-document quantity discrepancy ({delta} unit difference)",
                        description=f"Extracted total quantities do not match across documents ({'; '.join(summary_parts)}).",
                        recommended_next_action="Investigate root cause with supplier/warehouse and obtain corrected invoice or packing list.",
                        supporting_evidence=[
                            _field_evidence(doc, field, idx)
                            for idx, (doc, field, _) in enumerate(qty_entries, start=1)
                        ],
                    )
                )

    # 4. Deterministic weight comparison
    if len(weight_entries) >= 2:
        w_values = {val for _, _, val in weight_entries}
        if len(w_values) > 1:
            max_w = max(w_values)
            min_w = min(w_values)
            delta_w = max_w - min_w
            pct_w = (delta_w / max_w * Decimal("100")) if max_w > 0 else Decimal("100")
            if pct_w > weight_tol_pct:
                severity = ExceptionSeverity.HIGH if pct_w >= Decimal("5") else ExceptionSeverity.MEDIUM
                summary_parts = [f"{doc.document_type.replace('_', ' ')}: {val} kg" for doc, _, val in weight_entries]
                discrepancies.append(
                    DiscrepancyItem(
                        exception_type=ExceptionCategory.WEIGHT_MISMATCH,
                        severity=severity,
                        title=f"Cross-document weight discrepancy ({delta_w} kg difference)",
                        description=f"Gross weights differ across shipping documents ({'; '.join(summary_parts)}).",
                        recommended_next_action="Verify certified scale ticket and align Packing List / Bill of Lading weights.",
                        supporting_evidence=[
                            _field_evidence(doc, field, idx)
                            for idx, (doc, field, _) in enumerate(weight_entries, start=1)
                        ],
                    )
                )

    # 5. Shipment reference matching against shipment record and across docs
    expected_ref = shipment.shipment_reference.strip().upper()
    mismatched_refs = [(doc, field, val) for doc, field, val in ref_entries if val != expected_ref]
    if mismatched_refs or len({val for _, _, val in ref_entries}) > 1:
        ev = [_field_evidence(doc, field, idx) for idx, (doc, field, _) in enumerate(ref_entries, start=1)]
        found_vals = sorted({val for _, _, val in ref_entries})
        discrepancies.append(
            DiscrepancyItem(
                exception_type=ExceptionCategory.SHIPMENT_REFERENCE_MISMATCH,
                severity=ExceptionSeverity.HIGH,
                title="Shipment reference mismatch across documents",
                description=f"Expected shipment reference '{expected_ref}', but found {found_vals}.",
                recommended_next_action="Confirm correct shipment reference and request amended documentation.",
                supporting_evidence=ev,
            )
        )

    # 6. Product description mismatch check
    if len(desc_entries) >= 2:
        unique_descs = {val for _, _, val in desc_entries}
        if len(unique_descs) > 1:
            discrepancies.append(
                DiscrepancyItem(
                    exception_type=ExceptionCategory.DOCUMENT_DISCREPANCY,
                    severity=ExceptionSeverity.MEDIUM,
                    title="Product description inconsistency across documents",
                    description="Product descriptions differ between commercial and logistics documents.",
                    recommended_next_action="Confirm commodity description for customs compliance.",
                    supporting_evidence=[
                        _field_evidence(doc, field, idx)
                        for idx, (doc, field, _) in enumerate(desc_entries, start=1)
                    ],
                )
            )

    # 7. Document date consistency check (> 14 days variance across shipment docs)
    parsed_dates: list[tuple[Document, ExtractedField, date]] = []
    for doc, field, raw_date in date_entries:
        dt = _parse_doc_date(raw_date)
        if dt is not None:
            parsed_dates.append((doc, field, dt))
    if len(parsed_dates) >= 2:
        min_d = min(d for _, _, d in parsed_dates)
        max_d = max(d for _, _, d in parsed_dates)
        gap_days = (max_d - min_d).days
        if gap_days > delay_threshold_days:
            discrepancies.append(
                DiscrepancyItem(
                    exception_type=ExceptionCategory.DOCUMENT_DISCREPANCY,
                    severity=ExceptionSeverity.MEDIUM,
                    title=f"Inconsistent document dates across shipping records ({gap_days} days apart)",
                    description=f"Document issue dates span {min_d.isoformat()} to {max_d.isoformat()} across linked documents.",
                    recommended_next_action="Verify issue dates across Commercial Invoice, Packing List, and Bill of Lading.",
                    supporting_evidence=[
                        _field_evidence(doc, field, idx)
                        for idx, (doc, field, _) in enumerate(parsed_dates, start=1)
                    ],
                )
            )

    return len(docs), discrepancies


def persist_discrepancy_exceptions(
    db: Session,
    *,
    shipment: Shipment,
    discrepancies: list[DiscrepancyItem],
    actor_type: str = "agent",
    actor_id: str = "validation_agent",
) -> list[ShipmentException]:
    """Create non-duplicate open exceptions for detected discrepancies."""
    open_statuses = {
        ExceptionStatus.OPEN.value,
        ExceptionStatus.INVESTIGATING.value,
        ExceptionStatus.PLAN_PENDING.value,
        ExceptionStatus.IN_PROGRESS.value,
        ExceptionStatus.VERIFICATION_PENDING.value,
    }
    existing_open = db.scalars(
        select(ShipmentException).where(
            ShipmentException.shipment_id == shipment.id,
            ShipmentException.organization_id == shipment.organization_id,
            ShipmentException.status.in_(open_statuses),
        )
    ).all()
    existing_keys = {(e.exception_type, e.title) for e in existing_open}

    created: list[ShipmentException] = []
    for item in discrepancies:
        key = (item.exception_type.value, item.title)
        if key in existing_keys:
            continue
        exc = ShipmentException(
            shipment_id=shipment.id,
            organization_id=shipment.organization_id,
            exception_type=item.exception_type.value,
            severity=item.severity.value,
            title=item.title,
            description=item.description,
            status=ExceptionStatus.OPEN.value,
            supporting_evidence=item.supporting_evidence,
            recommended_next_action=item.recommended_next_action,
            detected_at=utc_now(),
        )
        db.add(exc)
        db.flush()
        created.append(exc)
        existing_keys.add(key)

        record_audit_event(
            db,
            organization_id=shipment.organization_id,
            actor_type=actor_type,
            actor_id=actor_id,
            event_type="exception.created",
            entity_type="exception",
            entity_id=str(exc.id),
            event_payload={
                "shipment_id": str(shipment.id),
                "exception_type": exc.exception_type,
                "severity": exc.severity,
                "title": exc.title,
            },
        )
        create_notification(
            db,
            organization_id=shipment.organization_id,
            notification_type="exception_detected",
            severity="critical" if exc.severity == "critical" else "warning",
            title=f"Discrepancy detected: {exc.title}",
            message=f"{shipment.shipment_reference}: {exc.description[:180]}",
            entity_type="exception",
            entity_id=str(exc.id),
        )

    return created


def monitor_shipment_milestones(
    db: Session,
    *,
    shipment: Shipment,
    actor_id: str = "monitoring_agent",
) -> list[ShipmentException]:
    """Detect shipment delays, customs holds, and overdue ETAs from shipment state & events."""
    events = db.scalars(
        select(ShipmentEvent)
        .where(ShipmentEvent.shipment_id == shipment.id)
        .order_by(ShipmentEvent.event_time.desc())
    ).all()

    candidates: list[DiscrepancyItem] = []
    if shipment.status == "delayed":
        delay_ev = next((e for e in events if e.event_type == "delay_reported"), None)
        candidates.append(
            DiscrepancyItem(
                exception_type=ExceptionCategory.SHIPMENT_DELAY,
                severity=ExceptionSeverity.HIGH,
                title=f"Shipment delay detected for {shipment.shipment_reference}",
                description=(
                    delay_ev.description or delay_ev.title
                    if delay_ev
                    else "Shipment status indicates an active transit delay."
                ),
                recommended_next_action="Investigate carrier delay reason and notify customer with updated ETA.",
                supporting_evidence=(
                    [
                        {
                            "evidence_id": f"ev-ship-{delay_ev.id.hex[:8]}",
                            "shipment_event_id": str(delay_ev.id),
                            "event_type": delay_ev.event_type,
                            "title": delay_ev.title,
                            "location": delay_ev.location,
                            "event_time": delay_ev.event_time.isoformat(),
                        }
                    ]
                    if delay_ev
                    else []
                ),
            )
        )
    elif shipment.status == "customs_hold":
        candidates.append(
            DiscrepancyItem(
                exception_type=ExceptionCategory.CUSTOMS_DOCUMENTATION_ISSUE,
                severity=ExceptionSeverity.CRITICAL,
                title=f"Customs hold reported for {shipment.shipment_reference}",
                description="Shipment is currently on customs hold pending documentation or inspection.",
                recommended_next_action="Review customs documents and coordinate broker response.",
                supporting_evidence=[],
            )
        )

    eta_ev = next((e for e in events if e.event_type == "eta_updated"), None)
    if eta_ev is not None:
        candidates.append(
            DiscrepancyItem(
                exception_type=ExceptionCategory.ETA_CHANGE,
                severity=ExceptionSeverity.MEDIUM,
                title=f"ETA change recorded for {shipment.shipment_reference}",
                description=eta_ev.description or eta_ev.title,
                recommended_next_action="Confirm revised delivery schedule with consignee.",
                supporting_evidence=[
                    {
                        "evidence_id": f"ev-eta-{eta_ev.id.hex[:8]}",
                        "shipment_event_id": str(eta_ev.id),
                        "event_type": eta_ev.event_type,
                        "metadata": eta_ev.event_metadata,
                    }
                ],
            )
        )

    now = datetime.now(timezone.utc)
    if (
        shipment.expected_arrival is not None
        and shipment.actual_arrival is None
        and shipment.status not in {"delivered", "cancelled", "delayed"}
    ):
        exp = shipment.expected_arrival
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp < now:
            candidates.append(
                DiscrepancyItem(
                    exception_type=ExceptionCategory.SHIPMENT_DELAY,
                    severity=ExceptionSeverity.HIGH,
                    title=f"Overdue arrival milestone for {shipment.shipment_reference}",
                    description=f"Expected arrival ({exp.isoformat()}) has passed without arrival confirmation.",
                    recommended_next_action="Follow up with carrier on vessel/flight arrival status.",
                    supporting_evidence=[],
                )
            )

    created = persist_discrepancy_exceptions(
        db,
        shipment=shipment,
        discrepancies=candidates,
        actor_type="agent",
        actor_id=actor_id,
    )
    db.commit()
    return created
