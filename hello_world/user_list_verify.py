import requests

'''
第一个测试练习
任务：查询user_list
步骤：
    1. 先登录拿token
    2. 调用 http://localhost:8080/system/user/list 借口查数据
'''

# 1. 先登录有权限的账号

# 登录地址
url = "http://localhost:8080/login"

# 账号密码信息
body = {
    "username": "admin",
    "password": "admin123"
}
# 登录
login_response = requests.post(url, json=body)

# 断言登录成功
assert login_response.status_code == 200, f'请求失败，http相应值{login_response.status_code}'

# 断言token长度大于0（获取到了）
token = login_response.json().get('token')
assert token, f'获取token失败，获取到的token：{token}，借口返回{login_response.text}'

# 查询用户list的接口地址
user_list_url = "http://localhost:8080/system/user/list"
# 封装请求头
headers = {'Authorization': f'Bearer {token}'}
# 分页，第一页，每页10条
result = requests.get(user_list_url, params={"pageNum": 1, "pageSize": 10}, headers=headers)
# 断言调用接口成功
assert result.status_code == 200, f"用户列表接口状态码异常，实际 {result.status_code}"
# 断言判断长度
data = result.json()
assert data.get("total") == 2, f"total 期望 2，实际 {data.get('total')}"
# 获取并打印用户列表
data = result.json()
print(f'总数：{data.get("total")}个账号')
# 断言第0个是admin
assert data['rows'][0]["userName"]  == 'admin', 'row的第一个用户名不是admin'

for row in data['rows']:
    print(f'userId: {row["userId"]}, userName: {row["userName"]}, nickName: {row["nickName"]}')

# 不带token
result2 = requests.get(user_list_url, params={"pageNum": 1, "pageSize": 10})
code = result2.json().get('code')
print(code)
assert result2.json().get('code') == 401, f'返回值非401，实际为：{code}'

# 最终结果
print("项验证全部通过")