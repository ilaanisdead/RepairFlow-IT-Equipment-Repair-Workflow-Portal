from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.database import Base, engine
from app.routers import auth_router, jobs_router

# Base: The declarative base class that your Python model classes inherit from.
# .metadata: An object attached to Base that acts as a registry, holding the blueprint (table names, column names, data types, and constraints) for every model class that inherits from Base.
# .create_all(...): The method that translates those Python blueprints into actual CREATE TABLE IF NOT EXISTS SQL commands.
# bind=engine: Tells SQLAlchemy which database connection (engine) to send those SQL commands to.
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="RepairFlow API",
    description="IT & Equipment Repair Workflow & Ticketing Portal",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4200", "http://127.0.0.1:4200"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router.router)
app.include_router(jobs_router.router)


@app.get("/health", tags=["System"])
def health_check():
    return {"status": "ok", "service": "repairflow-api"}

