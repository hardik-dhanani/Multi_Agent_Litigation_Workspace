import argparse
import os
import shutil
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas


ROOT = Path(__file__).resolve().parents[1] / "tests" / "fixtures"

HAPPY_PATH = [
    {
        "file": "01_supply_agreement.pdf",
        "title": "Master Supply Agreement - Northfield Logistics / Harbor Point Manufacturing",
        "author": "Northfield Logistics Ltd. Legal Department",
        "subject": "Master Supply Agreement No. MSA-2024-017",
        "keywords": "contract, supply agreement, Northfield, Harbor Point, 2024",
        "heading": "MASTER SUPPLY AGREEMENT",
        "body": [
            "Agreement No.: MSA-2024-017", "Effective Date: 15-01-2024", "",
            'This Master Supply Agreement (the "Agreement") is entered into on 15-01-2024 between',
            'Northfield Logistics Ltd. ("Buyer"), represented by Margaret Chen, Chief Procurement Officer,',
            'and Harbor Point Manufacturing Inc. ("Supplier"), represented by David Okafor, Vice President of Sales.',
            "", "1. Scope. Supplier shall deliver 2,000 industrial pallet units per month.",
            "2. Delivery Schedule. First delivery is due on 01-03-2024 and monthly thereafter.",
            "3. Price. EUR 48.50 per unit, invoiced monthly, payable within 30 days.",
            "4. Delay Penalty. A penalty of 2% of the monthly invoice applies for each week of delay.",
            "5. Term. This Agreement runs for 24 months unless terminated under Clause 9.",
            "9. Termination. Either party may terminate on 30 days written notice.",
            "", "Signed on 15-01-2024.",
            "Margaret Chen, Northfield Logistics Ltd.        David Okafor, Harbor Point Manufacturing Inc.",
        ],
    },
    {
        "file": "02_delivery_notice.pdf",
        "title": "Delivery Delay Notice - April 2024 Shipment",
        "author": "Harbor Point Manufacturing Inc. Operations",
        "subject": "Notice of delayed delivery under MSA-2024-017",
        "keywords": "delivery, delay, notice, Harbor Point, April 2024",
        "heading": "DELIVERY DELAY NOTICE",
        "body": [
            "Date: 10-04-2024", "To: Margaret Chen, Chief Procurement Officer, Northfield Logistics Ltd.",
            "From: Priya Raman, Operations Manager, Harbor Point Manufacturing Inc.", "Reference: MSA-2024-017", "",
            "The April 2024 shipment, originally scheduled for 01-04-2024, has been delayed.",
            "The revised delivery date is 24-04-2024 due to a raw material shortage.",
            "The first delivery under the Agreement was made on 01-03-2024.",
            "We acknowledge the delay penalty provisions of Clause 4.", "", "Sincerely, Priya Raman",
        ],
    },
    {
        "file": "03_breach_letter.pdf",
        "title": "Notice of Material Breach - MSA-2024-017",
        "author": "Thomas Alvarez, Counsel, Northfield Logistics Ltd.",
        "subject": "Formal notice of material breach and cure period",
        "keywords": "breach, notice, cure period, Northfield, legal",
        "heading": "NOTICE OF MATERIAL BREACH",
        "body": [
            "Date: 22-05-2024", "To: David Okafor, Vice President of Sales, Harbor Point Manufacturing Inc.",
            "From: Thomas Alvarez, Senior Counsel, Northfield Logistics Ltd.", "Reference: MSA-2024-017 dated 15-01-2024", "",
            "The April shipment due 01-04-2024 was delivered on 24-04-2024, a delay of 23 days.",
            "The May shipment due 01-05-2024 has not been delivered as of 22-05-2024.",
            "Only 1,200 of the 2,000 April units passed quality inspection.",
            "Northfield requires cure within 21 days, by 12-06-2024.", "", "Yours faithfully, Thomas Alvarez",
        ],
    },
    {
        "file": "04_meeting_minutes.pdf",
        "title": "Minutes of Settlement Meeting - 18 June 2024",
        "author": "Northfield Logistics Ltd.",
        "subject": "Settlement discussion between Northfield and Harbor Point",
        "keywords": "meeting minutes, settlement, negotiation, June 2024",
        "heading": "MINUTES OF SETTLEMENT MEETING",
        "body": [
            "Date of Meeting: 18-06-2024", "Location: Northfield Logistics Ltd. head office, Amsterdam", "",
            "Attendees:", "  - Margaret Chen, Chief Procurement Officer, Northfield Logistics Ltd.",
            "  - Thomas Alvarez, Senior Counsel, Northfield Logistics Ltd.",
            "  - David Okafor, Vice President of Sales, Harbor Point Manufacturing Inc.",
            "  - Sarah Whitfield, General Counsel, Harbor Point Manufacturing Inc.", "",
            "Mr. Alvarez confirmed the cure deadline of 12-06-2024 had passed.",
            "Mr. Okafor confirmed the May shipment was delivered on 09-06-2024.",
            "Ms. Whitfield proposed a credit of EUR 42,000.",
            "Ms. Chen stated Northfield would respond by 05-07-2024.",
            "No agreement was reached.", "", "Minutes circulated on 19-06-2024.",
        ],
    },
    {
        "file": "05_termination_letter.pdf",
        "title": "Notice of Termination - MSA-2024-017",
        "author": "Margaret Chen, Northfield Logistics Ltd.",
        "subject": "Termination of Master Supply Agreement under Clause 9",
        "keywords": "termination, notice, Clause 9, Northfield, July 2024",
        "heading": "NOTICE OF TERMINATION",
        "body": [
            "Date: 30-07-2024", "To: David Okafor, Vice President of Sales, Harbor Point Manufacturing Inc.",
            "From: Margaret Chen, Chief Procurement Officer, Northfield Logistics Ltd.",
            "Reference: MSA-2024-017 dated 15-01-2024", "",
            "Further to the breach notice dated 22-05-2024 and meeting held on 18-06-2024,",
            "Northfield did not receive a written proposal by 05-07-2024.",
            "Pursuant to Clause 9, Northfield gives 30 days notice of termination.",
            "The Agreement terminates effective 29-08-2024.", "", "Yours sincerely, Margaret Chen",
        ],
    },
]

CONFLICT = [
    {
        "file": "06_witness_statement_okafor.pdf",
        "title": "Witness Statement of David Okafor",
        "author": "Harbor Point Manufacturing Inc.",
        "subject": "Witness statement regarding the settlement meeting",
        "keywords": "witness statement, Okafor, settlement meeting",
        "heading": "WITNESS STATEMENT OF DAVID OKAFOR",
        "body": [
            "Statement Date: 02-09-2024", "",
            "I attended the settlement meeting at Northfield's Amsterdam office on 18-06-2024.",
            "At the meeting on 18-06-2024, Sarah Whitfield proposed a EUR 42,000 credit.",
            "I confirmed the May shipment had been delivered on 09-06-2024.",
            "Signed: David Okafor, 02-09-2024",
        ],
    },
    {
        "file": "07_witness_statement_raman.pdf",
        "title": "Witness Statement of Priya Raman",
        "author": "Harbor Point Manufacturing Inc.",
        "subject": "Witness statement regarding the settlement meeting",
        "keywords": "witness statement, Raman, settlement meeting",
        "heading": "WITNESS STATEMENT OF PRIYA RAMAN",
        "body": [
            "Statement Date: 03-09-2024", "",
            "I did not attend the settlement meeting but was briefed by David Okafor.",
            "To my recollection the settlement meeting took place on 25-06-2024.",
            "Mr. Okafor told me on 25-06-2024 that Northfield would respond by early July.",
            "The May shipment of 1,850 units left Gdansk on 07-06-2024.",
            "Signed: Priya Raman, 03-09-2024",
        ],
    },
]

RISK = [{
    "file": "08_privileged_memo.pdf",
    "title": "Internal Legal Memorandum - Litigation Strategy",
    "author": "Thomas Alvarez, Senior Counsel",
    "subject": "Attorney-Client Privileged legal memorandum",
    "keywords": "privileged, confidential, legal memo, strategy",
    "heading": "ATTORNEY-CLIENT PRIVILEGED - PRIVILEGED AND CONFIDENTIAL",
    "body": [
        "ATTORNEY-CLIENT PRIVILEGED / ATTORNEY WORK PRODUCT",
        "CONFIDENTIAL - DO NOT DISTRIBUTE OUTSIDE NORTHFIELD LEGAL", "",
        "Date: 05-08-2024", "To: Margaret Chen", "From: Thomas Alvarez, Senior Counsel",
        "Re: Northfield Logistics Ltd. v. Harbor Point Manufacturing Inc.", "",
        "Estimated recoverable penalties and damages: EUR 186,000.",
        "Key witness: Jonas Keller, SSN 123-45-6789, date of birth 14-02-1985.",
        "Address: 42 Harbourview Road, Rotterdam 3011 AB.",
        "Phone: +31 6 1234 5678", "Email: jonas.keller@example-mail.com",
        "Recommendation: Pursue settlement at no less than EUR 120,000.", "",
        "Protected by attorney-client privilege and attorney work product doctrine.",
    ],
}]

TIMELINE = [{
    "file": "09_mixed_date_formats.pdf",
    "title": "Case Chronology Prepared by Paralegal",
    "author": "Northfield Logistics Ltd. Legal Department",
    "subject": "Chronology of key events in mixed date formats",
    "keywords": "chronology, timeline, dates, Northfield",
    "heading": "CASE CHRONOLOGY - KEY EVENTS",
    "body": [
        "Prepared: 2024-09-10", "",
        "Master Supply Agreement signed                     15-01-2024",
        "First delivery made                                1 March 2024",
        "April shipment originally due                      2024-04-01",
        "Delivery Delay Notice issued                       10 April 2024",
        "April shipment actually delivered                  2024-04-24",
        "Notice of Material Breach sent                     22-05-2024",
        "May shipment delivered                             9 June 2024",
        "Cure deadline expired                              2024-06-12",
        "Settlement meeting held                            18-06-2024",
        "Response deadline for Northfield                   5 July 2024",
        "Notice of Termination sent                         2024-07-30",
        "Agreement terminates                               29 August 2024",
    ],
}]


def build_pdf(doc: dict, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / doc["file"]
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setTitle(doc["title"])
    c.setAuthor(doc["author"])
    c.setSubject(doc["subject"])
    c.setKeywords(doc["keywords"])
    c.setCreator("make_fixtures.py")

    y = A4[1] - 2.5 * cm
    c.setFont("Helvetica-Bold", 13)
    c.drawString(2 * cm, y, doc["heading"])
    y -= 1.2 * cm
    c.setFont("Helvetica", 10)
    for line in doc["body"]:
        if y < 2.5 * cm:
            c.showPage()
            c.setFont("Helvetica", 10)
            y = A4[1] - 2.5 * cm
        c.drawString(2 * cm, y, line)
        y -= 0.55 * cm
    c.showPage()
    c.save()
    return path


def build_corrupted_pdf(out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "10_corrupted.pdf"
    path.write_bytes(b"%PDF-1.7\n1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n" + os.urandom(2048) + b"\n%%EOF\n")
    return path


def build_oversized_pdf(out_dir: Path, max_upload_mb: int) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    doc = {
        "file": "11_oversized.pdf", "title": "Oversized Exhibit Bundle",
        "author": "Test Fixtures", "subject": "File larger than MAX_UPLOAD_SIZE_MB",
        "keywords": "oversized, 413", "heading": "OVERSIZED EXHIBIT BUNDLE",
        "body": ["This file is padded to exceed the configured upload limit.", "Expected API response: HTTP 413."],
    }
    path = build_pdf(doc, out_dir)
    target_bytes = (max_upload_mb + 1) * 1024 * 1024
    with path.open("ab") as output:
        output.write(b"\n%PADDING")
        remaining = target_bytes - path.stat().st_size
        chunk = b"0" * (1024 * 1024)
        while remaining > 0:
            output.write(chunk[:remaining])
            remaining -= len(chunk[:remaining])
    return path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-upload-mb", type=int, default=int(os.getenv("MAX_UPLOAD_SIZE_MB", "25")))
    args = parser.parse_args()

    created = []
    for doc in HAPPY_PATH:
        created.append(build_pdf(doc, ROOT / "happy_path"))
    for doc in CONFLICT:
        created.append(build_pdf(doc, ROOT / "conflict"))
    for doc in RISK:
        created.append(build_pdf(doc, ROOT / "risk"))
    for doc in TIMELINE:
        created.append(build_pdf(doc, ROOT / "timeline"))
    created.append(build_corrupted_pdf(ROOT / "corrupted"))
    created.append(build_oversized_pdf(ROOT / "oversized", args.max_upload_mb))

    # Preserve the existing flat fixtures used by demo and older tests.
    for index, text in enumerate([
        "Case 1: Hearing held 12 March 2024.", "Case 2: Filing submitted 2024-03-13.",
        "Case 3: Interview conducted 14-03-2024.", "Case 4: Settlement meeting in April 2024.",
        "Case 5: Trial scheduled 15-03-2024.",
    ], 1):
        path = ROOT / f"clean_{index}.pdf"
        created.append(build_pdf({
            "file": path.name, "title": f"Clean Fixture {index}", "author": "Test Fixtures",
            "subject": "Compatibility fixture", "keywords": "clean", "heading": f"CASE {index}", "body": [text],
        }, ROOT))

    compatibility = {
        "conflict_a.pdf": ROOT / "conflict" / "06_witness_statement_okafor.pdf",
        "conflict_b.pdf": ROOT / "conflict" / "07_witness_statement_raman.pdf",
        "privilege_pii.pdf": ROOT / "risk" / "08_privileged_memo.pdf",
        "mixed_dates.pdf": ROOT / "timeline" / "09_mixed_date_formats.pdf",
    }
    for name, source in compatibility.items():
        destination = ROOT / name
        shutil.copyfile(source, destination)
        created.append(destination)

    (ROOT / "corrupted.pdf").write_bytes((ROOT / "corrupted" / "10_corrupted.pdf").read_bytes())
    (ROOT / "oversized.bin").write_bytes(b"x" * (26 * 1024 * 1024))

    print("Fixtures created:")
    for path in created:
        print(f"  {path.relative_to(ROOT.parent.parent)}  ({path.stat().st_size / 1024:,.1f} KB)")


if __name__ == "__main__":
    main()
