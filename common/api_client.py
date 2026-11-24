import requests
from common.config import BASE_URL, USERNAME, PASSWORD


class ApiClient:
    """若依接口客户端，登录一次，后续请求自动带 token"""

    def __init__(self, base_url=BASE_URL):
        # 初始化base_url和token
        self.base_url = base_url
        self.token = None

    def login(self, username=USERNAME, password=PASSWORD):
        """
        登录，成功后把 token 存到 self.token
        返回：登录接口的响应对象
        """
        body = {
            "username": username,
            "password": password
        }
        result = requests.post(self.base_url + "/login", json=body)
        assert result.status_code == 200 and result.json()['code'] == 200, "登录失败"
        self.token = result.json()["token"]
        assert self.token, f'获取token失败，获取到的token：{self.token}，接口返回{result.text}'
        return result

    def _headers(self):
        """内部方法：拼请求头。下划线开头表示只在类内部用"""
        if not self.token:
            raise RuntimeError("还没登录，self.token 是空的，先调 login()")
        return {"Authorization": f"Bearer {self.token}"}

    def get(self, path, params=None):
        """发 GET，自动带 token"""
        return requests.get(f"{self.base_url}{path}", headers=self._headers(), params=params)

    def post(self, path, json=None):
        """发 POST，自动带 token"""
        return requests.post(f"{self.base_url}{path}", json=json, headers=self._headers())
