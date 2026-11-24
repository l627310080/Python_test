import requests

BASE = "http://localhost:8080"
token = requests.post(BASE + "/login", json={"username": "admin", "password": "admin123"}).json()["token"]

r = requests.get(BASE + "/system/user/list")
print("无token   ->", r.status_code, r.json().get("code"), r.json().get("msg"))

r = requests.get(BASE + "/system/user/list", headers={"Authorization": "Bearer abc123"})
print("错token   ->", r.status_code, r.json().get("code"), r.json().get("msg"))

r = requests.get(BASE + "/system/user/list", headers={"Authorization": f"Bearer {token}"},
                 params={"pageNum": 1, "pageSize": 1000})
d = r.json()
print("pageSize=1000 ->", r.status_code, d.get("code"), "total", d.get("total"), "rows", len(d.get("rows") or []))

r = requests.get(BASE + "/system/user/list", headers={"Authorization": f"Bearer {token}"},
                 params={"pageNum": 0, "pageSize": 10})
d = r.json()
print("pageNum=0    ->", r.status_code, d.get("code"), "total", d.get("total"), "rows", len(d.get("rows") or []))
