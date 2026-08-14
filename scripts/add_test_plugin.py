import os

import httpx

BASE = "http://127.0.0.1:8000"
PLUGIN_FILE = r"C:\Users\qwimpy\Downloads\Telegram Desktop\Material_Containers.plugin"

RU_DESC = "Делает все секции в стиле Material 3."
EN_DESC = "Styles all sections in the Material 3 style."

client = httpx.Client(base_url=BASE, follow_redirects=False)

r = client.post("/admin/login", data={"username": "admin", "password": "admin123"})
assert r.status_code == 303, f"login failed: {r.status_code}"
print("login OK")

# category "modules" if not exists
cats = client.get("/admin/categories")
cat_id = None
if "modules" in cats.text:
    # find id from plugin list page instead — simpler: create plugin without category if unsure
    pass

# create category modules (will 303; if slug exists, we ignore)
r = client.post("/admin/categories/create", data={
    "name_ru": "Модули", "name_en": "Modules", "slug": "modules", "sort_order": 1,
})
print("category create:", r.status_code, r.headers.get("location", ""))

# find the created category id by checking edit link
r2 = client.get("/admin/categories")
cat_id = None
import re
m = re.search(r"/admin/categories/(\d+)/update", r2.text)
if m:
    cat_id = int(m.group(1))
print("category id:", cat_id)

with open(PLUGIN_FILE, "rb") as f:
    file_bytes = f.read()

data = {
    "title_ru": "Material Containers",
    "title_en": "Material Containers",
    "description_ru": RU_DESC,
    "description_en": EN_DESC,
    "category_id": str(cat_id) if cat_id else "",
    "price": "0",
    "version": "1.0.0",
    "author": "@RnPlugins",
    "visible": "true",
    "is_protected": "false",
}
files = {"file": ("Material_Containers.plugin", file_bytes, "application/octet-stream")}

r = client.post("/admin/plugins/create", data=data, files=files, follow_redirects=False)
print("plugin create:", r.status_code, r.headers.get("location", ""))

# verify on public site
page = client.get("/plugin/1")
print("plugin page:", page.status_code, "Material Containers" in page.text)

# verify file downloads
dl = client.get("/dl/1")
print("download:", dl.status_code, "bytes:", len(dl.content), "match:", dl.content == file_bytes)

client.close()
print("DONE")
