from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, create_engine, func, or_
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker

BASE = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = Path("/tmp/restaurant.db") if os.getenv("VERCEL") else BASE / "restaurant.db"
DB_URL = os.getenv("DATABASE_URL", f"sqlite:///{DEFAULT_DB_PATH}")
engine = create_engine(DB_URL, connect_args={"check_same_thread": False} if DB_URL.startswith("sqlite") else {})
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
SECRET = os.getenv("JWT_SECRET", "dev-only-change-this-secret-before-deployment")
if os.getenv("ENVIRONMENT", "development").lower() == "production" and SECRET == "dev-only-change-this-secret-before-deployment":
    raise RuntimeError("Set JWT_SECRET to a strong secret in production")
ALGORITHM = "HS256"
pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
bearer = HTTPBearer(auto_error=False)

class Base(DeclarativeBase): pass

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(30), default="admin")

class Category(Base):
    __tablename__ = "categories"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    items: Mapped[list[MenuItem]] = relationship(back_populates="category")

class MenuItem(Base):
    __tablename__ = "menu_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    available: Mapped[bool] = mapped_column(Boolean, default=True)
    category: Mapped[Category] = relationship(back_populates="items")

class Customer(Base):
    __tablename__ = "customers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), index=True)
    phone: Mapped[str] = mapped_column(String(30), default="")
    email: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)

class RestaurantTable(Base):
    __tablename__ = "restaurant_tables"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60), unique=True)
    seats: Mapped[int] = mapped_column(Integer, default=4)
    status: Mapped[str] = mapped_column(String(30), default="Available")

class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_no: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    customer_id: Mapped[Optional[int]] = mapped_column(ForeignKey("customers.id"), nullable=True)
    table_id: Mapped[Optional[int]] = mapped_column(ForeignKey("restaurant_tables.id"), nullable=True)
    customer_name: Mapped[str] = mapped_column(String(120), default="Walk-in")
    status: Mapped[str] = mapped_column(String(30), default="Pending", index=True)
    payment_method: Mapped[str] = mapped_column(String(20))
    payment_status: Mapped[str] = mapped_column(String(20), default="Paid")
    subtotal: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    discount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    tax: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    total: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    items: Mapped[list[OrderItem]] = relationship(back_populates="order", cascade="all, delete-orphan")

class OrderItem(Base):
    __tablename__ = "order_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    menu_item_id: Mapped[Optional[int]] = mapped_column(ForeignKey("menu_items.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(120))
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    order: Mapped[Order] = relationship(back_populates="items")

class InventoryItem(Base):
    __tablename__ = "inventory_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    unit: Mapped[str] = mapped_column(String(20), default="kg")
    quantity: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=0)
    min_quantity: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=5)

class Setting(Base):
    __tablename__ = "restaurant_settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(Text)

class CategoryIn(BaseModel): name: str = Field(min_length=2, max_length=80)
class MenuIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = ""
    price: Decimal = Field(gt=0)
    category_id: int
    active: bool = True
    available: bool = True
class CustomerIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    phone: str = ""
    email: Optional[str] = None
class TableIn(BaseModel): name: str; seats: int = Field(default=4, ge=1, le=30); status: str = "Available"
class CartItem(BaseModel): menu_item_id: Optional[int] = None; name: str; quantity: int = Field(ge=1); unit_price: Decimal = Field(gt=0)
class OrderIn(BaseModel): customer_id: Optional[int] = None; customer_name: str = "Walk-in"; table_id: Optional[int] = None; payment_method: str = "Cash"; discount: Decimal = Field(default=Decimal(0), ge=0); tax_rate: Decimal = Field(default=Decimal("5"), ge=0, le=100); items: list[CartItem] = Field(min_length=1)
class InventoryIn(BaseModel): name: str; unit: str = "kg"; quantity: Decimal = Field(ge=0); min_quantity: Decimal = Field(default=Decimal(5), ge=0)
class LoginIn(BaseModel): email: EmailStr; password: str
class SettingsIn(BaseModel): settings: dict[str, str]

app = FastAPI(title="Saffron & Stone Restaurant", version="1.0.0", description="Restaurant operations, billing and analytics API")
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "*").split(","), allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
def db_session():
    db = SessionLocal()
    try: yield db
    finally: db.close()
def serialize(model):
    return {c.name: getattr(model, c.name) for c in model.__table__.columns}
def money(v): return Decimal(v).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
def calculate(subtotal: Decimal, discount: Decimal, rate: Decimal):
    discount = min(money(discount), money(subtotal)); taxable = max(Decimal(0), money(subtotal)-discount)
    tax = money(taxable * rate / Decimal(100)); return money(subtotal), discount, tax, money(taxable+tax)
def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(db_session)):
    if not credentials: raise HTTPException(401, "Sign in to continue")
    try: uid = int(jwt.decode(credentials.credentials, SECRET, algorithms=[ALGORITHM])["sub"])
    except (JWTError, ValueError, KeyError): raise HTTPException(401, "Session expired; please sign in again")
    user = db.get(User, uid)
    if not user: raise HTTPException(401, "User session is no longer valid")
    return user

@app.on_event("startup")
def startup():
    Base.metadata.create_all(engine)
    with SessionLocal() as db: seed(db)
def seed(db):
    categories = ["Starters", "Main Course", "Biryani", "Pizza", "Burgers", "Beverages", "Desserts"]
    cat_map = {}
    for name in categories:
        c = db.query(Category).filter_by(name=name).first()
        if not c: c=Category(name=name); db.add(c); db.flush()
        cat_map[name]=c.id
    if not db.query(User).filter_by(email="admin@restaurant.com").first(): db.add(User(name="Restaurant Admin",email="admin@restaurant.com",password_hash=pwd.hash("Admin@123")))
    menu=[("Paneer Tikka","Smoky tandoori cottage cheese",289,"Starters"),("Chicken Tikka","Chargrilled chicken with spices",349,"Starters"),("Hara Bhara Kebab","Spinach and green pea patties",229,"Starters"),("Crispy Corn","Crunchy sweet corn, chilli lime",199,"Starters"),("Dal Makhani","Slow cooked black lentils",299,"Main Course"),("Paneer Butter Masala","Paneer in tomato makhani gravy",329,"Main Course"),("Butter Chicken","Tandoori chicken in rich gravy",389,"Main Course"),("Palak Paneer","Cottage cheese with spinach",299,"Main Course"),("Veg Biryani","Dum cooked seasonal vegetables",279,"Biryani"),("Chicken Dum Biryani","Hyderabadi dum chicken biryani",359,"Biryani"),("Mutton Biryani","Slow cooked mutton dum biryani",429,"Biryani"),("Egg Biryani","Fragrant basmati with egg",299,"Biryani"),("Margherita Pizza","Classic tomato, mozzarella, basil",299,"Pizza"),("Farmhouse Pizza","Garden vegetables and mozzarella",399,"Pizza"),("Pepperoni Pizza","Pepperoni, mozzarella, tomato",449,"Pizza"),("BBQ Chicken Pizza","Smoky barbecue chicken",429,"Pizza"),("Classic Veg Burger","Crispy vegetable patty",199,"Burgers"),("Crispy Chicken Burger","Crispy chicken, house sauce",249,"Burgers"),("Paneer Burger","Spiced paneer patty",229,"Burgers"),("Masala Chai","Freshly brewed Indian tea",49,"Beverages"),("Mango Lassi","Chilled sweet mango yoghurt",119,"Beverages"),("Fresh Lime Soda","Sweet or salted lime soda",89,"Beverages"),("Cold Coffee","Iced coffee with cream",149,"Beverages"),("Gulab Jamun","Warm khoya dumplings, two pieces",99,"Desserts"),("Rasmalai","Soft cheese in saffron milk",129,"Desserts"),("Chocolate Brownie","Warm brownie with chocolate",159,"Desserts"),("Kulfi","Traditional malai kulfi",89,"Desserts")]
    for name,desc,price,cat in menu:
        if not db.query(MenuItem).filter_by(name=name).first(): db.add(MenuItem(name=name,description=desc,price=price,category_id=cat_map[cat]))
    for i in range(1,11):
        if not db.query(RestaurantTable).filter_by(name=f"T{i:02}").first(): db.add(RestaurantTable(name=f"T{i:02}",seats=4 if i<7 else 6))
    for name,phone in [("Aarav Sharma","9876501001"),("Diya Patel","9876501002"),("Kabir Mehta","9876501003"),("Ananya Rao","9876501004"),("Vivaan Iyer","9876501005"),("Myra Nair","9876501006"),("Arjun Singh","9876501007"),("Isha Kapoor","9876501008"),("Reyansh Das","9876501009"),("Sara Khan","9876501010")]:
        if not db.query(Customer).filter_by(phone=phone).first(): db.add(Customer(name=name,phone=phone))
    for name,unit,q,m in [("Basmati rice","kg",24,8),("Paneer","kg",9,3),("Chicken","kg",12,4),("Tomatoes","kg",18,5),("Onions","kg",21,5),("Cream","L",3,4),("Mozzarella","kg",7,2),("Cooking oil","L",15,5)]:
        if not db.query(InventoryItem).filter_by(name=name).first(): db.add(InventoryItem(name=name,unit=unit,quantity=q,min_quantity=m))
    for k,v in {"restaurant_name":"Saffron & Stone","address":"24 Residency Road, Bengaluru, Karnataka 560025","phone":"+91 80 4567 8900","gstin":"29AABCU9603R1ZM","currency":"INR","tax_rate":"5","invoice_prefix":"SS"}.items():
        if not db.get(Setting,k): db.add(Setting(key=k,value=v))
    db.commit()
    # Demo sales are deterministic and inserted only once, so the dashboard
    # has useful persisted history immediately after a fresh installation.
    if db.query(Order).count() == 0:
        products = db.query(MenuItem).order_by(MenuItem.id).all()
        guests = db.query(Customer).order_by(Customer.id).all()
        methods = ["UPI", "Cash", "Card", "UPI", "UPI", "Cash", "Card", "UPI", "Cash", "UPI", "Card", "UPI", "Cash", "UPI", "Card"]
        statuses = ["Completed", "Completed", "Completed", "Completed", "Preparing", "Ready", "Completed", "Completed", "Cancelled", "Completed", "Pending", "Completed", "Completed", "Ready", "Completed"]
        for n in range(15):
            chosen = [products[(n * 3) % len(products)], products[(n * 3 + 5) % len(products)]]
            qtys = [1 + (n % 2), 1]
            subtotal = money(sum((Decimal(x.price) * qty for x, qty in zip(chosen, qtys)), Decimal(0)))
            discount = money(subtotal * Decimal("0.05")) if n % 4 == 0 else Decimal("0.00")
            _, discount, tax, total = calculate(subtotal, discount, Decimal("5"))
            guest = guests[n % len(guests)]
            o = Order(invoice_no=f"SS-DEMO-{n+1:03}", customer_id=guest.id, customer_name=guest.name, status=statuses[n], payment_method=methods[n], subtotal=subtotal, discount=discount, tax=tax, total=total, created_at=datetime.utcnow()-timedelta(days=(14-n), hours=n % 9))
            for product, qty in zip(chosen, qtys):
                o.items.append(OrderItem(menu_item_id=product.id, name=product.name, quantity=qty, unit_price=product.price))
            db.add(o)
        db.commit()

@app.get("/")
def root():
    return {
        "name": "Saffron & Stone Restaurant API",
        "status": "ok",
        "health": "/api/health",
        "docs": "/docs",
    }

@app.get("/api/health")
def health(): return {"status":"ok","database": "connected"}
@app.post("/api/auth/login")
def login(payload: LoginIn, db: Session=Depends(db_session)):
    u=db.query(User).filter_by(email=payload.email).first()
    if not u or not pwd.verify(payload.password,u.password_hash): raise HTTPException(401,"Email or password is incorrect")
    token=jwt.encode({"sub":str(u.id),"exp":datetime.now(timezone.utc)+timedelta(hours=12)},SECRET,algorithm=ALGORITHM)
    return {"access_token":token,"token_type":"bearer","user":{"id":u.id,"name":u.name,"email":u.email,"role":u.role}}
@app.get("/api/auth/me")
def me(user: User=Depends(current_user)): return {"id":user.id,"name":user.name,"email":user.email,"role":user.role}

@app.get("/api/categories")
def categories(db: Session=Depends(db_session), user=Depends(current_user)): return [serialize(x) for x in db.query(Category).order_by(Category.id).all()]
@app.post("/api/categories")
def add_category(p:CategoryIn,db:Session=Depends(db_session),user=Depends(current_user)):
    if db.query(Category).filter_by(name=p.name).first(): raise HTTPException(409,"Category already exists")
    x=Category(name=p.name);db.add(x);db.commit();db.refresh(x);return serialize(x)
@app.get("/api/menu")
def menu(search:str="",category_id:int|None=None,active:bool|None=None,db:Session=Depends(db_session),user=Depends(current_user)):
    q=db.query(MenuItem).join(Category)
    if search:q=q.filter(or_(MenuItem.name.ilike(f"%{search}%"),MenuItem.description.ilike(f"%{search}%"),Category.name.ilike(f"%{search}%")))
    if category_id:q=q.filter(MenuItem.category_id==category_id)
    if active is not None:q=q.filter(MenuItem.active==active)
    return [{**serialize(x),"category":x.category.name} for x in q.order_by(MenuItem.name).all()]
@app.post("/api/menu")
def add_menu(p:MenuIn,db:Session=Depends(db_session),user=Depends(current_user)):
    if not db.get(Category,p.category_id):raise HTTPException(422,"Choose a valid category")
    x=MenuItem(**p.model_dump());db.add(x);db.commit();db.refresh(x);return serialize(x)
@app.put("/api/menu/{id}")
def edit_menu(id:int,p:MenuIn,db:Session=Depends(db_session),user=Depends(current_user)):
    x=db.get(MenuItem,id)
    if not x:raise HTTPException(404,"Menu item not found")
    for k,v in p.model_dump().items():setattr(x,k,v)
    db.commit();db.refresh(x);return serialize(x)
@app.delete("/api/menu/{id}")
def delete_menu(id:int,db:Session=Depends(db_session),user=Depends(current_user)):
    x=db.get(MenuItem,id)
    if not x:raise HTTPException(404,"Menu item not found")
    if db.query(OrderItem).filter_by(menu_item_id=id).first():x.active=False
    else:db.delete(x)
    db.commit();return {"ok":True}

@app.get("/api/customers")
def customers(search:str="",db:Session=Depends(db_session),user=Depends(current_user)):
    q=db.query(Customer)
    if search:q=q.filter(or_(Customer.name.ilike(f"%{search}%"),Customer.phone.ilike(f"%{search}%"),Customer.email.ilike(f"%{search}%")))
    return [{**serialize(c),"total_orders":db.query(Order).filter_by(customer_id=c.id).count(),"total_spending":float(db.query(func.coalesce(func.sum(Order.total),0)).filter_by(customer_id=c.id).scalar())} for c in q.order_by(Customer.name).all()]
@app.post("/api/customers")
def add_customer(p:CustomerIn,db:Session=Depends(db_session),user=Depends(current_user)):
    x=Customer(**p.model_dump());db.add(x);db.commit();db.refresh(x);return serialize(x)
@app.put("/api/customers/{id}")
def edit_customer(id:int,p:CustomerIn,db:Session=Depends(db_session),user=Depends(current_user)):
    x=db.get(Customer,id)
    if not x:raise HTTPException(404,"Customer not found")
    for k,v in p.model_dump().items():setattr(x,k,v)
    db.commit();db.refresh(x);return serialize(x)
@app.get("/api/customers/{id}/orders")
def customer_orders(id:int,db:Session=Depends(db_session),user=Depends(current_user)):
    if not db.get(Customer,id):raise HTTPException(404,"Customer not found")
    return [order_detail(o) for o in db.query(Order).filter_by(customer_id=id).order_by(Order.created_at.desc()).all()]
@app.get("/api/tables")
def tables(db:Session=Depends(db_session),user=Depends(current_user)):return [serialize(t) for t in db.query(RestaurantTable).order_by(RestaurantTable.name).all()]
@app.post("/api/tables")
def add_table(p:TableIn,db:Session=Depends(db_session),user=Depends(current_user)):
    x=RestaurantTable(**p.model_dump());db.add(x);db.commit();db.refresh(x);return serialize(x)
@app.put("/api/tables/{id}")
def edit_table(id:int,p:TableIn,db:Session=Depends(db_session),user=Depends(current_user)):
    x=db.get(RestaurantTable,id)
    if not x:raise HTTPException(404,"Table not found")
    for k,v in p.model_dump().items():setattr(x,k,v)
    db.commit();db.refresh(x);return serialize(x)
@app.delete("/api/tables/{id}")
def delete_table(id:int,db:Session=Depends(db_session),user=Depends(current_user)):
    x=db.get(RestaurantTable,id)
    if not x:raise HTTPException(404,"Table not found")
    if db.query(Order).filter_by(table_id=id).first():raise HTTPException(409,"This table is linked to order history and cannot be deleted")
    db.delete(x);db.commit();return {"ok":True}

@app.post("/api/orders")
def create_order(p:OrderIn,db:Session=Depends(db_session),user=Depends(current_user)):
    try:
        if p.payment_method not in ["Cash","UPI","Card"]:raise HTTPException(422,"Payment method must be Cash, UPI or Card")
        if p.customer_id and not db.get(Customer,p.customer_id):raise HTTPException(422,"Customer not found")
        table=db.get(RestaurantTable,p.table_id) if p.table_id else None
        if p.table_id and not table:raise HTTPException(422,"Table not found")
        if table and table.status!="Available":raise HTTPException(409,"Table is not available")
        validated_items = []
        for item in p.items:
            if item.menu_item_id:
                m=db.get(MenuItem,item.menu_item_id)
                if not m or not m.active or not m.available:raise HTTPException(422,f"{item.name} is unavailable")
                # Menu-linked prices and names are authoritative on the server.
                validated_items.append((m.id, m.name, item.quantity, Decimal(m.price)))
            else:
                validated_items.append((None, item.name, item.quantity, money(item.unit_price)))
        subtotal=money(sum((price*qty for _, _, qty, price in validated_items),Decimal(0)))
        st,discount,tax,total=calculate(subtotal,p.discount,p.tax_rate)
        prefix=db.get(Setting,"invoice_prefix");number=f"{prefix.value if prefix else 'SS'}-{datetime.now():%y%m%d}-{datetime.now():%H%M%S%f}"
        o=Order(invoice_no=number,customer_id=p.customer_id,table_id=p.table_id,customer_name=p.customer_name or "Walk-in",payment_method=p.payment_method,subtotal=st,discount=discount,tax=tax,total=total)
        for item_id, name, quantity, price in validated_items:o.items.append(OrderItem(menu_item_id=item_id,name=name,quantity=quantity,unit_price=price))
        db.add(o)
        if table:table.status="Occupied"
        db.commit();db.refresh(o);return order_detail(o)
    except Exception:
        db.rollback();raise
def order_detail(o):
    return {**serialize(o),"created_at":o.created_at.isoformat(),"items":[serialize(i) for i in o.items]}
@app.get("/api/orders")
def orders(search:str="",status:str="",start:date|None=None,end:date|None=None,limit:int=Query(100,le=500),offset:int=0,db:Session=Depends(db_session),user=Depends(current_user)):
    q=db.query(Order)
    if search:q=q.filter(or_(Order.invoice_no.ilike(f"%{search}%"),Order.customer_name.ilike(f"%{search}%")))
    if status:q=q.filter(Order.status==status)
    if start:q=q.filter(Order.created_at>=datetime.combine(start,datetime.min.time()))
    if end:q=q.filter(Order.created_at<datetime.combine(end+timedelta(days=1),datetime.min.time()))
    return [order_detail(o) for o in q.order_by(Order.created_at.desc()).offset(offset).limit(limit).all()]
@app.get("/api/orders/{id}")
def get_order(id:int,db:Session=Depends(db_session),user=Depends(current_user)):
    o=db.get(Order,id)
    if not o:raise HTTPException(404,"Order not found")
    return order_detail(o)
@app.put("/api/orders/{id}/status")
def set_status(id:int,status:str,db:Session=Depends(db_session),user=Depends(current_user)):
    if status not in ["Pending","Preparing","Ready","Completed","Cancelled"]:raise HTTPException(422,"Invalid order status")
    o=db.get(Order,id)
    if not o:raise HTTPException(404,"Order not found")
    if o.status=="Cancelled":raise HTTPException(409,"Cancelled orders cannot be changed")
    o.status=status
    if o.table_id and status in ["Completed","Cancelled"]:
        t=db.get(RestaurantTable,o.table_id)
        if t:t.status="Available"
    db.commit();return order_detail(o)
@app.delete("/api/orders/{id}")
def cancel_order(id:int,db:Session=Depends(db_session),user=Depends(current_user)):return set_status(id,"Cancelled",db,user)

@app.get("/api/invoices")
def invoices(db:Session=Depends(db_session),user=Depends(current_user)):return [order_detail(x) for x in db.query(Order).order_by(Order.created_at.desc()).all()]
@app.get("/api/invoices/{id}/pdf")
def invoice_pdf(id:int,db:Session=Depends(db_session),user=Depends(current_user)):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    from io import BytesIO
    o=db.get(Order,id)
    if not o:raise HTTPException(404,"Invoice not found")
    settings={x.key:x.value for x in db.query(Setting).all()};buf=BytesIO();c=canvas.Canvas(buf,pagesize=A4);w,h=A4;y=h-54
    c.setFont("Helvetica-Bold",20);c.drawString(48,y,settings.get("restaurant_name","Restaurant"));y-=24
    c.setFont("Helvetica",10);c.drawString(48,y,settings.get("address",""));y-=28
    c.drawString(48,y,f"Invoice: {o.invoice_no}    Date: {o.created_at:%d %b %Y, %I:%M %p}");y-=18
    c.drawString(48,y,f"Customer: {o.customer_name}    GSTIN: {settings.get('gstin','—')}");y-=35
    c.setFont("Helvetica-Bold",10);c.drawString(48,y,"Item");c.drawString(315,y,"Qty");c.drawString(370,y,"Unit price");c.drawString(475,y,"Amount");y-=16;c.setFont("Helvetica",10)
    for i in o.items:
        if y<80:c.showPage();y=h-50
        c.drawString(48,y,i.name[:40]);c.drawRightString(350,y,str(i.quantity));c.drawRightString(435,y,f"₹{i.unit_price:.2f}");c.drawRightString(545,y,f"₹{i.unit_price*i.quantity:.2f}");y-=19
    y-=10;c.line(350,y,545,y);y-=20
    for label,val in [("Subtotal",o.subtotal),("Discount",-o.discount),("GST",o.tax),("Grand total",o.total)]:c.drawString(375,y,label);c.drawRightString(545,y,f"₹{val:.2f}");y-=19
    y-=10;c.drawString(48,y,f"Payment: {o.payment_method} · {o.payment_status}");c.save();buf.seek(0)
    return Response(buf.read(),media_type="application/pdf",headers={"Content-Disposition":f'attachment; filename="{o.invoice_no}.pdf"'})

@app.get("/api/inventory")
def inventory(db:Session=Depends(db_session),user=Depends(current_user)):return [serialize(i) | {"low_stock":i.quantity<=i.min_quantity} for i in db.query(InventoryItem).order_by(InventoryItem.name).all()]
@app.post("/api/inventory")
def add_inventory(p:InventoryIn,db:Session=Depends(db_session),user=Depends(current_user)):
    x=InventoryItem(**p.model_dump());db.add(x);db.commit();db.refresh(x);return serialize(x)
@app.put("/api/inventory/{id}")
def edit_inventory(id:int,p:InventoryIn,db:Session=Depends(db_session),user=Depends(current_user)):
    x=db.get(InventoryItem,id)
    if not x:raise HTTPException(404,"Inventory item not found")
    for k,v in p.model_dump().items():setattr(x,k,v)
    db.commit();db.refresh(x);return serialize(x)
@app.delete("/api/inventory/{id}")
def del_inventory(id:int,db:Session=Depends(db_session),user=Depends(current_user)):
    x=db.get(InventoryItem,id)
    if not x:raise HTTPException(404,"Inventory item not found")
    db.delete(x);db.commit();return {"ok":True}
@app.get("/api/settings")
def get_settings(db:Session=Depends(db_session),user=Depends(current_user)):return {x.key:x.value for x in db.query(Setting).all()}
@app.put("/api/settings")
def put_settings(p:SettingsIn,db:Session=Depends(db_session),user=Depends(current_user)):
    for k,v in p.settings.items():
        row=db.get(Setting,k)
        if row:row.value=v
        else:db.add(Setting(key=k,value=v))
    db.commit();return get_settings(db,user)
@app.get("/api/dashboard/stats")
def stats(db:Session=Depends(db_session),user=Depends(current_user)):
    today=date.today();q=db.query(Order).filter(Order.created_at>=datetime.combine(today,datetime.min.time()),Order.status!="Cancelled");orders=q.all()
    all_orders=db.query(Order).filter(Order.status!="Cancelled").all()
    best=db.query(OrderItem.name,func.sum(OrderItem.quantity).label("qty")).join(Order).filter(Order.status!="Cancelled").group_by(OrderItem.name).order_by(func.sum(OrderItem.quantity).desc()).limit(5).all()
    recent=db.query(Order).order_by(Order.created_at.desc()).limit(6).all()
    return {"today_sales":float(sum((o.total for o in orders),Decimal(0))),"total_orders":len(orders),"completed_orders":sum(o.status=="Completed" for o in orders),"pending_orders":sum(o.status in ["Pending","Preparing","Ready"] for o in orders),"total_revenue":float(sum((o.total for o in all_orders),Decimal(0))),"average_order_value":float(sum((o.total for o in all_orders),Decimal(0))/len(all_orders)) if all_orders else 0,"best_sellers":[{"name":n,"quantity":int(qty)} for n,qty in best],"recent_transactions":[order_detail(o) for o in recent],"low_stock":db.query(InventoryItem).filter(InventoryItem.quantity<=InventoryItem.min_quantity).count()}
@app.get("/api/dashboard/revenue")
def revenue(period:str="week",db:Session=Depends(db_session),user=Depends(current_user)):
    days=30 if period=="month" else 7; start=datetime.combine(date.today()-timedelta(days=days-1),datetime.min.time());rows=db.query(Order).filter(Order.created_at>=start,Order.status!="Cancelled").all();data={}
    for i in range(days):data[(date.today()-timedelta(days=days-1-i)).isoformat()]=0.0
    for o in rows:data[o.created_at.date().isoformat()]=round(data.get(o.created_at.date().isoformat(),0)+float(o.total),2)
    return [{"date":k,"revenue":v} for k,v in data.items()]
@app.get("/api/reports/sales")
def report_sales(start:date|None=None,end:date|None=None,db:Session=Depends(db_session),user=Depends(current_user)):
    q=db.query(Order).filter(Order.status!="Cancelled")
    if start:q=q.filter(Order.created_at>=datetime.combine(start,datetime.min.time()))
    if end:q=q.filter(Order.created_at<datetime.combine(end+timedelta(days=1),datetime.min.time()))
    rows=q.order_by(Order.created_at.desc()).all()
    return {"orders":[order_detail(o) for o in rows],"revenue":float(sum((o.total for o in rows),Decimal(0))),"orders_count":len(rows),"tax":float(sum((o.tax for o in rows),Decimal(0))),"discount":float(sum((o.discount for o in rows),Decimal(0))),"payments":[{"method":m,"total":float(sum((o.total for o in rows if o.payment_method==m),Decimal(0)))} for m in ["Cash","UPI","Card"]]}

