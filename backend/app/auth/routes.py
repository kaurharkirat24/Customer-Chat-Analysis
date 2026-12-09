from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.auth.models import Token, UserCreate
from app.auth.utils import create_access_token, get_password_hash, verify_password
from app.core.config import limiter
from app.db.database import get_db
from app.db.schemas import InternalUser

router = APIRouter(prefix="/auth", tags=["auth"])

@router.post("/login", response_model=Token)
@limiter.limit("5/minute")
def login_for_access_token(request: Request, form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(InternalUser).filter(InternalUser.email == form_data.username).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password")

    access_token = create_access_token(data={"sub": user.email, "name": user.name})
    return {"access_token": access_token, "token_type": "bearer"}

@router.post("/signup", response_model=Token)
@limiter.limit("3/hour")
def signup(request: Request, user_in: UserCreate, db: Session = Depends(get_db)):
    user = db.query(InternalUser).filter(InternalUser.email == user_in.email).first()
    if user:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    hashed_password = get_password_hash(user_in.password)
    new_user = InternalUser(email=user_in.email, hashed_password=hashed_password, name=user_in.name or "New Agent")
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    
    access_token = create_access_token(data={"sub": new_user.email, "name": new_user.name})
    return {"access_token": access_token, "token_type": "bearer"}
