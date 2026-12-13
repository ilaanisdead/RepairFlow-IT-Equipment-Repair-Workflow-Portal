from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from app.config import settings

engine = create_engine(settings.DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass

# db = SessionLocal() — Creates a new database session instance from your sessionmaker factory. 
# Think of it as starting a fresh workspace for one incoming HTTP request.
# try: — Wraps the session usage so cleanup still happens even if your endpoint raises an exception or fails mid-way.
# yield db — Pauses get_db and passes db into your route (db: Session = Depends(get_db)) so your endpoint can run queries.
# finally: db.close() — Resumes once the route finishes (or errors out) and closes the session so connections aren't leaked or left hanging.
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
