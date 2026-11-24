import requests

# 1. 给若依后端发请求，看验证码
url = "http://localhost:8080/captchaImage"
r = requests.get(url)

print('状态码 = ', r.status_code)
print("返回内容前 100 字", r.text[:100])