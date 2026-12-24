from fastapi import APIRouter, HTTPException, status
from pymongo.errors import DuplicateKeyError

from app.api.deps import CurrentUser
from app.core.config import get_settings
from app.core.security import create_access_token, hash_password, verify_password
from app.models.documents import User, utc_now
from app.schemas.api import LoginRequest, RegisterRequest, TokenResponse, UserResponse

router = APIRouter(prefix="/auth", tags=["authentication"])


def token_response(user: User) -> TokenResponse:
    settings = get_settings()
    return TokenResponse(
        access_token=create_access_token(str(user.id), settings),
        user=UserResponse(id=str(user.id), name=user.name, email=user.email),
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest) -> TokenResponse:
    user = User(name=payload.name.strip(), email=str(payload.email).lower(), password_hash=hash_password(payload.password))
    try:
        await user.insert()
    except DuplicateKeyError as exc:
        raise HTTPException(status_code=409, detail="An account with this email already exists") from exc
    return token_response(user)


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest) -> TokenResponse:
    user = await User.find_one({"email": str(payload.email).lower(), "deleted_at": None})
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Email or password is incorrect")
    return token_response(user)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(user: CurrentUser) -> TokenResponse:
    user.updated_at = utc_now()
    await user.save()
    return token_response(user)


@router.get("/me", response_model=UserResponse)
async def me(user: CurrentUser) -> UserResponse:
    return UserResponse(id=str(user.id), name=user.name, email=user.email)
