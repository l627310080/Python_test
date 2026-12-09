import requests

# 拿token
url = "http://localhost:8080/login"
body = {
    "username": "admin",
    "password": "admin123"
}

r = requests.post(url, json=body)

print('状态码 = ', r.status_code)
print('完整返回 = ', r.json())

token = r.json().get('token')
print('token长度 = ', len(token) if token else '没拿到')