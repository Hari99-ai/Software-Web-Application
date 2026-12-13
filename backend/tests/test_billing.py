from decimal import Decimal
from app.main import calculate
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.main import app, Base, db_session, seed, MenuItem

def test_billing_example():
    assert calculate(Decimal("1000"), Decimal("100"), Decimal("5")) == (
        Decimal("1000.00"), Decimal("100.00"), Decimal("45.00"), Decimal("945.00")
    )

def test_discount_cannot_exceed_subtotal():
    assert calculate(Decimal("100"), Decimal("300"), Decimal("5")) == (
        Decimal("100.00"), Decimal("100.00"), Decimal("0.00"), Decimal("0.00")
    )

def test_tax_rounds_half_up():
    assert calculate(Decimal("10.10"), Decimal("0"), Decimal("5"))[2] == Decimal("0.51")

def test_api_health_and_protected_dashboard():
    test_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(test_engine)
    TestSession = sessionmaker(bind=test_engine, expire_on_commit=False)
    def test_db():
        session = TestSession()
        try: yield session
        finally: session.close()
    app.dependency_overrides[db_session] = test_db
    with TestSession() as session: seed(session)
    try:
        with TestClient(app) as client:
            assert client.get("/api/health").json()["status"] == "ok"
            assert client.get("/api/dashboard/stats").status_code == 401
            login = client.post("/api/auth/login", json={"email": "admin@restaurant.com", "password": "Admin@123"})
            assert login.status_code == 200
            headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
            assert client.get("/api/auth/me", headers=headers).json()["email"] == "admin@restaurant.com"
            stats = client.get("/api/dashboard/stats", headers=headers)
            assert stats.status_code == 200 and stats.json()["total_orders"] > 0
            product = client.get("/api/menu", headers=headers).json()[0]
            response = client.post("/api/orders", headers=headers, json={
                "customer_name": "Walk-in", "payment_method": "UPI", "discount": 100,
                "tax_rate": 5, "items": [{"menu_item_id": product["id"], "name": "tampered", "quantity": 1, "unit_price": 0.01}]
            })
            assert response.status_code == 200
            assert response.json()["subtotal"] == product["price"]
            assert response.json()["items"][0]["name"] == product["name"]
            assert client.put(f"/api/orders/{response.json()['id']}/status?status=Completed", headers=headers).status_code == 200
    finally:
        app.dependency_overrides.clear()
        test_engine.dispose()
