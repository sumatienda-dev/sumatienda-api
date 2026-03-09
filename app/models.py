from sqlalchemy import Column, Integer, String, ForeignKey, DateTime, Boolean, Float
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base


class Store(Base):
    __tablename__ = "stores"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    owner = Column(String(200), nullable=False)
    email = Column(String(200), unique=True, index=True, nullable=False)
    password = Column(String(255), nullable=False)

    products = relationship("Product", back_populates="store", cascade="all, delete-orphan")
    users = relationship("User", back_populates="store", cascade="all, delete-orphan")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    store_id = Column(Integer, ForeignKey("stores.id"), nullable=False)

    name = Column(String(200), nullable=False)
    email = Column(String(200), unique=True, index=True, nullable=False)
    password = Column(String(255), nullable=False)

    is_owner = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)

    store = relationship("Store", back_populates="users")


# PRODUCTOS POR TIENDA (lo que ya usas en la app)
class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String(200), nullable=False)

    price = Column(Float, nullable=False)
    stock = Column(Float, default=0)

    unit = Column(String(50), nullable=False, default="unidad")

    store_id = Column(Integer, ForeignKey("stores.id"), nullable=False)

    # NUEVO: referencia opcional al catálogo global
    catalog_id = Column(Integer, ForeignKey("product_catalog.id"), nullable=True)

    store = relationship("Store", back_populates="products")
    catalog = relationship("ProductCatalog")


# CATÁLOGO GLOBAL (nuevo)
class ProductCatalog(Base):
    __tablename__ = "product_catalog"

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String(200), nullable=False)
    barcode = Column(String(50), nullable=True)
    unit = Column(String(50), default="unidad")


class Sale(Base):
    __tablename__ = "sales"

    id = Column(Integer, primary_key=True, index=True)

    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    store_id = Column(Integer, ForeignKey("stores.id"), nullable=False)

    quantity = Column(Float, nullable=False)
    total = Column(Float, nullable=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    product = relationship("Product")
    store = relationship("Store")


class InventorySession(Base):
    __tablename__ = "inventory_sessions"

    id = Column(Integer, primary_key=True, index=True)

    store_id = Column(Integer, ForeignKey("stores.id"), nullable=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    total_value = Column(Float, default=0)

    is_active = Column(Boolean, default=True, nullable=False)

    closed_at = Column(DateTime(timezone=True), nullable=True)

    store = relationship("Store")

    items = relationship(
        "InventoryItem",
        back_populates="session",
        cascade="all, delete-orphan"
    )


class InventoryItem(Base):
    __tablename__ = "inventory_items"

    id = Column(Integer, primary_key=True, index=True)

    session_id = Column(Integer, ForeignKey("inventory_sessions.id"), nullable=False)

    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)

    quantity = Column(Float, nullable=False, default=0)

    unit_price = Column(Float, nullable=False, default=0)

    total = Column(Float, nullable=False, default=0)

    session = relationship("InventorySession", back_populates="items")

    product = relationship("Product")