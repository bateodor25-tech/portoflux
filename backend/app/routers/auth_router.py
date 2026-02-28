from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from datetime import timedelta
from pydantic import BaseModel
import requests

import models
import schemas
import auth
from database import get_db

# Firebase Auth
FIREBASE_API_KEY = "AIzaSyCDAhvz6rEWCoMbrVQAaprkubYdI_99rjU"

def verify_firebase_token(id_token: str):
    """Verify Firebase ID token using Firebase Auth REST API"""
    try:
        # Use Firebase Auth REST API to verify the token
        url = f"https://identitytoolkit.googleapis.com/v1/accounts:lookup?key={FIREBASE_API_KEY}"
        response = requests.post(url, json={"idToken": id_token})
        
        if response.status_code != 200:
            return None
            
        data = response.json()
        users = data.get("users", [])
        if not users:
            return None
            
        user = users[0]
        return {
            "uid": user.get("localId"),
            "email": user.get("email"),
            "name": user.get("displayName"),
            "picture": user.get("photoUrl"),
            "email_verified": user.get("emailVerified", False),
        }
    except Exception:
        return None

router = APIRouter(prefix="/auth", tags=["Authentication"])


# ─── REGISTER ───────────────────────────────────────────────

@router.post("/register", response_model=schemas.UserResponse, status_code=status.HTTP_201_CREATED)
def register(user_data: schemas.UserCreate, db: Session = Depends(get_db)):
    existing_email = db.query(models.User).filter(models.User.email == user_data.email).first()
    if existing_email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email-ul este deja folosit")

    existing_username = db.query(models.User).filter(models.User.username == user_data.username).first()
    if existing_username:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username-ul este deja folosit")

    new_user = models.User(
        email=user_data.email,
        username=user_data.username,
        password_hash=auth.hash_password(user_data.password)
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user


# ─── LOGIN ──────────────────────────────────────────────────

@router.post("/login", response_model=schemas.Token)
def login(user_data: schemas.UserLogin, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.email == user_data.email).first()

    if not user or not auth.verify_password(user_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email sau parola incorecta",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = auth.create_access_token(
        data={"sub": user.email},
        expires_delta=timedelta(minutes=auth.ACCESS_TOKEN_EXPIRE_MINUTES)
    )

    return {"access_token": access_token, "token_type": "bearer"}


# ─── GET ME ─────────────────────────────────────────────────

@router.get("/me", response_model=schemas.UserResponse)
def get_me(current_user: models.User = Depends(auth.get_current_user)):
    return current_user


# ─── UPDATE PROFILE ─────────────────────────────────────────

@router.put("/me", response_model=schemas.UserResponse)
def update_me(
    update_data: schemas.UserUpdate,
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db)
):
    # Verificam daca noul username e deja luat de altcineva
    if update_data.username and update_data.username != current_user.username:
        existing = db.query(models.User).filter(models.User.username == update_data.username).first()
        if existing:
            raise HTTPException(status_code=400, detail="Username-ul este deja folosit")

    # Aplicam doar campurile trimise (nu None)
    update_fields = update_data.model_dump(exclude_unset=True)
    for field, value in update_fields.items():
        setattr(current_user, field, value)

    db.commit()
    db.refresh(current_user)
    return current_user


# ─── CHANGE PASSWORD ────────────────────────────────────────

@router.put("/me/password")
def change_password(
    data: schemas.ChangePassword,
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db)
):
    if not auth.verify_password(data.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Parola actuala este incorecta")

    if len(data.new_password) < 6:
        raise HTTPException(status_code=400, detail="Parola noua trebuie sa aiba minim 6 caractere")

    current_user.password_hash = auth.hash_password(data.new_password)
    db.commit()

    return {"message": "Parola a fost schimbata cu succes"}


# ─── GOOGLE AUTH ────────────────────────────────────────────

class GoogleAuthRequest(BaseModel):
    id_token: str

@router.post("/google", response_model=schemas.Token)
def google_auth(data: GoogleAuthRequest, db: Session = Depends(get_db)):
    """Authenticate or register user with Firebase Google token"""
    # Verify the Firebase ID token
    firebase_user = verify_firebase_token(data.id_token)
    
    if not firebase_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Firebase token",
        )
    
    email = firebase_user.get("email")
    if not email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email not available from Google account",
        )
    
    # Check if user exists
    user = db.query(models.User).filter(models.User.email == email).first()
    
    if not user:
        # Create new user from Google data
        # Generate username from email or name
        base_username = email.split("@")[0]
        username = base_username
        counter = 1
        
        # Ensure unique username
        while db.query(models.User).filter(models.User.username == username).first():
            username = f"{base_username}{counter}"
            counter += 1
        
        # Create user with random password (they'll use Google to login)
        import secrets
        random_password = secrets.token_urlsafe(32)
        
        user = models.User(
            email=email,
            username=username,
            password_hash=auth.hash_password(random_password),
            full_name=firebase_user.get("name"),
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    
    # Create access token
    access_token = auth.create_access_token(
        data={"sub": user.email},
        expires_delta=timedelta(minutes=auth.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    
    return {"access_token": access_token, "token_type": "bearer"}