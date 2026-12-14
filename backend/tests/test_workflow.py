import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base, get_db
from app.main import app

SQLALCHEMY_TEST_URL = "sqlite://"
engine = create_engine(
    SQLALCHEMY_TEST_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()

# FastAPI's TestClient sends real HTTP requests (POST /auth/register, POST /jobs, 
# PATCH /jobs/{id}/status) directly to your app object in Python without needing a browser. 
# Our override_get_db swapped Postgres for a temporary in-memory SQLite database that resets 
# before every test so your real Postgres database stays clean.
# When you edit jobs_router.py next week to add a new feature, running pytest takes 2 seconds to prove 
# you didn't accidentally break login or permissions. Testing 15 endpoints manually in Swagger takes 
# 10 minutes every time.
app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


def _register_and_login(email: str, password: str, full_name: str, role: str) -> tuple[int, str]:
    reg = client.post(
        "/auth/register",
        json={"email": email, "password": password, "full_name": full_name, "role": role},
    )
    assert reg.status_code == 201
    user_id = reg.json()["id"]

    login = client.post("/auth/login", data={"username": email, "password": password})
    assert login.status_code == 200
    token = login.json()["access_token"]
    return user_id, token


def test_full_repair_lifecycle_and_audit_logs():
    admin_id, admin_token = _register_and_login("admin@shop.ug", "secret123", "Shop Admin", "admin")
    tech_id, tech_token = _register_and_login("tech@shop.ug", "secret123", "Brian Tech", "technician")
    client_id, client_token = _register_and_login("client@shop.ug", "secret123", "Sarah Client", "client")

    # 1. Client submits a broken laptop
    create_res = client.post(
        "/jobs",
        json={
            "device_name": "HP EliteBook 840 G6",
            "issue_description": "Charging port loose and battery draining fast",
            "estimated_cost_ugx": 180000,
        },
        headers={"Authorization": f"Bearer {client_token}"},
    )
    assert create_res.status_code == 201
    job = create_res.json()
    job_id = job["id"]
    assert job["status"] == "received"
    assert len(job["logs"]) == 1

    # 2. Admin assigns technician -> auto-moves status to diagnosing
    assign_res = client.patch(
        f"/jobs/{job_id}/assign",
        json={"technician_id": tech_id, "note": "Check USB-C charging IC"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert assign_res.status_code == 200
    assert assign_res.json()["status"] == "diagnosing"
    assert assign_res.json()["technician_id"] == tech_id

    # 3. Technician marks job repaired
    repair_res = client.patch(
        f"/jobs/{job_id}/status",
        json={"status": "repaired", "note": "Replaced charging IC and tested 100%"},
        headers={"Authorization": f"Bearer {tech_token}"},
    )
    assert repair_res.status_code == 200
    assert repair_res.json()["status"] == "repaired"

    # 4. Technician CANNOT mark delivered (403 Forbidden)
    forbidden_deliver = client.patch(
        f"/jobs/{job_id}/status",
        json={"status": "delivered", "note": "Handed to customer"},
        headers={"Authorization": f"Bearer {tech_token}"},
    )
    assert forbidden_deliver.status_code == 403

    # 5. Admin marks delivered and records full payment
    deliver_res = client.patch(
        f"/jobs/{job_id}/status",
        json={
            "status": "delivered",
            "note": "Client paid balance via MTN MoMo",
            "deposit_paid_ugx": 180000,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert deliver_res.status_code == 200
    final_job = deliver_res.json()
    assert final_job["status"] == "delivered"
    assert len(final_job["logs"]) == 4  # created -> assigned -> repaired -> delivered


def test_client_cannot_see_other_clients_jobs():
    _, client_a_token = _register_and_login("a@shop.ug", "secret123", "Client A", "client")
    _, client_b_token = _register_and_login("b@shop.ug", "secret123", "Client B", "client")

    res = client.post(
        "/jobs",
        json={"device_name": "Dell XPS 13", "issue_description": "Cracked screen"},
        headers={"Authorization": f"Bearer {client_a_token}"},
    )
    job_id = res.json()["id"]

    # Client B listing jobs should get empty list
    list_b = client.get("/jobs", headers={"Authorization": f"Bearer {client_b_token}"})
    assert list_b.status_code == 200
    assert list_b.json() == []

    # Client B fetching Client A's job directly gets 403
    get_b = client.get(f"/jobs/{job_id}", headers={"Authorization": f"Bearer {client_b_token}"})
    assert get_b.status_code == 403

def test_search_pagination_and_pdf_receipt_download():
    _, client_a_token = _register_and_login("owner1@shop.ug", "secret123", "Owner One", "client")
    _, client_b_token = _register_and_login("owner2@shop.ug", "secret123", "Owner Two", "client")

    job_1 = client.post(
        "/jobs",
        json={"device_name": "Lenovo ThinkPad T480", "issue_description": "Broken hinge", "estimated_cost_ugx": 120000},
        headers={"Authorization": f"Bearer {client_a_token}"},
    ).json()

    client.post(
        "/jobs",
        json={"device_name": "Epson L3150 Printer", "issue_description": "Paper jam sensor"},
        headers={"Authorization": f"Bearer {client_a_token}"},
    )

    # Search for "ThinkPad" with limit=1
    search_res = client.get(
        "/jobs?search=ThinkPad&skip=0&limit=1",
        headers={"Authorization": f"Bearer {client_a_token}"},
    )
    assert search_res.status_code == 200
    assert len(search_res.json()) == 1
    assert search_res.json()[0]["device_name"] == "Lenovo ThinkPad T480"

    # Authorized PDF receipt download returns valid PDF bytes
    pdf_res = client.get(
        f"/jobs/{job_1['id']}/receipt.pdf",
        headers={"Authorization": f"Bearer {client_a_token}"},
    )
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert pdf_res.content.startswith(b"%PDF")

    # Unauthorized client gets 403 on PDF receipt
    forbidden_pdf = client.get(
        f"/jobs/{job_1['id']}/receipt.pdf",
        headers={"Authorization": f"Bearer {client_b_token}"},
    )
    assert forbidden_pdf.status_code == 403
