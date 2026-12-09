import json
import os
import time

import httpx


BASE_URL = os.getenv("DEMO_BASE_URL", "http://localhost:8000")
FIXTURES = os.path.join(os.path.dirname(__file__), "..", "tests", "fixtures")


def create_case() -> str:
    response = httpx.post(f"{BASE_URL}/cases", json={"title": "Phase 7 Conflict Demo"})
    response.raise_for_status()
    return response.json()["case_id"]


def upload_set(case_id: str) -> None:
    fixture_names = {
        "happy_path": [f"{i:02d}_{name}.pdf" for i, name in enumerate([
            "supply_agreement", "delivery_notice", "breach_letter", "meeting_minutes", "termination_letter"
        ], 1)],
        "conflict": ["06_witness_statement_okafor.pdf", "07_witness_statement_raman.pdf"],
        "risk": ["08_privileged_memo.pdf"],
        "timeline": ["09_mixed_date_formats.pdf"],
    }
    with httpx.Client(timeout=30) as client:
        for category, names in fixture_names.items():
            for name in names:
                path = os.path.abspath(os.path.join(FIXTURES, category, name))
                with open(path, "rb") as fixture:
                    response = client.post(
                        f"{BASE_URL}/cases/{case_id}/documents",
                        files={"files": (name, fixture, "application/pdf")},
                    )
                    response.raise_for_status()


def wait_for_workflow(case_id: str) -> dict:
    deadline = time.time() + 30
    with httpx.Client(timeout=10) as client:
        while time.time() < deadline:
            status = client.get(f"{BASE_URL}/cases/{case_id}/status")
            status.raise_for_status()
            data = status.json()
            if data["overall_status"] in ("completed", "completed_with_warnings", "failed"):
                return data
            time.sleep(1)
    return client.get(f"{BASE_URL}/cases/{case_id}/status").json()


def main() -> None:
    case_id = create_case()
    upload_set(case_id)

    with httpx.Client(timeout=30) as client:
        client.post(f"{BASE_URL}/cases/{case_id}/run").raise_for_status()

    status = wait_for_workflow(case_id)
    print("Conflict detected:", status["conflict_detected"])

    with httpx.Client(timeout=30) as client:
        report = client.get(f"{BASE_URL}/cases/{case_id}/report").json()
        review_list = (report.get("data") or {}).get("human_review_list", [])
        print("Human review list:", json.dumps(review_list, indent=2))

        if review_list:
            client.post(
                f"{BASE_URL}/cases/{case_id}/review",
                json={
                    "decisions": [{
                        "review_item_id": review_list[0]["review_item_id"],
                        "review_status": "accepted",
                        "reviewer": "Demo Reviewer",
                        "reviewer_notes": "Accepted after review",
                    }],
                    "case_notes": "Demo review completed",
                    "finalize": True,
                },
            ).raise_for_status()

        final_report = client.get(f"{BASE_URL}/cases/{case_id}/report").json()
        print("Final report:", json.dumps(final_report, indent=2))


if __name__ == "__main__":
    main()
