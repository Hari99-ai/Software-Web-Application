"""Create tables and idempotently add the demo restaurant data."""
from app.main import Base, engine, SessionLocal, seed

Base.metadata.create_all(engine)
with SessionLocal() as session:
    seed(session)
print("Seed complete. Demo login: admin@restaurant.com / Admin@123")
