"""
Generate five clean test PDFs for the Happy Path test case.

Output: tests/fixtures/happy_path/01..05_*.pdf
"""

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas


OUT_DIR = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "happy_path"

DOCS = [
    {
        "file": "01_supply_agreement.pdf",
        "title": "Master Supply Agreement - Northfield Logistics / Harbor Point Manufacturing",
        "author": "Northfield Logistics Ltd. Legal Department",
        "subject": "Master Supply Agreement No. MSA-2024-017",
        "keywords": "contract, supply agreement, Northfield, Harbor Point, 2024",
        "created": "D:20240115090000+00'00'",
        "heading": "MASTER SUPPLY AGREEMENT",
        "body": [
            "Agreement No.: MSA-2024-017",
            "Effective Date: 15-01-2024",
            "",
            'This Master Supply Agreement (the "Agreement") is entered into on 15-01-2024 between',
            'Northfield Logistics Ltd. ("Buyer"), represented by Margaret Chen, Chief Procurement Officer,',
            'and Harbor Point Manufacturing Inc. ("Supplier"), represented by David Okafor, Vice President of Sales.',
            "",
            "1. Scope. Supplier shall deliver 2,000 industrial pallet units per month to Buyer's",
            "   Rotterdam distribution centre.",
            "2. Delivery Schedule. First delivery is due on 01-03-2024 and monthly thereafter.",
            "3. Price. EUR 48.50 per unit, invoiced monthly, payable within 30 days.",
            "4. Delay Penalty. A penalty of 2% of the monthly invoice applies for each week of delay.",
            "5. Term. This Agreement runs for 24 months unless terminated under Clause 9.",
            "9. Termination. Either party may terminate on 30 days written notice following a",
            "   material breach that remains uncured for 21 days.",
            "",
            "Signed on 15-01-2024.",
            "Margaret Chen, Northfield Logistics Ltd.        David Okafor, Harbor Point Manufacturing Inc.",
        ],
    },
    {
        "file": "02_delivery_notice.pdf",
        "title": "Delivery Delay Notice - April 2024 Shipment",
        "author": "Harbor Point Manufacturing Inc. Operations",
        "subject": "Notice of delayed delivery under MSA-2024-017",
        "keywords": "delivery, delay, notice, Harbor Point, April 2024",
        "created": "D:20240410143000+00'00'",
        "heading": "DELIVERY DELAY NOTICE",
        "body": [
            "Date: 10-04-2024",
            "To: Margaret Chen, Chief Procurement Officer, Northfield Logistics Ltd.",
            "From: Priya Raman, Operations Manager, Harbor Point Manufacturing Inc.",
            "Reference: Master Supply Agreement MSA-2024-017",
            "",
            "Dear Ms. Chen,",
            "",
            "We write to inform you that the April 2024 shipment of 2,000 pallet units, originally",
            "scheduled for 01-04-2024, has been delayed due to a raw material shortage at our",
            "Gdansk facility. The revised delivery date is 24-04-2024.",
            "",
            "The January, February and March 2024 shipments were delivered on schedule on",
            "01-03-2024 (first delivery) and 01-04-2024 was the first missed date.",
            "",
            "We acknowledge the delay penalty provisions of Clause 4 and will reflect the",
            "adjustment in the April invoice.",
            "",
            "Sincerely,",
            "Priya Raman",
            "Operations Manager, Harbor Point Manufacturing Inc.",
        ],
    },
    {
        "file": "03_breach_letter.pdf",
        "title": "Notice of Material Breach - MSA-2024-017",
        "author": "Thomas Alvarez, Counsel, Northfield Logistics Ltd.",
        "subject": "Formal notice of material breach and cure period",
        "keywords": "breach, notice, cure period, Northfield, legal",
        "created": "D:20240522110000+00'00'",
        "heading": "NOTICE OF MATERIAL BREACH",
        "body": [
            "Date: 22-05-2024",
            "To: David Okafor, Vice President of Sales, Harbor Point Manufacturing Inc.",
            "From: Thomas Alvarez, Senior Counsel, Northfield Logistics Ltd.",
            "Reference: Master Supply Agreement MSA-2024-017 dated 15-01-2024",
            "",
            "Dear Mr. Okafor,",
            "",
            "This letter constitutes formal notice of material breach under Clause 9 of the Agreement.",
            "",
            "The April 2024 shipment, due 01-04-2024, was delivered on 24-04-2024, a delay of",
            "23 days. The May 2024 shipment, due 01-05-2024, has not been delivered as of the date",
            "of this letter. Only 1,200 of the 2,000 April units passed Buyer's quality inspection.",
            "",
            "Northfield Logistics Ltd. requires that Harbor Point Manufacturing Inc. cure these",
            "breaches within 21 days, that is, by 12-06-2024, failing which Northfield reserves the",
            "right to terminate the Agreement and claim damages.",
            "",
            "Yours faithfully,",
            "Thomas Alvarez, Senior Counsel, Northfield Logistics Ltd.",
        ],
    },
    {
        "file": "04_meeting_minutes.pdf",
        "title": "Minutes of Settlement Meeting - 18 June 2024",
        "author": "Northfield Logistics Ltd.",
        "subject": "Settlement discussion between Northfield and Harbor Point",
        "keywords": "meeting minutes, settlement, negotiation, June 2024",
        "created": "D:20240618160000+00'00'",
        "heading": "MINUTES OF SETTLEMENT MEETING",
        "body": [
            "Date of Meeting: 18-06-2024",
            "Location: Northfield Logistics Ltd. head office, Amsterdam",
            "",
            "Attendees:",
            "  - Margaret Chen, Chief Procurement Officer, Northfield Logistics Ltd.",
            "  - Thomas Alvarez, Senior Counsel, Northfield Logistics Ltd.",
            "  - David Okafor, Vice President of Sales, Harbor Point Manufacturing Inc.",
            "  - Sarah Whitfield, General Counsel, Harbor Point Manufacturing Inc.",
            "",
            "1. Mr. Alvarez summarised the Notice of Material Breach dated 22-05-2024 and confirmed",
            "   the cure deadline of 12-06-2024 had passed without full cure.",
            "2. Mr. Okafor confirmed the May shipment was delivered on 09-06-2024 with 1,850 units.",
            "3. Ms. Whitfield proposed a credit of EUR 42,000 against outstanding penalties.",
            "4. Ms. Chen stated Northfield would consider the proposal and respond by 05-07-2024.",
            "5. No agreement was reached. Parties agreed to reconvene if a written proposal is received.",
            "",
            "Minutes recorded by Thomas Alvarez and circulated on 19-06-2024.",
        ],
    },
    {
        "file": "05_termination_letter.pdf",
        "title": "Notice of Termination - MSA-2024-017",
        "author": "Margaret Chen, Northfield Logistics Ltd.",
        "subject": "Termination of Master Supply Agreement under Clause 9",
        "keywords": "termination, notice, Clause 9, Northfield, July 2024",
        "created": "D:20240730100000+00'00'",
        "heading": "NOTICE OF TERMINATION",
        "body": [
            "Date: 30-07-2024",
            "To: David Okafor, Vice President of Sales, Harbor Point Manufacturing Inc.",
            "From: Margaret Chen, Chief Procurement Officer, Northfield Logistics Ltd.",
            "Reference: Master Supply Agreement MSA-2024-017 dated 15-01-2024",
            "",
            "Dear Mr. Okafor,",
            "",
            "Further to the Notice of Material Breach dated 22-05-2024 and the settlement meeting",
            "held on 18-06-2024, Northfield Logistics Ltd. did not receive a written settlement",
            "proposal by 05-07-2024.",
            "",
            "Pursuant to Clause 9 of the Agreement, Northfield Logistics Ltd. hereby gives 30 days",
            "notice of termination. The Agreement will terminate effective 29-08-2024.",
            "",
            "Northfield reserves all rights to recover delay penalties and damages arising from the",
            "April and May 2024 shipments.",
            "",
            "Yours sincerely,",
            "Margaret Chen",
            "Chief Procurement Officer, Northfield Logistics Ltd.",
        ],
    },
]


def build_pdf(doc: dict) -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / doc["file"]
    c = canvas.Canvas(str(path), pagesize=A4)
    width, height = A4

    c.setTitle(doc["title"])
    c.setAuthor(doc["author"])
    c.setSubject(doc["subject"])
    c.setKeywords(doc["keywords"])
    c.setCreator("make_happy_path_fixtures.py")
    c._doc.info.creationDate = doc["created"]
    c._doc.info.modDate = doc["created"]
    c._doc.info.producer = "Litigation Workspace Test Fixtures"

    y = height - 2.5 * cm
    c.setFont("Helvetica-Bold", 14)
    c.drawString(2 * cm, y, doc["heading"])
    y -= 1.2 * cm
    c.setFont("Helvetica", 10)

    for line in doc["body"]:
        if y < 2.5 * cm:
            c.showPage()
            c.setFont("Helvetica", 10)
            y = height - 2.5 * cm
        c.drawString(2 * cm, y, line)
        y -= 0.55 * cm

    c.showPage()
    c.save()
    return path


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for doc in DOCS:
        path = build_pdf(doc)
        print(f"Created {path}")
    print(f"\n{len(DOCS)} happy-path fixture PDFs written to {OUT_DIR.resolve()}")


if __name__ == "__main__":
    main()
