from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Firm, User
from app.schemas import FirmOut, LoginRequest, RegisterFirmRequest, TokenResponse, UserOut
from app.security import create_access_token, get_current_user, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register_firm(payload: RegisterFirmRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )
    if db.query(Firm).filter(Firm.ca_email == email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A firm with this email already exists",
        )

    firm = Firm(
        firm_name=payload.firm_name.strip(),
        ca_email=email,
        plan_tier="starter",
    )
    db.add(firm)
    db.flush()

    user = User(
        firm_id=firm.id,
        full_name=payload.full_name.strip(),
        email=email,
        password_hash=hash_password(payload.password),
        role="admin",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(firm)
    db.refresh(user)

    token = create_access_token(user_id=user.id, firm_id=firm.id, role=user.role)
    return TokenResponse(
        access_token=token,
        user=UserOut.model_validate(user),
        firm=FirmOut.model_validate(firm),
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email, User.is_active.is_(True)).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    firm = db.query(Firm).filter(Firm.id == user.firm_id).first()
    if firm is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Associated firm not found",
        )

    token = create_access_token(user_id=user.id, firm_id=firm.id, role=user.role)
    return TokenResponse(
        access_token=token,
        user=UserOut.model_validate(user),
        firm=FirmOut.model_validate(firm),
    )


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user
