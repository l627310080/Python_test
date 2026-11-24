from common.api_client import ApiClient
import requests
from common.config import BASE_URL
import pytest


@pytest.fixture(scope="session")
def login():
    """
    @pytest.fixture(scope="session") 说明：
    取值	            执行次数	                用例跑完重建吗
    function（默认）	    每条用例各用各的	        重建
    class	            每个测试类内共享	        类内不建，换类才建
    module	            每个 .py 文件内共享	    文件内不建，换文件才建
    package	            每个包内共享	            包内不建
    session	            整次 pytest 运行共享     永远不重建
    scope="session" 的意思是：不管这次运行里有多少个文件、多少个文件夹，这个 fixture 全程只执行一次，所有用例共用同一份结果。
    """
    c = ApiClient()
    c.login()
    return c


def test_login_success():
    """验证 admin 能正常登录，且拿到 token"""
    c = ApiClient()
    r = c.login()

    assert r.status_code == 200
    assert r.json()["code"] == 200
    assert c.token, "登录没拿到 token"
    assert len(c.token) > 200


def test_user_list_with_token(login):
    """验证带 token 能查到用户列表"""
    r = login.get("/system/user/list", params={"pageNum": 1, "pageSize": 10})
    assert r.status_code == 200
    assert r.json()["total"] == 2
    assert r.json()["rows"][0]["userName"] == "admin"


def test_user_list_without_token():
    """测试调用获取用户list接口，不传token是否可以查询"""
    res = requests.get(BASE_URL + "/system/user/list")
    assert res.status_code == 200, '调用接口失败'
    assert res.json()['code'] == 401


def test_user_list_with_wrong_token():
    """用错误的token去查询userlist"""
    res = ApiClient()
    res.login()
    res.token = '132132465496847'
    res = res.get("/system/user/list", params={"pageNum": 1, "pageSize": 10})
    assert res.status_code == 200, '调用接口失败'
    assert res.json()['code'] == 401


def test_user_detail_success(login):
    """验证带token能查到单个用户详情"""
    res = login.get("/system/user/1")
    assert res.status_code == 200, 'http状态码非200'
    assert res.json()['code'] == 200, '后端code非200'
    assert res.json()['data']['userId'] == 1, 'id不是1'
    assert res.json()['data']['userName'] == 'admin', '用户名不是admin'


def test_user_detail_id_type_error(login):
    """userId 传字符串 abc，验证接口的类型校验"""
    r = login.get("/system/user/abc")
    assert r.status_code == 200
    assert r.json()["code"] == 500


@pytest.mark.parametrize("page_num, page_size, expect_first_id", [
    (1, 1, 1),
    (2, 1, 2),
    (0, 2, 1),
    (1, 1000, 1),
])
def test_user_list_page_upper(login, page_num, page_size, expect_first_id):
    """
    测 4 种情况，预期如下：
        传 pageNum=1, pageSize=1 → 返回 1 条，第一条 userId=1
        传 pageNum=2, pageSize=1 → 返回 1 条，第一条 userId=2
        传 pageNum=0, pageSize=2 → 返回 2 条，第一条 userId=1
        传 pageNum=1, pageSize=1000 → 返回 2 条，第一条 userId=1
        code 和 status_code 都是 200。
    """
    res = login.get("/system/user/list", params={"pageNum": page_num, "pageSize": page_size})
    assert res.status_code == 200, '接口掉用失败'
    assert res.json()['code'] == 200
    assert res.json()['rows'][0]['userId'] == expect_first_id


"""
查一个不存在的用户：id=99999
接口：/system/user/99999
要求：
    1. 先别跑。先写下来你的预期：你觉得这个接口应该返回什么？code 是多少？msg 大概是什么？data 是什么？
        应该返回空，code 200，msg success，data是空字符串 
    2. 按你的预期把断言写进用例（函数名自己起，login.get("/system/user/99999")）。
        assert res.json()['code'] == 200
        assert res.json()['msg'] == '操作成功'
        assert res.json()['data'] == {}
    3. 跑，然后告诉我两样东西：你的预期是什么，实际返回是什么。
"""


@pytest.mark.parametrize("user_id", ['99999'], )
def test_find_unreal_user(login, user_id):
    res = login.get("/system/user/99999")
    assert res.json()[
               'code'] == 200, f"code异常：{res.json()['code']}，msg：{res.json()['msg']}，data：{res.json().get('data', '无此字段')}"
    assert res.json()['msg'] == '操作成功'
    assert res.json()['data'] == {}


def test_user_detail_no_permission():
    """ 越权：普通账号 ry 的 token 查管理员详情，系统应该拒绝 """
    ry = ApiClient()
    ry.login(username="ry", password="admin123")

    r = ry.get("/system/user/1")
    assert r.status_code == 200
    assert r.json()["code"] == 403
    # 应该是报错403的，但是报错500，这是缺陷


def test_user_two_detail(login):
    """ 接口查第二个用户详情 """
    ry = login.get("/system/user/2")
    assert ry.json()['code'] == 200
    assert ry.status_code == 200
    assert ry.json()['data']['userId'] == 2
    # pass


def test_user_list_page_size_zero(login):
    """ 测试用户list接口的pageSize传0 """
    res = login.get("/system/user/list", params={"pageSize": 0, "pageNum": 1})
    # 请求成功
    assert res.status_code == 200
    # 接口访问正常
    assert res.json()['code'] == 200
    assert res.json()['rows'] == [], '错误，size为0时不应返回数据'
    # pass

def test_user_list_page_size_none(login):
    """ 测试用户list借口的pagesize传非数字 """
    res = login.get("/system/user/list", params={"pageSize": "非数字", "pageNum": 1})
    assert res.status_code == 200
    assert res.json()['code'] == 200
    assert len(res.json()['rows']) == 400, "pageSize 传非数字应返回参数错误"  # (期望返回0条，真实结果返回两条)
    # 其实pagesize传非数字就不该能查到，不报错是优化了是对的，但是返回应该是提示只能传数字