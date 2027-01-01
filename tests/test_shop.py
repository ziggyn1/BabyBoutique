import os,tempfile,unittest,io,base64
from PIL import Image
from pathlib import Path
from fastapi.testclient import TestClient
os.environ.update(ALINTELLE_DEMO="1",ALINTELLE_COOKIE_SECURE="0",ALINTELLE_ADMIN_PASSWORD="TestPassword!123456",ALINTELLE_DB=str(Path(tempfile.mkdtemp())/"test.db"))
from shop import app
class ShopTests(unittest.TestCase):
 def test_photo_and_settings(self):
  with TestClient(app) as c:
   h={"X-CSRF-Token":c.post("/api/admin/login",json={"password":os.environ["ALINTELLE_ADMIN_PASSWORD"]}).json()["csrf"]}
   self.assertEqual(c.put("/api/admin/settings",headers=h,json={"shipping_bani":1800}).status_code,200)
   self.assertEqual(c.get("/api/catalog").json()["shipping_bani"],1800)
   self.assertEqual(c.post("/api/admin/photos",headers=h,json={"data":"not a photo"}).status_code,422)
   b=io.BytesIO();Image.new("RGB",(20,20),"red").save(b,format="PNG")
   path=c.post("/api/admin/photos",headers=h,json={"data":base64.b64encode(b.getvalue()).decode()}).json()["image"]
   self.assertEqual(c.get(path).status_code,200)
   self.assertEqual(c.get("/admin.html").status_code,200)
   self.assertEqual(c.get("/").status_code,200)
 def test_workflow(self):
  with TestClient(app) as c:
   self.assertEqual(c.get("/api/admin/orders").status_code,401)
   self.assertEqual(c.post("/api/admin/login",json={"password":"wrong"}).status_code,401)
   csrf=c.post("/api/admin/login",json={"password":os.environ["ALINTELLE_ADMIN_PASSWORD"]}).json()["csrf"]
   h={"X-CSRF-Token":csrf}
   p=c.get("/api/catalog").json()["products"][0]
   p["variants"][0]["stock"]=1
   self.assertEqual(c.put(f"/api/admin/products/{p['id']}",json=p).status_code,403)
   self.assertEqual(c.put(f"/api/admin/products/{p['id']}",headers=h,json=p).status_code,200)
   body={"customer":{"name":"Client Demo","email":"demo@example.test","phone":"0712345678","address":"Adresa demo","city":"București","county":"București"},"items":[{"product_id":p["id"],"color":p["variants"][0]["name"],"motif":p["motifs"][0],"name":"Sofia","quantity":1}]}
   wrong={**body,"items":[{**body["items"][0],"color":"invalid"}]}
   self.assertEqual(c.post("/api/orders",json=wrong).status_code,422)
   bad={**body,"items":[body["items"][0],{**body["items"][0],"quantity":2}]}
   self.assertEqual(c.post("/api/orders",json=bad).status_code,409)
   order=c.post("/api/orders",json={**body,"total_bani":1});self.assertEqual(order.status_code,201,order.text)
   self.assertEqual(order.json()["total_bani"],p["price_bani"]+c.get("/api/catalog").json()["shipping_bani"])
   self.assertEqual(c.post("/api/orders",json=body).status_code,409)
   oid=order.json()["id"]
   self.assertEqual(c.patch(f"/api/admin/orders/{oid}",headers=h,json={"status":"cancelled"}).status_code,200)
   self.assertEqual(c.post("/api/orders",json=body).status_code,201)
   self.assertEqual(c.get("/api/admin/orders").json()["orders"][0]["customer"]["name"],"Client Demo")
   self.assertEqual(c.post("/api/admin/logout",headers=h).status_code,200)
   self.assertEqual(c.get("/api/admin/orders").status_code,401)
if __name__=="__main__":unittest.main()
