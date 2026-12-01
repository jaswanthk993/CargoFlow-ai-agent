"""Synthetic Hackathon Demonstration generator & one-click Dubai logistics scenario."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pymupdf
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.orchestrator import AgentOrchestrator
from app.core.config import get_settings
from app.core.database import utc_now
from app.models.exception import ShipmentException
from app.models.resolution import CorrectiveAction
from app.models.shipment import Shipment, ShipmentEvent
from app.models.user import User
from app.schemas.document import DocumentType
from app.services import document_service
from app.services.audit_service import record_audit_event

DUBAI_DEMO_REFERENCE = "CF-DXB-2026-001"


def build_pdf_bytes(lines: list[str]) -> bytes:
    """Create a synthetic single-page PDF document from lines of text."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "\n".join(lines))
    data = doc.tobytes()
    doc.close()
    return data


def dubai_demo_pdf_specs() -> dict[str, tuple[DocumentType, list[str]]]:
    """Return synthetic PDF specs for the Dubai Jebel Ali Industrial precision valves scenario."""
    return {
        "cf_dxb_01_commercial_invoice_500.pdf": (
            DocumentType.COMMERCIAL_INVOICE,
            [
                "SYNTHETIC DEMO DATA - NOT A REAL COMMERCIAL INVOICE",
                "COMMERCIAL INVOICE",
                "Invoice Number: INV-DXB-2026-500",
                f"Shipment Reference: {DUBAI_DEMO_REFERENCE}",
                "Origin: Shanghai, China (CNSHA)",
                "Destination: Jebel Ali Port, Dubai, UAE (AEJEA)",
                "Product: Industrial precision valves",
                "Total Quantity: 500 units",
                "Gross Weight: 2,500 kg",
                "Date: 2026-11-20",
            ],
        ),
        "cf_dxb_02_packing_list_450.pdf": (
            DocumentType.PACKING_LIST,
            [
                "SYNTHETIC DEMO DATA - NOT A REAL PACKING LIST",
                "PACKING LIST",
                f"Shipment Reference: {DUBAI_DEMO_REFERENCE}",
                "Origin: Shanghai, China (CNSHA)",
                "Destination: Jebel Ali Port, Dubai, UAE (AEJEA)",
                "Product: Industrial precision valves",
                "Total Quantity: 450 units",
                "Gross Weight: 2,250 kg",
                "Date: 2026-11-20",
            ],
        ),
        "cf_dxb_03_bill_of_lading_450.pdf": (
            DocumentType.BILL_OF_LADING,
            [
                "SYNTHETIC DEMO DATA - NOT A REAL BILL OF LADING",
                "BILL OF LADING",
                "B/L Number: BL-DXB-2026-450",
                f"Shipment Reference: {DUBAI_DEMO_REFERENCE}",
                "Port of Loading: Shanghai, China (CNSHA)",
                "Port of Discharge: Jebel Ali Port, Dubai, UAE (AEJEA)",
                "Description: Industrial precision valves",
                "Total Quantity: 450 units",
                "Gross Weight: 2,250 kg",
                "Date: 2026-11-21",
            ],
        ),
        "cf_dxb_04_commercial_invoice_corrected_450.pdf": (
            DocumentType.COMMERCIAL_INVOICE,
            [
                "SYNTHETIC DEMO DATA - AMENDED COMMERCIAL INVOICE",
                "COMMERCIAL INVOICE",
                "Invoice Number: INV-DXB-2026-450-REV1",
                f"Shipment Reference: {DUBAI_DEMO_REFERENCE}",
                "Origin: Shanghai, China (CNSHA)",
                "Destination: Jebel Ali Port, Dubai, UAE (AEJEA)",
                "Product: Industrial precision valves",
                "Total Quantity: 450 units",
                "Gross Weight: 2,250 kg",
                "Supplier Note: Remaining 50 units removed from this shipment and scheduled for next lot.",
                "Date: 2026-11-24",
            ],
        ),
    }


def generate_hackathon_sample_pdfs(output_dir: Path) -> dict[str, Path]:
    """Write synthetic hackathon demo PDFs to disk for UI upload demonstrations."""
    output_dir.mkdir(parents=True, exist_ok=True)
    specs = {
        "01_commercial_invoice_1000.pdf": [
            "SYNTHETIC DEMO DATA - NOT A REAL COMMERCIAL INVOICE",
            "COMMERCIAL INVOICE",
            "Invoice Number: INV-DEMO-1000",
            "Shipment Reference: CF-DEMO-2026-1001",
            "Origin: Shanghai, CN (CNSHA)",
            "Destination: Los Angeles, US (USLAX)",
            "Product: Industrial Servo Motors (Demo)",
            "Total Quantity: 1,000 units",
            "Gross Weight: 4,000 kg",
            "Date: 2026-11-18",
        ],
        "02_packing_list_950.pdf": [
            "SYNTHETIC DEMO DATA - NOT A REAL PACKING LIST",
            "PACKING LIST",
            "Shipment Reference: CF-DEMO-2026-1001",
            "Origin: Shanghai, CN (CNSHA)",
            "Destination: Los Angeles, US (USLAX)",
            "Product: Industrial Servo Motors (Demo)",
            "Total Quantity: 950 units",
            "Gross Weight: 3,800 kg",
            "Date: 2026-11-18",
        ],
        "03_bill_of_lading_950.pdf": [
            "SYNTHETIC DEMO DATA - NOT A REAL BILL OF LADING",
            "BILL OF LADING",
            "B/L Number: BL-DEMO-950",
            "Shipment Reference: CF-DEMO-2026-1001",
            "Port of Loading: Shanghai, CN (CNSHA)",
            "Port of Discharge: Los Angeles, US (USLAX)",
            "Description: Industrial Servo Motors (Demo)",
            "Total Quantity: 950 units",
            "Gross Weight: 3,800 kg",
            "Date: 2026-11-19",
        ],
        "04_commercial_invoice_corrected_950.pdf": [
            "SYNTHETIC DEMO DATA - AMENDED COMMERCIAL INVOICE",
            "COMMERCIAL INVOICE",
            "Invoice Number: INV-DEMO-1000-REV1",
            "Shipment Reference: CF-DEMO-2026-1001",
            "Origin: Shanghai, CN (CNSHA)",
            "Destination: Los Angeles, US (USLAX)",
            "Product: Industrial Servo Motors (Demo)",
            "Total Quantity: 950 units",
            "Gross Weight: 3,800 kg",
            "Date: 2026-11-22",
        ],
    }
    for name, (_, lines) in dubai_demo_pdf_specs().items():
        specs[name] = lines

    written: dict[str, Path] = {}
    for filename, lines in specs.items():
        path = output_dir / filename
        path.write_bytes(build_pdf_bytes(lines))
        written[filename] = path
    return written


def reset_dubai_demo_scenario(db: Session, *, current_user: User) -> dict[str, Any]:
    """Isolated, repeatable one-click reset of CF-DXB-2026-001 (never deletes real records)."""
    existing = db.scalar(
        select(Shipment).where(
            Shipment.organization_id == current_user.organization_id,
            Shipment.shipment_reference == DUBAI_DEMO_REFERENCE,
        )
    )
    if existing is not None:
        db.delete(existing)
        db.commit()

    initial_eta = datetime(2026, 11, 28, 10, 0, tzinfo=timezone.utc)
    updated_eta = datetime(2026, 11, 30, 14, 0, tzinfo=timezone.utc)

    shipment = Shipment(
        organization_id=current_user.organization_id,
        shipment_reference=DUBAI_DEMO_REFERENCE,
        customer_reference="PO-DXB-VALVES-2026",
        origin="Shanghai, China",
        destination="Jebel Ali Port, Dubai, UAE",
        carrier_name="Maersk Line (Simulated Demo)",
        transport_mode="ocean",
        expected_departure=datetime(2026, 11, 18, 8, 0, tzinfo=timezone.utc),
        expected_arrival=updated_eta,
        status="delayed",
    )
    db.add(shipment)
    db.flush()

    db.add(
        ShipmentEvent(
            shipment_id=shipment.id,
            organization_id=current_user.organization_id,
            event_type="shipment_created",
            title="Dubai Demo Shipment Created (Initial ETA: 28 Nov 2026)",
            description="Synthetic Dubai logistics demonstration for Industrial precision valves (500 units ordered).",
            location="Shanghai, China",
            event_time=utc_now(),
            source="demo_fixture",
            event_metadata={"initial_eta": initial_eta.isoformat(), "is_simulated": True},
        )
    )
    db.add(
        ShipmentEvent(
            shipment_id=shipment.id,
            organization_id=current_user.organization_id,
            event_type="eta_updated",
            title="Simulated Carrier ETA Change: 28 Nov -> 30 Nov 2026",
            description="Simulated vessel berth congestion shifted Jebel Ali Port ETA by +2 days.",
            location="Jebel Ali Port, Dubai, UAE",
            event_time=utc_now(),
            source="simulated_carrier",
            event_metadata={
                "previous_eta": initial_eta.isoformat(),
                "updated_eta": updated_eta.isoformat(),
                "is_simulated": True,
            },
        )
    )
    db.commit()
    db.refresh(shipment)

    specs = dubai_demo_pdf_specs()
    for fname in (
        "cf_dxb_01_commercial_invoice_500.pdf",
        "cf_dxb_02_packing_list_450.pdf",
        "cf_dxb_03_bill_of_lading_450.pdf",
    ):
        doc_type, lines = specs[fname]
        document_service.upload_shipment_document(
            db,
            shipment_id=shipment.id,
            current_user=current_user,
            filename=fname,
            mime_type="application/pdf",
            content=build_pdf_bytes(lines),
            declared_document_type=doc_type,
            auto_process=True,
        )

    orchestrator = AgentOrchestrator()
    wf = orchestrator.start_discrepancy_workflow(
        db,
        current_user=current_user,
        shipment_id=shipment.id,
        force_new=True,
    )

    open_excs = list(
        db.scalars(
            select(ShipmentException)
            .where(
                ShipmentException.shipment_id == shipment.id,
                ShipmentException.organization_id == current_user.organization_id,
            )
            .order_by(ShipmentException.created_at.desc())
        ).all()
    )

    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=str(current_user.id),
        event_type="demo.dubai_scenario_reset",
        entity_type="shipment",
        entity_id=str(shipment.id),
        event_payload={"shipment_reference": DUBAI_DEMO_REFERENCE, "workflow_id": str(wf.id)},
    )
    db.commit()

    settings = get_settings()
    return {
        "shipment_id": str(shipment.id),
        "shipment_reference": shipment.shipment_reference,
        "workflow_id": str(wf.id),
        "exception_ids": [str(e.id) for e in open_excs],
        "ai_provider": settings.ai_provider,
        "is_deterministic_mode": settings.ai_provider in {"local", "mock"},
        "message": "Dubai logistics demo CF-DXB-2026-001 reset and discrepancy detected.",
    }


def submit_dubai_corrected_evidence(db: Session, *, current_user: User) -> dict[str, Any]:
    """Upload corrected 450-unit invoice + supplier confirmation to CF-DXB-2026-001."""
    shipment = db.scalar(
        select(Shipment).where(
            Shipment.organization_id == current_user.organization_id,
            Shipment.shipment_reference == DUBAI_DEMO_REFERENCE,
        )
    )
    if shipment is None:
        return reset_dubai_demo_scenario(db, current_user=current_user)

    doc_type, lines = dubai_demo_pdf_specs()["cf_dxb_04_commercial_invoice_corrected_450.pdf"]
    doc = document_service.upload_shipment_document(
        db,
        shipment_id=shipment.id,
        current_user=current_user,
        filename="cf_dxb_04_commercial_invoice_corrected_450.pdf",
        mime_type="application/pdf",
        content=build_pdf_bytes(lines),
        declared_document_type=doc_type,
        auto_process=True,
    )

    # Record ETA confirmation event & mark shipment in_transit so delay criteria pass if applicable
    shipment.status = "in_transit"
    db.add(
        ShipmentEvent(
            shipment_id=shipment.id,
            organization_id=current_user.organization_id,
            event_type="eta_updated",
            title="Simulated Supplier & Carrier Confirmation Received",
            description="Supplier confirmed 450 units shipped (50 units removed); revised ETA 30 Nov 2026 confirmed.",
            location="Jebel Ali Port, Dubai, UAE",
            event_time=utc_now(),
            source="simulated_supplier",
            event_metadata={"corrected_document_id": str(doc.id), "is_simulated": True},
        )
    )

    actions = list(
        db.scalars(
            select(CorrectiveAction)
            .join(ShipmentException, CorrectiveAction.exception_id == ShipmentException.id)
            .where(
                ShipmentException.shipment_id == shipment.id,
                CorrectiveAction.organization_id == current_user.organization_id,
            )
        ).all()
    )
    for act in actions:
        ev = list(act.completion_evidence or [])
        ev.append(
            {
                "note": "Supplier confirmed remaining 50 units removed; amended 450-unit Commercial Invoice attached (Simulated Demo).",
                "document_id": str(doc.id),
                "attached_by": current_user.email,
                "attached_at": utc_now().isoformat(),
            }
        )
        act.completion_evidence = ev
        act.status = "completed"
        act.completed_at = utc_now()

    db.commit()
    return {
        "shipment_id": str(shipment.id),
        "corrected_document_id": str(doc.id),
        "updated_actions": len(actions),
        "message": "Corrected 450-unit Commercial Invoice and supplier confirmation attached.",
    }


if __name__ == "__main__":
    out = Path(__file__).resolve().parents[2] / "demo_documents"
    files = generate_hackathon_sample_pdfs(out)
    for name, path in files.items():
        print(f"Generated synthetic demo PDF: {name} -> {path}")
