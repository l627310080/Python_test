import requests

'''
任务：查询user_list
步骤：
    1. 先登录拿token
    2. 调用 http://localhost:8080/system/user/list 借口查数据
'''

# 登录
url = "http://localhost:8080/login"
body = {
    "username": "admin",
    "password": "admin123"
}
result = requests.post(url, json=body)

# 获取token
token = result.json().get('token')

# 根据token去拿用户list数据
user_list_url = "http://localhost:8080/system/user/list"
headers = {'Authorization': f'Bearer {token}'}
result2 = requests.get(user_list_url, params={"pageNum": 1, "pageSize": 10}, headers=headers)
# 遍历
data = result2.json()
print("总数 =", data["total"])
for row in data['rows']:
    print(row['userId'], row["userName"], row["nickName"])

