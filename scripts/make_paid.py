import httpx

BASE = "http://127.0.0.1:8000"
client = httpx.Client(base_url=BASE, follow_redirects=False)

r = client.post("/admin/login", data={"username": "admin", "password": "admin123"})
assert r.status_code == 303, "login failed"

data = {
    "title_ru": "Material Containers",
    "title_en": "Material Containers",
    "description_ru": "Делает все секции в стиле Material 3.",
    "description_en": "Styles all sections in the Material 3 style.",
    "category_id": "1",
    "price": "150",
    "version": "1.0.0",
    "author": "@RnPlugins",
    "visible": "true",
    "is_protected": "true",
}
r = client.post("/admin/plugins/1/update", data=data, follow_redirects=False)
print("update:", r.status_code, r.headers.get("location", ""))

r = client.post("/admin/plugins/1/keys/create", follow_redirects=False)
print("key create:", r.status_code)
new_key = r.headers["location"].split("new_key=")[-1]
print("KEY:", new_key)

# test: no key -> 403, wrong key -> 403, valid key -> 200
print("no key:", client.get("/dl/1").status_code)
print("wrong key:", client.get("/dl/1?key=WRONG").status_code)
r = client.get(f"/dl/1?key={new_key}")
print("valid key:", r.status_code, "match:", r.content[:6] == b"__id__")

# plugin page shows price
page = client.get("/plugin/1")
print("price shown:", "150" in page.text)
client.close()
print("DONE")
