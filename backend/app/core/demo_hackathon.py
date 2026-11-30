"""Synthetic Hackathon Demonstration generator (PRD Section 11).

Generates clearly labeled synthetic shipment documents matching the PRD Section 11 scenario:
- Commercial Invoice: 1,000 units
- Packing List: 950 units
- Bill of Lading: 950 units
- Corrected Commercial Invoice: 950 units (for verification step)
"""

from pathlib import Path

import pymupdf


def build_pdf_bytes(lines: list[str]) -> bytes:
    """Create a synthetic single-page PDF document from lines of text."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "\n".join(lines))
    data = doc.tobytes()
    doc.close()
    return data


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

    written: dict[str, Path] = {}
    for filename, lines in specs.items():
        path = output_dir / filename
        path.write_bytes(build_pdf_bytes(lines))
        written[filename] = path
    return written


if __name__ == "__main__":
    out = Path(__file__).resolve().parents[2] / "demo_documents"
    files = generate_hackathon_sample_pdfs(out)
    for name, path in files.items():
        print(f"Generated synthetic demo PDF: {name} -> {path}")
