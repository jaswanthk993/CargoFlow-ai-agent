"""Development demo data seeder (clearly labeled synthetic demo data)."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.security import UserRole, hash_password
from app.models.organization import Organization
from app.models.shipment import Shipment, ShipmentEvent
from app.models.user import User

DEMO_ORG_NAME = "Pacific Horizon Logistics (Demo)"

DEMO_USERS = [
    {
        "name": "Elena Vance (Demo Ops Manager)",
        "email": "ops.manager@cargoflow.demo",
        "password": "DemoPassword123!",
        "role": UserRole.OPS_MANAGER.value,
    },
    {
        "name": "Marcus Chen (Demo Coordinator)",
        "email": "coordinator@cargoflow.demo",
        "password": "DemoPassword123!",
        "role": UserRole.COORDINATOR.value,
    },
    {
        "name": "Priya Patel (Demo Importer)",
        "email": "importer@cargoflow.demo",
        "password": "DemoPassword123!",
        "role": UserRole.CUSTOMER.value,
    },
    {
        "name": "David Thorne (Demo Admin)",
        "email": "admin@cargoflow.demo",
        "password": "DemoPassword123!",
        "role": UserRole.ADMIN.value,
    },
]


def seed_demo_data(db: Session) -> Organization:
    """Create synthetic demo organization, users, and sample shipments if absent."""
    org = db.scalar(select(Organization).where(Organization.name == DEMO_ORG_NAME))
    if org is None:
        org = Organization(name=DEMO_ORG_NAME, organization_type="freight_forwarder")
        db.add(org)
        db.flush()

    for user_spec in DEMO_USERS:
        existing = db.scalar(select(User).where(User.email == user_spec["email"]))
        if existing is None:
            db.add(
                User(
                    name=user_spec["name"],
                    email=user_spec["email"],
                    password_hash=hash_password(user_spec["password"]),
                    role=user_spec["role"],
                    organization_id=org.id,
                    is_active=True,
                )
            )

    now = datetime.now(timezone.utc)
    demo_shipments = [
        {
            "shipment_reference": "CF-DEMO-2026-1001",
            "customer_reference": "PO-ACME-8841",
            "origin": "Shanghai, CN (CNSHA)",
            "destination": "Los Angeles, US (USLAX)",
            "carrier_name": "Pacific Star Line (Demo)",
            "transport_mode": "ocean",
            "expected_departure": now - timedelta(days=9),
            "expected_arrival": now + timedelta(days=4),
            "actual_departure": now - timedelta(days=9),
            "status": "in_transit",
            "events": [
                ("shipment.created", "Shipment booked & manifested (Synthetic Demo)", "Shanghai, CN", now - timedelta(days=10)),
                ("departure", "Vessel departed origin terminal (Synthetic Demo)", "Port of Shanghai", now - timedelta(days=9)),
            ],
        },
        {
            "shipment_reference": "CF-DEMO-2026-1002",
            "customer_reference": "PO-NORDIC-4410",
            "origin": "Rotterdam, NL (NLRTM)",
            "destination": "Newark, US (USEWR)",
            "carrier_name": "Atlantic Freightways (Demo)",
            "transport_mode": "ocean",
            "expected_departure": now - timedelta(days=12),
            "expected_arrival": now + timedelta(days=3),
            "actual_departure": now - timedelta(days=11),
            "status": "delayed",
            "events": [
                ("shipment.created", "Shipment booked & manifested (Synthetic Demo)", "Rotterdam, NL", now - timedelta(days=13)),
                ("delay_reported", "Simulated feeder vessel congestion (+48h ETA slip)", "North Atlantic", now - timedelta(days=2)),
            ],
        },
        {
            "shipment_reference": "CF-DEMO-2026-1003",
            "customer_reference": "PO-APEX-9920",
            "origin": "Shenzhen, CN (CNSZX)",
            "destination": "Chicago, US (USORD)",
            "carrier_name": "SkyBridge Cargo (Demo)",
            "transport_mode": "air",
            "expected_departure": now - timedelta(days=4),
            "expected_arrival": now - timedelta(days=1),
            "actual_departure": now - timedelta(days=4),
            "actual_arrival": now - timedelta(days=1),
            "status": "delivered",
            "events": [
                ("shipment.created", "Air waybill created (Synthetic Demo)", "Shenzhen, CN", now - timedelta(days=5)),
                ("delivered", "Cargo cleared and delivered to consignee (Synthetic Demo)", "Chicago, US", now - timedelta(days=1)),
            ],
        },
    ]

    for spec in demo_shipments:
        existing_ship = db.scalar(
            select(Shipment).where(
                Shipment.organization_id == org.id,
                Shipment.shipment_reference == spec["shipment_reference"],
            )
        )
        if existing_ship is None:
            shipment = Shipment(
                organization_id=org.id,
                shipment_reference=spec["shipment_reference"],
                customer_reference=spec["customer_reference"],
                origin=spec["origin"],
                destination=spec["destination"],
                carrier_name=spec["carrier_name"],
                transport_mode=spec["transport_mode"],
                expected_departure=spec["expected_departure"],
                expected_arrival=spec["expected_arrival"],
                actual_departure=spec.get("actual_departure"),
                actual_arrival=spec.get("actual_arrival"),
                status=spec["status"],
            )
            db.add(shipment)
            db.flush()
            for ev_type, title, loc, ev_time in spec["events"]:
                db.add(
                    ShipmentEvent(
                        shipment_id=shipment.id,
                        organization_id=org.id,
                        event_type=ev_type,
                        title=title,
                        location=loc,
                        event_time=ev_time,
                        source="simulator",
                        event_metadata={"synthetic_demo": True},
                    )
                )

    db.commit()
    return org


if __name__ == "__main__":
    with SessionLocal() as session:
        seeded_org = seed_demo_data(session)
        print(f"Seeded demo organization: {seeded_org.name} ({seeded_org.id})")
