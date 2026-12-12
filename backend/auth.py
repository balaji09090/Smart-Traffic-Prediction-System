"""
Authentication module for Smart Traffic Prediction API.

Provides JWT-based authentication with:
- User registration (POST /auth/register)
- User login (POST /auth/login)
- User logout (POST /auth/logout)
- Current user info (GET /auth/me)
- Token refresh (POST /auth/refresh)
- Password hashing with bcrypt
- JWT token generation and validation (HS256)
- Protected endpoint dependency
- HTTP-only refresh token cookies
"""

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr, field_validator
from jose import JWTError, jwt
from passlib.context import CryptContext

try:
    from .database import db
except ImportError:
    from database import db

from config import settings


# Configuration from environment
SECRET_KEY = settings.JWT_SECRET_KEY
ALGORITHM = settings.JWT_ALGORITHM
ACCESS_TOKEN_EXPIRE_MINUTES = settings.ACCESS_TOKEN_EXPIRE_MINUTES
REFRESH_TOKEN_EXPIRE_DAYS = settings.REFRESH_TOKEN_EXPIRE_DAYS

# Validate secret key on startup
if not SECRET_KEY:
    raise ValueError(
        "JWT_SECRET_KEY is not configured. Set it in .env file. "
        "Generate with: openssl rand -hex 32"
    )

if len(SECRET_KEY) < 32:
    raise ValueError(
        "JWT_SECRET_KEY must be at least 32 characters for security. "
        "Generate with: openssl rand -hex 32"
    )

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# HTTP Bearer token scheme
security = HTTPBearer(auto_error=False)

# MongoDB users collection
USERS_COLLECTION = db["users"] if db is not None else None

# Flag to track if index has been created
_INDEX_CREATED = False


def _ensure_index():
    """Create unique index on email if not already created."""
    global _INDEX_CREATED
    if not _INDEX_CREATED and USERS_COLLECTION is not None:
        try:
            USERS_COLLECTION.create_index("email", unique=True)
            _INDEX_CREATED = True
        except Exception:
            # Index creation failed (e.g., MongoDB not available), will retry on first use
            pass


# Pydantic models
class UserRegister(BaseModel):
    email: EmailStr
    password: str

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters long")
        if not any(c.isupper() for c in v):
            raise ValueError("Password must contain at least one uppercase letter")
        if not any(c.islower() for c in v):
            raise ValueError("Password must contain at least one lowercase letter")
        if not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one digit")
        return v


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    id: str
    email: str
    created_at: datetime
    is_active: bool


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class MessageResponse(BaseModel):
    message: str


# Utility functions
def hash_password(password: str) -> str:
    """Hash a password using bcrypt."""
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain password against a bcrypt hash."""
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Create a JWT access token."""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire, "type": "access"})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def create_refresh_token(data: dict) -> str:
    """Create a JWT refresh token."""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    to_encode.update({"exp": expire, "type": "refresh"})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> dict:
    """Decode and validate a JWT token."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )


def get_user_by_email(email: str) -> Optional[dict]:
    """Get user by email from database."""
    _ensure_index()
    if USERS_COLLECTION is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection not available"
        )
    return USERS_COLLECTION.find_one({"email": email.lower()})


def get_user_by_id(user_id: str) -> Optional[dict]:
    """Get user by ID from database."""
    _ensure_index()
    if USERS_COLLECTION is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection not available"
        )
    from bson import ObjectId
    try:
        return USERS_COLLECTION.find_one({"_id": ObjectId(user_id)})
    except Exception:
        return None


def create_user(email: str, hashed_password: str) -> dict:
    """Create a new user in database."""
    _ensure_index()
    if USERS_COLLECTION is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection not available"
        )
    now = datetime.now(timezone.utc)
    user_doc = {
        "email": email.lower(),
        "hashed_password": hashed_password,
        "created_at": now,
        "is_active": True,
    }
    result = USERS_COLLECTION.insert_one(user_doc)
    user_doc["_id"] = result.inserted_id
    return user_doc


# Dependency: Get current user from token
async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
) -> dict:
    """Get current authenticated user from JWT token."""
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials
    payload = decode_token(token)

    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = get_user_by_id(user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.get("is_active", False):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is disabled",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user


# Dependency: Optional current user (for endpoints that work with or without auth)
async def get_current_user_optional(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
) -> Optional[dict]:
    """Get current user if authenticated, otherwise return None."""
    if credentials is None:
        return None
    try:
        return await get_current_user(credentials)
    except HTTPException:
        return None


# Router
router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(user_data: UserRegister):
    """
    Register a new user.

    - **email**: Valid email address (used as unique identifier)
    - **password**: Must be at least 8 characters with uppercase, lowercase, and digit
    """
    if USERS_COLLECTION is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection not available"
        )

    email = user_data.email.lower()

    # Check if user already exists
    existing_user = get_user_by_email(email)
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    # Hash password and create user
    hashed_password = hash_password(user_data.password)
    user = create_user(email, hashed_password)

    return UserResponse(
        id=str(user["_id"]),
        email=user["email"],
        created_at=user["created_at"],
        is_active=user["is_active"],
    )


@router.post("/login", response_model=TokenResponse)
def login(user_data: UserLogin, response: Response, request: Request):
    """
    Authenticate user and return JWT access token.

    - **email**: Registered email address
    - **password**: User's password

    Sets HTTP-only refresh token cookie.
    """
    if USERS_COLLECTION is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection not available"
        )

    email = user_data.email.lower()

    # Find user
    user = get_user_by_email(email)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    # Verify password
    if not verify_password(user_data.password, user["hashed_password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not user.get("is_active", False):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is disabled",
        )

    # Create tokens
    access_token = create_access_token({"sub": str(user["_id"]), "email": user["email"]})
    refresh_token = create_refresh_token({"sub": str(user["_id"]), "email": user["email"]})

    # Set secure HTTP-only cookie for refresh token
    # secure=True in production with HTTPS
    is_secure = request.url.scheme == "https" or settings.DEBUG is False
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=is_secure,
        samesite="lax",
        max_age=REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
        path="/",
    )

    return TokenResponse(
        access_token=access_token,
        expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/logout", response_model=MessageResponse)
def logout(response: Response, request: Request):
    """
    Logout user by clearing refresh token cookie.
    """
    is_secure = request.url.scheme == "https" or settings.DEBUG is False
    response.delete_cookie(
        key="refresh_token",
        path="/",
        httponly=True,
        secure=is_secure,
        samesite="lax"
    )
    return MessageResponse(message="Successfully logged out")


@router.get("/me", response_model=UserResponse)
def get_me(current_user: dict = Depends(get_current_user)):
    """
    Get current authenticated user information.
    Requires valid JWT access token in Authorization header.
    """
    return UserResponse(
        id=str(current_user["_id"]),
        email=current_user["email"],
        created_at=current_user["created_at"],
        is_active=current_user["is_active"],
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh_token(request: Request, response: Response):
    """
    Refresh access token using refresh token from HTTP-only cookie.
    """
    refresh_token = request.cookies.get("refresh_token")
    if not refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token not provided",
        )

    try:
        payload = decode_token(refresh_token)
        if payload.get("type") != "refresh":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token type",
            )
        user_id = payload.get("sub")
        email = payload.get("email")
        if not user_id or not email:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token payload",
            )

        # Verify user still exists and is active
        user = get_user_by_id(user_id)
        if not user or not user.get("is_active", False):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found or disabled",
            )

        # Create new access token
        new_access_token = create_access_token({"sub": user_id, "email": email})

        # Optionally rotate refresh token (create new one)
        new_refresh_token = create_refresh_token({"sub": user_id, "email": email})
        is_secure = request.url.scheme == "https" or settings.DEBUG is False
        response.set_cookie(
            key="refresh_token",
            value=new_refresh_token,
            httponly=True,
            secure=is_secure,
            samesite="lax",
            max_age=REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
            path="/",
        )

        return TokenResponse(
            access_token=new_access_token,
            expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )

    except JWTError:
        # Clear invalid refresh token cookie
        is_secure = request.url.scheme == "https" or settings.DEBUG is False
        response.delete_cookie(
            key="refresh_token",
            path="/",
            httponly=True,
            secure=is_secure,
            samesite="lax"
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        )