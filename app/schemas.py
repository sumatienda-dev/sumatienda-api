from pydantic import BaseModel, EmailStr
from typing import Optional

# =========================
# STORE
# =========================

class StoreCreate(BaseModel):
    name: str
    owner: str
    email: EmailStr
    password: str


class StoreResponse(BaseModel):
    id: int
    name: str
    owner: str
    email: EmailStr

    class Config:
        from_attributes = True


# =========================
# AUTH
# =========================

class LoginRequest(BaseModel):
    email: EmailStr
    password: str


# =========================
# USERS (PLANES: 2 usuarios por tienda)
# =========================

class UserCreate(BaseModel):
    name: str
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    id: int
    store_id: int
    name: str
    email: EmailStr
    is_owner: bool
    is_active: bool

    class Config:
        from_attributes = True


class UserLogin(BaseModel):
    email: EmailStr
    password: str


# =========================
# PRODUCT
# =========================

class ProductCreate(BaseModel):
    name: str
    price: float
    stock: float
    unit: str = "unidad"

class ProductResponse(BaseModel):
    id: int
    name: str
    price: float
    stock: float
    store_id: int
    unit: str

    class Config:
        from_attributes = True


class SellRequest(BaseModel):
    quantity: float


class QuickProductCreate(BaseModel):
    name: str
    price: float


# =========================
# INVENTORY (conteo mensual)
# =========================

class InventorySessionCreate(BaseModel):
    store_id: int  # (luego lo haremos automático con token)


# schemas.py

from datetime import datetime

class InventorySessionResponse(BaseModel):
    id: int
    store_id: int
    total_value: float
    is_active: bool
    closed_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class InventoryItemCreate(BaseModel):
    product_id: int
    quantity: float
    unit_price: Optional[float] = None


class InventoryItemResponse(BaseModel):
    id: int
    session_id: int
    product_id: int
    quantity: float
    unit_price: float
    total: float

    class Config:
        from_attributes = True

class RegisterStoreOwnerIn(BaseModel):
    store_name: str
    owner_name: str
    email: EmailStr
    password: str        