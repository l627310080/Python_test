"""若依后端通用 HTTP 接口客户端模块。

封装登录鉴权与 GET/POST/PUT/DELETE 四种常用请求方法，底层通过独立 Session 复用
TCP 连接并经由统一内部方法 `_request` 注入 Bearer Token 与超时参数，消除重复请求模板。
"""

import requests

from ruoyi_test.common.config import BASE_URL, PASSWORD, REQUEST_TIMEOUT, USERNAME


class ApiClient:
    """若依接口客户端：登录后自动持有并在后续请求中携带 Bearer Token。

    Attributes:
        base_url: 被测服务根地址（如 http://localhost:8080）。
        timeout: 单次 HTTP 请求超时时间（单位：秒）。
        token: 登录成功后获取的 JWT 令牌字符串；尚未登录时为 None。
        _session: 当前客户端独占的 requests.Session，用于连接复用且与他角色完全隔离。
    """

    def __init__(self, base_url=BASE_URL, timeout=REQUEST_TIMEOUT):
        """初始化接口客户端实例。

        Args:
            base_url: 被测服务根地址，默认读取 common.config.BASE_URL。
            timeout: 请求超时秒数，默认读取 common.config.REQUEST_TIMEOUT。
        """
        # 保存服务根地址，供后续拼接具体接口路径使用
        self.base_url = base_url
        # 保存单次请求超时时间（秒），防止异常阻塞
        self.timeout = timeout
        # 初始化令牌为空，待调用 login() 成功后写入
        self.token = None
        # 每个客户端实例独占一个 Session，既复用连接又确保 admin 与 ry 互不串态
        self._session = requests.Session()

    def login(self, username=USERNAME, password=PASSWORD):
        """调用若依登录接口并将返回的 JWT Token 缓存到实例属性中。

        Args:
            username: 登录用户名，默认读取管理员账号 USERNAME。
            password: 登录密码，默认读取管理员密码 PASSWORD（严禁在日志/断言中打印）。

        Returns:
            requests.Response: 登录接口返回的完整 HTTP 响应对象。

        Raises:
            AssertionError: HTTP 状态码非 200、业务 code 非 200 或未返回有效 token。
        """
        # 构造登录接口 JSON 请求体参数
        body = {
            "username": username,  # 登录账号名
            "password": password,  # 登录明文密码
        }
        # 向 /login 发送 POST 请求；json 参数自动序列化为 JSON 并设置 Content-Type
        result = self._session.post(
            f"{self.base_url}/login",  # 拼接完整登录接口 URL
            json=body,  # 请求体 JSON 字典
            timeout=self.timeout,  # 超时秒数限制
        )
        # 安全审计：登录失败断言禁止打印密码或完整凭据，仅反馈状态码与业务提示
        assert result.status_code == 200, (
            f"登录 HTTP 状态码异常：{result.status_code}"
        )
        # 解析响应体 JSON 为 Python 字典
        resp_json = result.json()
        assert resp_json.get("code") == 200, (
            f"登录失败，业务码：{resp_json.get('code')}，提示：{resp_json.get('msg')}"
        )
        # 提取并缓存 JWT 令牌，供后续 _headers() 自动注入请求头
        self.token = resp_json.get("token")
        assert self.token, f"获取 token 失败，接口返回：{result.text}"
        return result

    def _headers(self):
        """构造包含鉴权令牌的内部请求头字典（单下划线前缀表示仅供类内部调用）。

        Returns:
            dict[str, str]: 包含 Authorization Bearer 头的字典。

        Raises:
            RuntimeError: 当客户端尚未登录（self.token 为空）时直接抛出用法错误。
        """
        if not self.token:
            raise RuntimeError("还没登录，self.token 是空的，先调 login()")
        # 若依后端要求 Authorization 头必须带 "Bearer " 前缀加一个空格
        return {"Authorization": f"Bearer {self.token}"}

    def _request(self, method, path, **kwargs):
        """统一发送带鉴权头与超时控制的 HTTP 请求，消除各方法重复样板。

        Args:
            method: HTTP 请求方法字符串（如 'GET'、'POST'、'PUT'、'DELETE'）。
            path: 接口相对路径（必须以 `/` 开头，例如 `/system/dept/list`）。
            **kwargs: 透传给 requests.Session.request 的关键字参数（如 params、json）。

        Returns:
            requests.Response: 接口返回的 HTTP 响应对象。
        """
        return self._session.request(
            method=method,  # HTTP 动词（GET / POST / PUT / DELETE）
            url=f"{self.base_url}{path}",  # 拼接完整请求地址
            headers=self._headers(),  # 自动注入 Bearer Token 鉴权头
            timeout=self.timeout,  # 统一超时秒数限制
            **kwargs,  # 透传 params / json 等请求参数
        )

    def get(self, path, params=None):
        """发送 GET 查询请求，自动携带鉴权 Token 与超时设置。

        Args:
            path: 接口相对路径（必须以 `/` 开头，例如 `/system/dept/list`）。
            params: 可选 URL 查询参数字典（如 `{"deptName": "部门"}`），默认 None。

        Returns:
            requests.Response: 接口返回的 HTTP 响应对象。
        """
        return self._request("GET", path, params=params)

    def post(self, path, json=None):
        """发送 POST 新增/提交请求，自动携带鉴权 Token 与超时设置。

        Args:
            path: 接口相对路径（以 `/` 开头，例如 `/system/dept`）。
            json: 可选 JSON 请求体字典，默认 None。

        Returns:
            requests.Response: 接口返回的 HTTP 响应对象。
        """
        return self._request("POST", path, json=json)

    def put(self, path, json=None):
        """发送 PUT 修改请求，自动携带鉴权 Token 与超时设置。

        Args:
            path: 接口相对路径（以 `/` 开头，例如 `/system/dept`）。
            json: 可选 JSON 请求体字典，默认 None。

        Returns:
            requests.Response: 接口返回的 HTTP 响应对象。
        """
        return self._request("PUT", path, json=json)

    def delete(self, path, json=None):
        """发送 DELETE 删除请求，自动携带鉴权 Token 与超时设置。

        Args:
            path: 接口相对路径（以 `/` 开头，例如 `/system/dept/200`）。
            json: 可选 JSON 请求体字典（多数删除接口仅靠路径传参），默认 None。

        Returns:
            requests.Response: 接口返回的 HTTP 响应对象。
        """
        return self._request("DELETE", path, json=json)
