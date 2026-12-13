from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from app.auth import create_access_token, get_current_user, hash_password, require_roles, verify_password
from app.database import get_db
from app.models import User, UserRole
from app.schemas import Token, UserCreate, UserOut

# Why APIRouter() Instead of FastAPI() in jobs_router.py?
# FastAPI() creates the single main application (the "building"), while APIRouter() creates modular sub-routers 
# (individual "departments" or "rooms") that plug into the main app.

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(payload: UserCreate, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == payload.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    user = User(
        email=payload.email,
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name,
        phone=payload.phone,
        role=payload.role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user

# In Python/FastAPI, writing = Depends() with nothing inside the parentheses is identical to 
# writing = Depends(OAuth2PasswordRequestForm).
# OAuth2PasswordRequestForm is a built-in FastAPI dependency class whose __init__ method uses Form(...) 
# to parse username and password from an HTML/OAuth2 form submission 
# (which is what Swagger UI's Authorize popup sends).

# Depends() itself is just a wrapper that tells FastAPI: "Inspect the __init__ method of the class 
# in the type hint (PaginationParams or OAuth2PasswordRequestForm) and treat its arguments as endpoint inputs."
@router.post("/login", response_model=Token)
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    # OAuth2PasswordRequestForm uses 'username' field, which holds the user's email
    user = db.query(User).filter(User.email == form_data.username).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Inactive user account")

    access_token = create_access_token(data={"sub": str(user.id), "role": user.role.value})
    return Token(access_token=access_token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def read_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.get("/users", response_model=list[UserOut])
def list_users(
    role: UserRole | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(UserRole.ADMIN)),
):
    query = db.query(User)
    if role:
        query = query.filter(User.role == role)
    return query.order_by(User.id).all()
