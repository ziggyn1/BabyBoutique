"""Same-origin boutique MVP. Run only on a private HTTPS test instance until launch review."""
from contextlib import contextmanager, asynccontextmanager
from pathlib import Path
import os,json,sqlite3,secrets,hashlib,hmac,time,uuid,base64,io,re
from datetime import datetime,timezone
from typing import Literal
from fastapi import FastAPI,Request,Response,HTTPException,Depends
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,Field,field_validator
from PIL import Image,ImageOps

ROOT=Path(__file__).parent
DATA=Path(os.environ.get("ALINTELLE_DATA","data")); DATA.mkdir(parents=True,exist_ok=True)
MEDIA=DATA/"media"; MEDIA.mkdir(exist_ok=True)
DSN=os.environ.get("DATABASE_URL","")
DEMO=os.environ.get("ALINTELLE_DEMO")=="1"
SECURE=os.environ.get("ALINTELLE_COOKIE_SECURE","1")=="1"
SESSION_AGE=8*3600
COOKIE="alintelle_admin"
MAX_IMAGE=5*1024*1024
def db_sql(s): return s.replace("?", "%s") if DSN else s
@contextmanager
def db(write=False):
 if DSN:
  import psycopg
  from psycopg.rows import dict_row
  conn=psycopg.connect(DSN,row_factory=dict_row)
 else:
  if not DEMO: raise RuntimeError("DATABASE_URL required outside demo mode")
  conn=sqlite3.connect(os.environ.get("ALINTELLE_DB",str(DATA/"demo.db")),timeout=10)
  conn.row_factory=sqlite3.Row
  if write: conn.execute("BEGIN IMMEDIATE")
 try: yield conn;conn.commit()
 except Exception: conn.rollback();raise
 finally: conn.close()
def q(c,sql,*params): return c.execute(db_sql(sql),params)
def dump(v):return json.dumps(v,ensure_ascii=False,separators=(",",":"))
def now():return datetime.now(timezone.utc).isoformat()
def lock():return " FOR UPDATE" if DSN else ""
def fail(code,msg):raise HTTPException(code,msg)
def passwd(p,salt):return hashlib.scrypt(p.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex()
def tokenhash(t):return hashlib.sha256(t.encode()).hexdigest()
SCHEMA=[
"CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
"CREATE TABLE IF NOT EXISTS products (id TEXT PRIMARY KEY, data TEXT NOT NULL)",
"CREATE TABLE IF NOT EXISTS orders (id TEXT PRIMARY KEY, created TEXT NOT NULL, data TEXT NOT NULL)",
"CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, expires BIGINT NOT NULL, csrf TEXT NOT NULL)",
"CREATE TABLE IF NOT EXISTS login_attempts (ip TEXT PRIMARY KEY, start BIGINT NOT NULL, attempts INTEGER NOT NULL)"
]
colors=[{"name":"Ivoire","hex":"#efe5d3","stock":None},{"name":"Roz pudrat","hex":"#d9b8b4","stock":None},{"name":"Albastru pudrat","hex":"#b9c9d4","stock":None},{"name":"Șampanie","hex":"#d4bea2","stock":None}]
def seed():
 for id,title,kind,tile,price,motif in [("ursulet","Trusou Ursuleț","trusou","50% 0",24900,"Ursuleț"),("iepuras","Trusou Iepuraș","trusou","100% 0",26900,"Iepuraș"),("leagan","Cutie Leagăn","cutie","0 100%",18900,"Steluțe"),("flori","Cutie Flori de câmp","cutie","50% 100%",21900,"Flori")]:
  yield {"id":id,"title":title,"type":kind,"description":"Model demonstrativ, personalizat cu nume și broderie.","price_bani":price,"compare_bani":None,"variants":colors,"motifs":[motif,"Inimioare"],"active":True,"image":"","tile":tile}
def init():
 password=os.environ.get("ALINTELLE_ADMIN_PASSWORD","")
 with db(True) as c:
  for s in SCHEMA:q(c,s)
  if not q(c,"SELECT value FROM meta WHERE key=?","admin").fetchone():
   if len(password)<12:raise RuntimeError("Set ALINTELLE_ADMIN_PASSWORD, minimum 12 characters")
   salt=secrets.token_hex(16);q(c,"INSERT INTO meta VALUES (?,?)","admin",dump({"salt":salt,"hash":passwd(password,salt)}))
  if not q(c,"SELECT value FROM meta WHERE key=?","shipping").fetchone():q(c,"INSERT INTO meta VALUES (?,?)","shipping","2000" if DEMO else "0")
  if DEMO and not q(c,"SELECT value FROM meta WHERE key=?","seeded").fetchone():
   for p in seed():q(c,"INSERT INTO products VALUES (?,?)",p["id"],dump(p))
   q(c,"INSERT INTO meta VALUES (?,?)","seeded","true")
@asynccontextmanager
async def lifespan(app):
 init();yield
app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
@app.middleware("http")
async def headers(request,call_next):
 if request.url.path.startswith("/api/"):
  if request.method not in ("GET","HEAD"):
   origin=request.headers.get("origin")
   allowed=os.environ.get("ALINTELLE_ORIGIN")
   if origin and origin not in ([allowed] if allowed else [str(request.base_url).rstrip("/")]):
    return Response(status_code=403)
  try:
   if int(request.headers.get("content-length","0"))>8*1024*1024:return Response(status_code=413)
  except ValueError:return Response(status_code=400)
 response=await call_next(request)
 response.headers["X-Content-Type-Options"]="nosniff"
 response.headers["Referrer-Policy"]="same-origin"
 response.headers["X-Frame-Options"]="DENY"
 response.headers["Content-Security-Policy"]="default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; script-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
 if request.url.path.startswith("/api/"):response.headers["Cache-Control"]="no-store"
 return response
class Variant(BaseModel):
 name:str=Field(min_length=1,max_length=40)
 hex:str=Field(pattern=r"^#[0-9A-Fa-f]{6}$")
 stock:int|None=Field(default=None,ge=0,le=100000)
class Product(BaseModel):
 id:str=Field(pattern=r"^[a-z0-9-]{1,60}$")
 title:str=Field(min_length=1,max_length=100)
 type:Literal["trusou","cutie"]
 description:str=Field(max_length=1000)
 price_bani:int=Field(ge=1,le=10000000)
 compare_bani:int|None=Field(default=None,ge=1,le=10000000)
 variants:list[Variant]=Field(min_length=1,max_length=20)
 motifs:list[str]=Field(min_length=1,max_length=20)
 active:bool=True
 image:str=Field(default="",pattern=r"^(|/media/[a-f0-9]{32}\.jpg)$")
 tile:Literal["50% 0","100% 0","0 100%","50% 100%","0 0"]="0 0"
 @field_validator("variants")
 @classmethod
 def unique(cls,v):
  if len({x.name for x in v})!=len(v):raise ValueError("duplicate variants")
  return v
 @field_validator("motifs")
 @classmethod
 def valid_motifs(cls,v):
  if len(set(v))!=len(v) or any(not x.strip() or len(x)>40 for x in v):raise ValueError("invalid motifs")
  return v
class Customer(BaseModel):
 name:str=Field(min_length=2,max_length=100)
 email:str=Field(min_length=3,max_length=254,pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
 phone:str=Field(min_length=7,max_length=25,pattern=r"^[0-9+ ()-]+$")
 address:str=Field(min_length=4,max_length=200)
 city:str=Field(min_length=2,max_length=80)
 county:str=Field(min_length=2,max_length=80)
class Line(BaseModel):
 product_id:str=Field(pattern=r"^[a-z0-9-]{1,60}$")
 color:str=Field(min_length=1,max_length=40)
 motif:str=Field(min_length=1,max_length=40)
 name:str=Field(default="",max_length=35)
 quantity:int=Field(ge=1,le=20)
class Cart(BaseModel):
 customer:Customer
 items:list[Line]=Field(min_length=1,max_length=30)
class Login(BaseModel):password:str=Field(max_length=300)
class Shipping(BaseModel):shipping_bani:int=Field(ge=0,le=100000)
class OrderStatus(BaseModel):status:Literal["new","confirmed","in_progress","shipped","completed","cancelled"]
class Upload(BaseModel):data:str=Field(max_length=7_000_000)
def session(request:Request):
 t=request.cookies.get(COOKIE,"")
 if not t:fail(401,"Autentificare necesară.")
 with db() as c:
  r=q(c,"SELECT expires,csrf FROM sessions WHERE token=?",tokenhash(t)).fetchone()
 if not r or r["expires"]<=time.time():fail(401,"Sesiune expirată.")
 if request.method not in ("GET","HEAD") and not hmac.compare_digest(r["csrf"],request.headers.get("X-CSRF-Token","")):fail(403,"Token CSRF invalid.")
 return r["csrf"]
@app.get("/health")
def health():
 with db() as c:q(c,"SELECT 1").fetchone()
 return {"ok":True,"demo":DEMO}
@app.get("/api/catalog")
def catalog():
 with db() as c:
  products=[json.loads(r["data"]) for r in q(c,"SELECT data FROM products ORDER BY id").fetchall()]
  shipping=int(q(c,"SELECT value FROM meta WHERE key=?","shipping").fetchone()["value"])
 return {"demo":DEMO,"products":[p for p in products if p["active"]],"shipping_bani":shipping}
@app.post("/api/orders",status_code=201)
def order(cart:Cart):
 if not DEMO and os.environ.get("ALINTELLE_ACCEPT_ORDERS")!="1":fail(503,"Comenzile sunt momentan dezactivate.")
 with db(True) as c:
  products={}
  for pid in sorted({i.product_id for i in cart.items}):
   r=q(c,"SELECT data FROM products WHERE id=?"+lock(),pid).fetchone()
   if not r:fail(422,"Produs indisponibil.")
   products[pid]=json.loads(r["data"])
  items=[];subtotal=0
  for i in cart.items:
   p=products[i.product_id];v=next((v for v in p["variants"] if v["name"]==i.color),None)
   if not p["active"] or v is None or i.motif not in p["motifs"]:fail(422,"Variantă indisponibilă.")
   if v["stock"] is not None:
    if v["stock"]<i.quantity:fail(409,"Stoc insuficient.")
    v["stock"]-=i.quantity
   subtotal+=p["price_bani"]*i.quantity
   items.append({**i.model_dump(),"title":p["title"],"price_bani":p["price_bani"],"stock_reserved":v["stock"] is not None})
  for p in products.values():q(c,"UPDATE products SET data=? WHERE id=?",dump(p),p["id"])
  shipping=int(q(c,"SELECT value FROM meta WHERE key=?","shipping").fetchone()["value"])
  oid=secrets.token_hex(8).upper();o={"id":oid,"created":now(),"status":"new","customer":cart.customer.model_dump(),"items":items,"subtotal_bani":subtotal,"shipping_bani":shipping,"total_bani":subtotal+shipping,"demo":DEMO,"history":[{"status":"new","at":now()}]}
  q(c,"INSERT INTO orders VALUES (?,?,?)",oid,o["created"],dump(o))
 return {"id":oid,"total_bani":o["total_bani"],"demo":DEMO}
@app.post("/api/admin/login")
def login(data:Login,req:Request,res:Response):
 ip=req.client.host if req.client else "unknown";t=int(time.time())
 with db(True) as c:
  q(c,"INSERT INTO login_attempts VALUES (?,?,?) ON CONFLICT(ip) DO NOTHING",ip,t,0)
  row=q(c,"SELECT start,attempts FROM login_attempts WHERE ip=?"+lock(),ip).fetchone()
  start=row["start"] if row["start"]>t-900 else t;attempts=row["attempts"] if start==row["start"] else 0
  if attempts>=8:fail(429,"Prea multe încercări. Încearcă mai târziu.")
  q(c,"UPDATE login_attempts SET start=?,attempts=? WHERE ip=?",start,attempts+1,ip)
  saved=json.loads(q(c,"SELECT value FROM meta WHERE key=?","admin").fetchone()["value"])
  valid=hmac.compare_digest(saved["hash"],passwd(data.password,saved["salt"]))
  if valid:
   q(c,"DELETE FROM login_attempts WHERE ip=?",ip);q(c,"DELETE FROM sessions WHERE expires<?",t)
   tok=secrets.token_urlsafe(32);csrf=secrets.token_urlsafe(32)
   q(c,"INSERT INTO sessions VALUES (?,?,?)",tokenhash(tok),t+SESSION_AGE,csrf)
 if not valid:fail(401,"Parolă incorectă.")
 res.set_cookie(COOKIE,tok,max_age=SESSION_AGE,httponly=True,secure=SECURE,samesite="strict",path="/")
 return {"csrf":csrf}
@app.get("/api/admin/session")
def who(csrf=Depends(session)):return {"csrf":csrf}
@app.post("/api/admin/logout")
def logout(req:Request,res:Response,csrf=Depends(session)):
 with db(True) as c:q(c,"DELETE FROM sessions WHERE token=?",tokenhash(req.cookies[COOKIE]))
 res.delete_cookie(COOKIE,path="/",secure=SECURE,httponly=True,samesite="strict");return {"ok":True}
@app.get("/api/admin/products")
def admin_products(csrf=Depends(session)):
 with db() as c:return {"products":[json.loads(r["data"]) for r in q(c,"SELECT data FROM products ORDER BY id").fetchall()]}
@app.put("/api/admin/products/{pid}")
def save_product(pid:str,p:Product,csrf=Depends(session)):
 if pid!=p.id:fail(422,"ID invalid.")
 if p.active and not DEMO and not p.image:fail(422,"Adaugă fotografia reală înainte de activare.")
 if p.image and not (MEDIA/Path(p.image).name).is_file():fail(422,"Fotografie invalidă.")
 d=p.model_dump()
 with db(True) as c:q(c,"INSERT INTO products VALUES (?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data",pid,dump(d))
 return d
@app.post("/api/admin/photos")
def photo(p:Upload,csrf=Depends(session)):
 try:
  raw=base64.b64decode(p.data,validate=True)
  if len(raw)>MAX_IMAGE:raise ValueError()
  with Image.open(io.BytesIO(raw)) as im:
   if im.width*im.height>25_000_000:raise ValueError()
   im=ImageOps.exif_transpose(im).convert("RGB");im.thumbnail((1600,1600));name=uuid.uuid4().hex+".jpg";im.save(MEDIA/name,quality=88)
 except Exception:fail(422,"Imagine invalidă sau prea mare (5 MB).")
 return {"image":"/media/"+name}
@app.get("/api/admin/orders")
def admin_orders(csrf=Depends(session)):
 with db() as c:return {"orders":[json.loads(r["data"]) for r in q(c,"SELECT data FROM orders ORDER BY created DESC").fetchall()]}
@app.patch("/api/admin/orders/{oid}")
def set_status(oid:str,s:OrderStatus,csrf=Depends(session)):
 with db(True) as c:
  r=q(c,"SELECT data FROM orders WHERE id=?"+lock(),oid).fetchone()
  if not r:fail(404,"Comandă inexistentă.")
  o=json.loads(r["data"])
  if o["status"]==s.status:return o
  transitions={"new":["confirmed","cancelled"],"confirmed":["in_progress","cancelled"],"in_progress":["shipped","cancelled"],"shipped":["completed"],"completed":[],"cancelled":[]}
  if s.status not in transitions[o["status"]]:fail(409,"Tranziție de stare invalidă.")
  if s.status=="cancelled":
   for pid in sorted({i["product_id"] for i in o["items"]}):
    r=q(c,"SELECT data FROM products WHERE id=?"+lock(),pid).fetchone()
    if not r:continue
    p=json.loads(r["data"])
    for item in o["items"]:
     if item["product_id"]!=pid:continue
     v=next((v for v in p["variants"] if v["name"]==item["color"]),None)
     if item.get("stock_reserved") and v and v["stock"] is not None:v["stock"]+=item["quantity"]
    q(c,"UPDATE products SET data=? WHERE id=?",dump(p),pid)
  o["status"]=s.status;o["history"].append({"status":s.status,"at":now()})
  q(c,"UPDATE orders SET data=? WHERE id=?",dump(o),oid)
 return o
@app.put("/api/admin/settings")
def shipping(s:Shipping,csrf=Depends(session)):
 with db(True) as c:q(c,"UPDATE meta SET value=? WHERE key=?",str(s.shipping_bani),"shipping")
 return s
app.mount("/media",StaticFiles(directory=MEDIA),name="media")
app.mount("/",StaticFiles(directory=ROOT/"site",html=True),name="site")
