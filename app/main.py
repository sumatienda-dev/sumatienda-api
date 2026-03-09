from fastapi import FastAPI, Depends, HTTPException, Query
from sqlalchemy import text, func
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from typing import List

from app.database import engine, Base, SessionLocal
from app.models import Store, Product, ProductCatalog, Sale, InventorySession, InventoryItem, User

from app.schemas import (
    StoreCreate, StoreResponse,
    RegisterStoreOwnerIn,   
    ProductCreate, ProductResponse, SellRequest,
    QuickProductCreate,
    InventorySessionResponse, InventoryItemCreate, InventoryItemResponse,
    UserLogin, UserCreate, UserResponse
)
from app.auth import (
    hash_password, verify_password, create_access_token,
    get_current_store_id, get_token_payload
)

# =========================
# DB
# =========================

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# =========================
# APP
# =========================

app = FastAPI(
    title="SumaTienda API",
    docs_url=None,
    redoc_url=None,
    openapi_url=None
)

# crea tablas (dev)
Base.metadata.create_all(bind=engine)

from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
    "https://sumatienda.com",
    "https://www.sumatienda.com"
],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# =========================
# ROOT / HEALTH
# =========================

@app.get("/")
def root():
    return {"message": "SumaTienda está funcionando 🚀"}

@app.get("/test-db")
def test_db():
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
        return {"database": "Conectado correctamente ✅"}

# =========================
# STORES (crea tienda + usuario dueño)
# =========================

@app.post("/stores", response_model=StoreResponse)
def create_store(store: StoreCreate, db: Session = Depends(get_db)):
    hashed_pw = hash_password(store.password)

    db_store = Store(
        name=store.name,
        owner=store.owner,
        email=store.email,
        password=hashed_pw  # se deja por ahora
    )

    db.add(db_store)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Email ya existe")
    db.refresh(db_store)

    owner_user = User(
        store_id=db_store.id,
        name=store.owner,
        email=store.email,
        password=hashed_pw,
        is_owner=True,
        is_active=True
    )
    db.add(owner_user)
    db.commit()

    return db_store

# =========================
# AUTH (login por usuario)
# =========================

from fastapi.security import OAuth2PasswordRequestForm

@app.post("/login")
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):

    user = db.query(User).filter(
        User.email == form_data.username.strip().lower(),
        User.is_active == True
    ).first()

    if not user:
        raise HTTPException(status_code=401, detail="Usuario no existe")

    if not verify_password(form_data.password, user.password):
        raise HTTPException(status_code=401, detail="Clave incorrecta")

    access_token = create_access_token({
        "store_id": user.store_id,
        "user_id": user.id,
        "is_owner": user.is_owner
    })

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "store_id": user.store_id,
        "user_id": user.id,
        "is_owner": user.is_owner,
        "name": user.name
    }
# =========================
# PRODUCTS
# =========================

@app.post("/stores/{store_id}/products")
def create_product(
    store_id: int,
    product: ProductCreate,
    db: Session = Depends(get_db),
    token_store_id: int = Depends(get_current_store_id)
):
    if store_id != token_store_id:
        raise HTTPException(status_code=403, detail="No autorizado para esta tienda")

    store = db.query(Store).filter(Store.id == store_id).first()
    if not store:
        raise HTTPException(status_code=404, detail="Store not found")

    db_product = Product(
        name=product.name.strip(),
        price=product.price,
        stock=product.stock,
        store_id=store_id
    )
    db.add(db_product)
    db.commit()
    db.refresh(db_product)
    return db_product

# =========================
# GLOBAL PRODUCT CATALOG
# =========================

@app.get("/catalog/search")
def search_catalog(
    q: str = Query(..., min_length=1),
    db: Session = Depends(get_db)
):
    q_clean = q.strip()

    results = db.query(ProductCatalog).filter(
        ProductCatalog.name.ilike(f"%{q_clean}%")
    ).order_by(ProductCatalog.name.asc()).limit(30).all()

    return results

@app.post("/catalog/create")
def create_catalog_product(
    name: str,
    db: Session = Depends(get_db)
):

    name_clean = name.strip()

    existing = db.query(ProductCatalog).filter(
        func.lower(ProductCatalog.name) == name_clean.lower()
    ).first()

    if existing:
        return existing

    new_product = ProductCatalog(
        name=name_clean
    )

    db.add(new_product)
    db.commit()
    db.refresh(new_product)

    return new_product

@app.get("/stores/{store_id}/products", response_model=List[ProductResponse])
def get_products_by_store(
    store_id: int,
    db: Session = Depends(get_db),
    token_store_id: int = Depends(get_current_store_id)
):
    if store_id != token_store_id:
        raise HTTPException(status_code=403, detail="No autorizado para esta tienda")

    return db.query(Product).filter(Product.store_id == store_id).all()


@app.get("/stores/{store_id}/products/search", response_model=List[ProductResponse])
def search_products(
    store_id: int,
    q: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
    token_store_id: int = Depends(get_current_store_id)
):
    if store_id != token_store_id:
        raise HTTPException(status_code=403, detail="No autorizado para esta tienda")

    q_clean = q.strip()
    return db.query(Product).filter(
        Product.store_id == store_id,
        Product.name.ilike(f"%{q_clean}%")
    ).order_by(Product.name.asc()).limit(30).all()


@app.post("/stores/{store_id}/products/quick-add", response_model=ProductResponse)
def quick_add_product(
    store_id: int,
    data: QuickProductCreate,
    db: Session = Depends(get_db),
    token_store_id: int = Depends(get_current_store_id)
):
    if store_id != token_store_id:
        raise HTTPException(status_code=403, detail="No autorizado para esta tienda")

    store = db.query(Store).filter(Store.id == store_id).first()
    if not store:
        raise HTTPException(status_code=404, detail="Store not found")

    name_clean = data.name.strip()
    if not name_clean:
        raise HTTPException(status_code=400, detail="name is required")

    existing = db.query(Product).filter(
        Product.store_id == store_id,
        func.lower(Product.name) == name_clean.lower()
    ).first()

    if existing:
        if data.price is not None and existing.price != data.price:
            existing.price = data.price
            db.commit()
            db.refresh(existing)
        return existing

    product = Product(
        name=name_clean,
        price=data.price or 0,
        stock=0,
        store_id=store_id
    )
    db.add(product)
    db.commit()
    db.refresh(product)
    return product

# =========================
# SALES
# =========================

@app.post("/stores/{store_id}/products/{product_id}/sell")
def sell_product(
    store_id: int,
    product_id: int,
    sell: SellRequest,
    db: Session = Depends(get_db),
    token_store_id: int = Depends(get_current_store_id)
):
    if store_id != token_store_id:
        raise HTTPException(status_code=403, detail="No autorizado para esta tienda")

    product = db.query(Product).filter(
        Product.id == product_id,
        Product.store_id == store_id
    ).first()

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    if product.stock < sell.quantity:
        raise HTTPException(status_code=400, detail="Not enough stock")

    product.stock -= sell.quantity
    total_price = product.price * sell.quantity

    new_sale = Sale(
        product_id=product_id,
        store_id=store_id,
        quantity=sell.quantity,
        total=total_price
    )
    db.add(new_sale)
    db.commit()
    db.refresh(new_sale)

    return {
        "message": "Sale completed",
        "total": total_price,
        "remaining_stock": product.stock
    }


@app.get("/stores/{store_id}/sales-report")
def sales_report(
    store_id: int,
    db: Session = Depends(get_db),
    token_store_id: int = Depends(get_current_store_id)
):
    if store_id != token_store_id:
        raise HTTPException(status_code=403, detail="No autorizado para esta tienda")

    total_sales = db.query(func.sum(Sale.total)).filter(Sale.store_id == store_id).scalar()
    total_units = db.query(func.sum(Sale.quantity)).filter(Sale.store_id == store_id).scalar()
    total_transactions = db.query(Sale).filter(Sale.store_id == store_id).count()

    return {
        "store_id": store_id,
        "total_revenue": total_sales or 0,
        "total_units_sold": total_units or 0,
        "total_transactions": total_transactions
    }

# =========================
# INVENTORY SESSIONS
# =========================

@app.post("/stores/{store_id}/inventory-sessions", response_model=InventorySessionResponse)
def create_inventory_session(
    store_id: int,
    db: Session = Depends(get_db),
    token_store_id: int = Depends(get_current_store_id)
):
    if store_id != token_store_id:
        raise HTTPException(status_code=403, detail="No autorizado para esta tienda")

    session = InventorySession(store_id=store_id, total_value=0)
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


@app.post("/inventory-sessions/{session_id}/items", response_model=InventoryItemResponse)
def add_or_update_item(
    session_id: int,
    item: InventoryItemCreate,
    db: Session = Depends(get_db),
    payload: dict = Depends(get_token_payload)
):
    token_store_id = int(payload["store_id"])

    session_obj = db.query(InventorySession).filter(InventorySession.id == session_id).first()
    if not session_obj:
        raise HTTPException(status_code=404, detail="Session not found")

    if session_obj.store_id != token_store_id:
        raise HTTPException(status_code=403, detail="No autorizado para esta sesión")

    product = db.query(Product).filter(
        Product.id == item.product_id,
        Product.store_id == token_store_id
    ).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found in this store")

    existing = db.query(InventoryItem).filter(
        InventoryItem.session_id == session_id,
        InventoryItem.product_id == item.product_id
    ).first()

    new_total = item.quantity * item.unit_price
    
    if not session_obj.is_active:
       raise HTTPException(status_code=400, detail="Esta sesión ya fue finalizada")
    if existing:
        session_obj.total_value = (session_obj.total_value or 0) - (existing.total or 0)
        existing.quantity = item.quantity
        existing.unit_price = item.unit_price
        existing.total = new_total
        session_obj.total_value = (session_obj.total_value or 0) + new_total
        db.commit()
        db.refresh(existing)
        return existing

    inv_item = InventoryItem(
        session_id=session_id,
        product_id=item.product_id,
        quantity=item.quantity,
        unit_price=item.unit_price,
        total=new_total
    )

    db.add(inv_item)
    session_obj.total_value = (session_obj.total_value or 0) + new_total
    db.commit()
    db.refresh(inv_item)
    return inv_item


@app.get("/inventory-sessions/{session_id}/summary")
def session_summary(session_id: int, db: Session = Depends(get_db)):
    session_obj = db.query(InventorySession).filter(InventorySession.id == session_id).first()
    if not session_obj:
        return {"error": "Session not found"}

    items = db.query(InventoryItem).filter(InventoryItem.session_id == session_id).all()

    return {
        "session_id": session_obj.id,
        "store_id": session_obj.store_id,
        "total_value": session_obj.total_value,
        "items_count": len(items),
        "items": [
            {
                "product_id": i.product_id,
                "quantity": i.quantity,
                "unit_price": i.unit_price,
                "total": i.total
            } for i in items
        ]
    }


@app.post("/inventory-sessions/{session_id}/finalize")
def finalize_session(session_id: int, db: Session = Depends(get_db)):
    session_obj = db.query(InventorySession).filter(InventorySession.id == session_id).first()
    if not session_obj:
        return {"error": "Session not found"}

    prev = db.query(InventorySession).filter(
        InventorySession.store_id == session_obj.store_id,
        InventorySession.id != session_obj.id
    ).order_by(InventorySession.created_at.desc()).first()

    prev_total = prev.total_value if prev else 0
    diff = (session_obj.total_value or 0) - (prev_total or 0)

    return {
        "message": "Cierre finalizado ✅",
        "store_id": session_obj.store_id,
        "session_id": session_obj.id,
        "total_value": session_obj.total_value,
        "previous_total": prev_total,
        "difference": diff
    }

# =========================
# USERS (max 2 por tienda)
# =========================

MAX_USERS_PER_STORE = 2

@app.post("/stores/{store_id}/users", response_model=UserResponse)
def create_user_for_store(
    store_id: int,
    data: UserCreate,
    db: Session = Depends(get_db),
    payload: dict = Depends(get_token_payload)
):
    if store_id != int(payload.get("store_id", 0)):
        raise HTTPException(status_code=403, detail="No autorizado para esta tienda")

    if not payload.get("is_owner"):
        raise HTTPException(status_code=403, detail="Solo el dueño puede crear usuarios")

    active_count = db.query(func.count(User.id)).filter(
        User.store_id == store_id,
        User.is_active == True
    ).scalar() or 0

    if active_count >= MAX_USERS_PER_STORE:
        raise HTTPException(status_code=403, detail="Plan permite máximo 2 usuarios por tienda")

    existing = db.query(User).filter(User.email == data.email).first()
    if existing:
        raise HTTPException(status_code=409, detail="Email ya existe")

    new_user = User(
        store_id=store_id,
        name=data.name.strip(),
        email=data.email,
        password=hash_password(data.password),
        is_owner=False,
        is_active=True
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user

# =========================
# /me (store_id sale del token)
# =========================

@app.get("/me/products/search", response_model=List[ProductResponse])
def me_search_products(
    q: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
    payload: dict = Depends(get_token_payload)
):
    store_id = int(payload["store_id"])
    q_clean = q.strip()

    return db.query(Product).filter(
        Product.store_id == store_id,
        Product.name.ilike(f"%{q_clean}%")
    ).order_by(Product.name.asc()).limit(30).all()


@app.post("/me/products/quick-add", response_model=ProductResponse)
def me_quick_add_product(
    data: QuickProductCreate,
    db: Session = Depends(get_db),
    payload: dict = Depends(get_token_payload)
):
    store_id = int(payload["store_id"])

    name_clean = data.name.strip()
    if not name_clean:
        raise HTTPException(status_code=400, detail="name is required")

    existing = db.query(Product).filter(
        Product.store_id == store_id,
        func.lower(Product.name) == name_clean.lower()
    ).first()

    if existing:
        if data.price is not None and existing.price != data.price:
            existing.price = data.price
            db.commit()
            db.refresh(existing)
        return existing

    product = Product(
        name=name_clean,
        price=data.price or 0,
        stock=0,
        store_id=store_id
    )
    db.add(product)
    db.commit()
    db.refresh(product)
    return product


@app.post("/me/inventory-sessions", response_model=InventorySessionResponse)
def me_create_inventory_session(
    db: Session = Depends(get_db),
    payload: dict = Depends(get_token_payload)
):
    store_id = int(payload["store_id"])

    session = InventorySession(store_id=store_id, total_value=0)
    db.add(session)
    db.commit()
    db.refresh(session)
    return session

from datetime import datetime

@app.post("/me/inventory-sessions/active", response_model=InventorySessionResponse)
def get_or_create_active_inventory_session(
    db: Session = Depends(get_db),
    payload: dict = Depends(get_token_payload)
):
    store_id = int(payload["store_id"])

    active = db.query(InventorySession).filter(
        InventorySession.store_id == store_id,
        InventorySession.is_active == True
    ).first()

    if active:
        return active

    session_obj = InventorySession(store_id=store_id, total_value=0, is_active=True)
    db.add(session_obj)
    db.commit()
    db.refresh(session_obj)
    return session_obj

@app.post("/inventory-sessions/{session_id}/finalize-and-apply")
def finalize_and_apply_inventory(
    session_id: int,
    db: Session = Depends(get_db),
    payload: dict = Depends(get_token_payload)
):
    store_id = int(payload["store_id"])

    session_obj = db.query(InventorySession).filter(
        InventorySession.id == session_id
    ).first()

    if not session_obj:
        raise HTTPException(status_code=404, detail="Session not found")

    if session_obj.store_id != store_id:
        raise HTTPException(status_code=403, detail="No autorizado")

    if not session_obj.is_active:
        raise HTTPException(status_code=400, detail="Ya finalizada")

    items = db.query(InventoryItem).filter(
        InventoryItem.session_id == session_id
    ).all()

    adjustments = []

    for it in items:
        product = db.query(Product).filter(
            Product.id == it.product_id,
            Product.store_id == store_id
        ).first()

        if product:
            previous_stock = product.stock
            new_stock = it.quantity

            difference = new_stock - previous_stock

            product.stock = new_stock

            adjustments.append({
                "product_id": product.id,
                "previous_stock": previous_stock,
                "new_stock": new_stock,
                "difference": difference
            })

    session_obj.is_active = False
    session_obj.closed_at = datetime.utcnow()

    db.commit()

    return {
        "message": "Inventario aplicado correctamente ✅",
        "session_id": session_obj.id,
        "store_id": store_id,
        "total_value": session_obj.total_value,
        "adjustments": adjustments
    }

@app.get("/inventory-sessions/{session_id}")
def get_inventory_session(
    session_id: int,
    db: Session = Depends(get_db),
    payload: dict = Depends(get_token_payload)
):
    store_id = int(payload["store_id"])

    session_obj = db.query(InventorySession).filter(
        InventorySession.id == session_id,
        InventorySession.store_id == store_id
    ).first()

    if not session_obj:
        raise HTTPException(status_code=404, detail="Session not found")

    return {
        "id": session_obj.id,
        "total_value": session_obj.total_value,
        "is_active": session_obj.is_active,
        "items": [
            {
                "id": item.id,
                "product_id": item.product_id,
                "product_name": item.product.name,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "total": item.total
            }
            for item in session_obj.items
        ]
    }

@app.put("/inventory-sessions/{session_id}/items/{item_id}")
def update_inventory_item(
    session_id: int,
    item_id: int,
    quantity: float,
    unit_price: float,
    db: Session = Depends(get_db),
    payload: dict = Depends(get_token_payload)
):
    store_id = int(payload["store_id"])

    item = db.query(InventoryItem).join(InventorySession).filter(
        InventoryItem.id == item_id,
        InventoryItem.session_id == session_id,
        InventorySession.store_id == store_id
    ).first()

    if not item:
        raise HTTPException(status_code=404, detail="Item not found")

    item.quantity = quantity
    item.unit_price = unit_price
    item.total = quantity * unit_price

    # recalcular total sesión
    session_obj = db.query(InventorySession).filter(
        InventorySession.id == session_id
    ).first()

    session_obj.total_value = sum(i.total for i in session_obj.items)

    db.commit()

    return {"message": "Item updated"}

@app.delete("/inventory-sessions/{session_id}/items/{item_id}")
def delete_inventory_item(
    session_id: int,
    item_id: int,
    db: Session = Depends(get_db),
    payload: dict = Depends(get_token_payload)
):
    store_id = int(payload["store_id"])

    item = db.query(InventoryItem).join(InventorySession).filter(
        InventoryItem.id == item_id,
        InventoryItem.session_id == session_id,
        InventorySession.store_id == store_id
    ).first()

    if not item:
        raise HTTPException(status_code=404, detail="Item not found")

    db.delete(item)

    session_obj = db.query(InventorySession).filter(
        InventorySession.id == session_id
    ).first()

    session_obj.total_value = sum(i.total for i in session_obj.items)

    db.commit()

    return {"message": "Item deleted"}

@app.post("/register")
def register(payload: RegisterStoreOwnerIn, db: Session = Depends(get_db)):

    # limpiar datos
    email = payload.email.strip().lower()
    store_name = payload.store_name.strip()
    owner_name = payload.owner_name.strip()

    # validar email
    if "@" not in email or "." not in email:
        raise HTTPException(status_code=400, detail="Email inválido")

    # validar contraseña
    if len(payload.password) < 6:
        raise HTTPException(status_code=400, detail="La contraseña debe tener mínimo 6 caracteres")

    # verificar si el email ya existe
    existing_user = db.query(User).filter(User.email == email).first()
    if existing_user:
        raise HTTPException(status_code=409, detail="Este email ya está registrado")

    hashed_pw = hash_password(payload.password)

    # crear tienda
    db_store = Store(
        name=store_name,
        owner=owner_name,
        email=email,
        password=hashed_pw
    )

    db.add(db_store)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Error al crear la tienda")

    db.refresh(db_store)

    # crear usuario dueño
    owner_user = User(
        store_id=db_store.id,
        name=owner_name,
        email=email,
        password=hashed_pw,
        is_owner=True,
        is_active=True
    )

    db.add(owner_user)
    db.commit()

    return {
        "message": "Cuenta creada correctamente",
        "store_id": db_store.id
    }
@app.get("/stores/{store_id}/summary")
def store_summary(
    store_id: int,
    db: Session = Depends(get_db),
    token_store_id: int = Depends(get_current_store_id)
):
    # seguridad: el store_id de la URL debe ser el del token
    if store_id != token_store_id:
        raise HTTPException(status_code=403, detail="No autorizado")

    total_value = (
        db.query(func.sum(Product.price * Product.stock))
        .filter(Product.store_id == store_id)
        .scalar()
        or 0
    )

    total_products = (
        db.query(func.count(Product.id))
        .filter(Product.store_id == store_id)
        .scalar()
        or 0
    )

    out_of_stock = (
        db.query(func.count(Product.id))
        .filter(Product.store_id == store_id, Product.stock <= 0)
        .scalar()
        or 0
    )

    return {
        "total_value": float(total_value),
        "total_products": int(total_products),
        "out_of_stock": int(out_of_stock),
    }

@app.get("/me/reports/last-inventory")
def last_inventory_report(
    db: Session = Depends(get_db),
    payload: dict = Depends(get_token_payload)
):
    store_id = int(payload["store_id"])

    last_closed = db.query(InventorySession).filter(
        InventorySession.store_id == store_id,
        InventorySession.is_active == False
    ).order_by(InventorySession.closed_at.desc()).first()

    if not last_closed:
        return {
            "total_value": 0,
            "total_products": 0,
            "out_of_stock": 0
        }

    total_products = db.query(func.count(Product.id)).filter(
        Product.store_id == store_id
    ).scalar() or 0

    out_of_stock = db.query(func.count(Product.id)).filter(
        Product.store_id == store_id,
        Product.stock <= 0
    ).scalar() or 0

    return {
        "total_value": float(last_closed.total_value or 0),
        "total_products": int(total_products),
        "out_of_stock": int(out_of_stock)
    }