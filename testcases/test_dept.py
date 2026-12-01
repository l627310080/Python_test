"""部门管理模块接口自动化测试用例集。

严格依据 `doc/测试用例-部门管理.xlsx` 中标记为「执行方式 = 自动化」
的全部 49 条用例编写（覆盖 TC-DEPT-001 至 TC-DEPT-073 中全部自动化条目）。

设计原则：
- 公共断言分层：HTTP 200、业务码、401/403 及防 Java 泄露统一收口至
  ``common.assertions``，各用例专注业务字段与落库一致性校验。
- 零污染防线：所有写库/改状态/改排序用例均通过 dept_cleaner 或 try...finally，
  保证无论 PASS 还是 FAIL，测试结束后数据库 sys_dept 均无损还原至 10 条基线。
- 真实缺陷留红：预期结果严格按业务规范编写，绝不迎合后端 500 瑕疵写假绿断言。
"""

from uuid import uuid4

import pytest
import requests

from common.assertions import (
    assert_auth_failed,
    assert_forbidden,
    assert_ok,
    assert_rejected,
    parse_json_ok,
)
from common.config import BASE_URL, REQUEST_TIMEOUT

# -------------------- 部门接口路径常量 --------------------
# 部门增删改查根接口（GET /{id} 查详情、POST 新增、PUT 修改、DELETE /{id} 删除）
DEPT_BASE_PATH = "/system/dept"
# 部门列表查询接口（支持 deptName / parentId / status 过滤）
DEPT_LIST_PATH = "/system/dept/list"
# 排除指定部门及其全部子孙节点的查询接口（编辑上级部门下拉框数据源）
DEPT_EXCLUDE_PATH = "/system/dept/list/exclude"
# 部门批量/单条排序修改接口（PUT，JSON Body 传 deptIds 与 orderNums）
DEPT_SORT_PATH = "/system/dept/updateSort"

# -------------------- 基线数据与校验常量 --------------------
# 数据库纯净基线下的全部 10 个有效部门 ID 集合（100 若依科技 ~ 109 财务部门）
BASELINE_ALL_IDS = {100, 101, 102, 103, 104, 105, 106, 107, 108, 109}
# 普通角色 ry 配置的数据权限部门 ID 集合（仅允许访问 100/101/105）
RY_SCOPE_IDS = {100, 101, 105}
# 基线中部门名称包含「部门」二字的全部 7 个部门 ID 集合（103-109）
DEPT_NAME_CONTAINS_KEYWORD_IDS = {103, 104, 105, 106, 107, 108, 109}
# 深圳总公司（101）下属的 5 个直接子部门 ID 集合（103-107）
DEPT_101_CHILD_IDS = {103, 104, 105, 106, 107}


def _unique_suffix():
    """生成 6 位随机十六进制短后缀，拼接到测试部门名末尾防连续重跑撞名。

    Returns:
        str: 长度固定为 6 的随机小写十六进制字符串（例如 'a1b2c3'）。
    """
    return uuid4().hex[:6]


def _get_dept_detail(admin_client, dept_id, case_id):
    """工具类：以管理员身份反查指定部门详情并确认返回结构合法。

    Args:
        admin_client: 已登录超级管理员角色的 ApiClient 实例。
        dept_id: 目标部门主键 ID（整型）。
        case_id: 当前用例编号字符串，用于定位失败日志来源。

    Returns:
        dict: 响应体中的 data 字典（包含 deptId、parentId、deptName、orderNum 等）。
    """
    resp = admin_client.get(f"{DEPT_BASE_PATH}/{dept_id}")
    body = assert_ok(resp, case_id)
    detail = body.get("data")
    assert isinstance(detail, dict), (
        f"{case_id} 部门 {dept_id} 详情 data 异常：{detail}"
    )
    return detail


def _build_put_payload_from_detail(detail, **overrides):
    """工具类：基于查询到的部门原详情构造完整的 PUT 修改请求体。

    若依修改接口要求必传 deptId、parentId、deptName、orderNum 等字段，
    通过本方法先保留全部原值，再按 overrides 精准覆盖待测字段，避免误触其他校验。

    Args:
        detail: 从 _get_dept_detail 获取的原部门详情字典。
        **overrides: 需要覆盖修改的字段键值对（例如 status='1' 或 parentId=104）。

    Returns:
        dict: 可直接作为 json 参数提交给 PUT /system/dept 的完整请求体。
    """
    payload = {
        "deptId": detail["deptId"],  # 部门主键 ID（修改必填）
        "parentId": detail["parentId"],  # 上级部门 ID（修改必填）
        "deptName": detail["deptName"],  # 部门名称（必填且 <=30 字符）
        "orderNum": detail["orderNum"],  # 显示顺序（必填，后端 @NotNull）
        "leader": detail.get("leader"),  # 负责人姓名（可选，<=20 字符）
        "phone": detail.get("phone"),  # 联系电话（可选，<=11 字符）
        "email": detail.get("email"),  # 电子邮箱（可选，<=50 字符且符合邮箱格式）
        "status": detail["status"],  # 部门状态：'0' 正常，'1' 停用
    }
    payload.update(overrides)
    return payload


# =====================================================================
# 模块一：部门列表查询与认证鉴权（8 条）
# 覆盖：TC-DEPT-001, 002, 003, 057, 058, 059, 060, 061
# =====================================================================


def test_dept_list_admin(admin_client):
    """TC-DEPT-001：验证管理员查询部门列表返回全部 10 条基线部门（100-109）。

    Args:
        admin_client: conftest.py 注入的超级管理员 session 级 ApiClient 夹具。
    """
    resp = admin_client.get(DEPT_LIST_PATH)
    body = assert_ok(resp, "TC-DEPT-001")

    rows = body.get("data") or []
    # 提取全部返回部门的主键 ID 集合，与基线全集精确比对
    actual_ids = {item["deptId"] for item in rows}
    assert len(rows) == len(BASELINE_ALL_IDS), (
        f"TC-DEPT-001 期望返回 {len(BASELINE_ALL_IDS)} 条基线部门，"
        f"实际 {len(rows)} 条：{sorted(actual_ids)}"
    )
    assert actual_ids == BASELINE_ALL_IDS, (
        f"TC-DEPT-001 部门 ID 集合不符，期望 {sorted(BASELINE_ALL_IDS)}，"
        f"实际 {sorted(actual_ids)}"
    )


def test_dept_list_ry_data_scope(ry_client):
    """TC-DEPT-002：验证普通账号 ry 查询部门列表仅返回权限内的 3 个部门（100/101/105）。

    Args:
        ry_client: conftest.py 注入的普通角色（ry）session 级 ApiClient 夹具。
    """
    resp = ry_client.get(DEPT_LIST_PATH)
    body = assert_ok(resp, "TC-DEPT-002")

    rows = body.get("data") or []
    actual_ids = {item["deptId"] for item in rows}
    assert len(rows) == len(RY_SCOPE_IDS), (
        f"TC-DEPT-002 ry 期望返回 {len(RY_SCOPE_IDS)} 条权限内部门，"
        f"实际 {len(rows)} 条：{sorted(actual_ids)}"
    )
    assert actual_ids == RY_SCOPE_IDS, (
        f"TC-DEPT-002 ry 数据权限越界或缺失，期望 {sorted(RY_SCOPE_IDS)}，"
        f"实际 {sorted(actual_ids)}"
    )


# 参数化测试认证拦截：
# 参数1：形参名（case_id 用例编号，headers 自定义请求头字典或 None）；
# 参数2：数据列表（无 Token 与伪造错误 Token 两组）；
# ids：指定报告中每条子用例的可读标识名。
@pytest.mark.parametrize(
    "case_id, headers",
    [
        ("TC-DEPT-003", None),  # 不传 Authorization 头，测未登录拦截
        ("TC-DEPT-057", {"Authorization": "Bearer abc123"}),  # 传错误 Token 拦截
    ],
    ids=["TC-DEPT-003", "TC-DEPT-057"],
)
def test_dept_list_auth_rejected(case_id, headers):
    """TC-DEPT-003 / TC-DEPT-057：未携带或携带错误 Token 访问部门列表应返回 401。

    Args:
        case_id: 用例编号字符串（来自 parametrize 注入）。
        headers: 自定义 HTTP 请求头字典，为 None 时表示完全不携带 Token。
    """
    # 直接使用 requests.get 绕过 ApiClient 的自动加 Token 机制
    resp = requests.get(
        f"{BASE_URL}{DEPT_LIST_PATH}",  # 拼接完整列表接口 URL
        headers=headers,  # 传入空头或伪造 Token 头
        timeout=REQUEST_TIMEOUT,  # 超时秒数限制
    )
    assert_auth_failed(resp, case_id)


def test_dept_list_filter_by_name(admin_client):
    """TC-DEPT-058：按部门名称关键字「部门」模糊查询，校验每条均命中关键字。

    Args:
        admin_client: conftest.py 注入的超级管理员 ApiClient 夹具。
    """
    resp = admin_client.get(
        DEPT_LIST_PATH,
        params={"deptName": "部门"},  # 部门名称模糊查询关键字
    )
    body = assert_ok(resp, "TC-DEPT-058")

    rows = body.get("data") or []
    actual_ids = {item["deptId"] for item in rows}
    assert rows, "TC-DEPT-058 按「部门」模糊查询结果不应为空"
    assert all("部门" in item.get("deptName", "") for item in rows), (
        f"TC-DEPT-058 返回结果存在不含「部门」的记录：{rows}"
    )
    assert actual_ids == DEPT_NAME_CONTAINS_KEYWORD_IDS, (
        f"TC-DEPT-058 模糊匹配 ID 不符，"
        f"期望 {sorted(DEPT_NAME_CONTAINS_KEYWORD_IDS)}，实际 {sorted(actual_ids)}"
    )


def test_dept_list_filter_by_parent(admin_client):
    """TC-DEPT-059：按上级部门 parentId=101 过滤，仅返回 101 的直接子部门（103-107）。

    Args:
        admin_client: conftest.py 注入的超级管理员 ApiClient 夹具。
    """
    resp = admin_client.get(
        DEPT_LIST_PATH,
        params={"parentId": 101},  # 指定过滤父部门 ID 为 101（深圳总公司）
    )
    body = assert_ok(resp, "TC-DEPT-059")

    rows = body.get("data") or []
    actual_ids = {item["deptId"] for item in rows}
    assert all(item.get("parentId") == 101 for item in rows), (
        f"TC-DEPT-059 存在 parentId 非 101 的记录：{rows}"
    )
    assert actual_ids == DEPT_101_CHILD_IDS, (
        f"TC-DEPT-059 直接子部门不符，期望 {sorted(DEPT_101_CHILD_IDS)}，"
        f"实际 {sorted(actual_ids)}"
    )


def test_dept_list_filter_by_status_disabled(admin_client):
    """TC-DEPT-060：临时停用叶子部门 108 后按 status=1 过滤查询，测后在 finally 强制还原。

    Args:
        admin_client: conftest.py 注入的超级管理员 ApiClient 夹具。
    """
    # 先查 108 原始信息并确认初始状态为正常（'0'）
    orig_108 = _get_dept_detail(admin_client, 108, "TC-DEPT-060")
    assert orig_108.get("status") == "0", (
        f"TC-DEPT-060 前置状态异常：108 当前 status={orig_108.get('status')}"
    )
    # 分别构造停用（status='1'）与还原（status='0'）两份完整修改请求体
    disable_payload = _build_put_payload_from_detail(orig_108, status="1")
    restore_payload = _build_put_payload_from_detail(orig_108, status="0")

    try:
        # 步骤1：将叶子部门 108 状态改为停用
        put_resp = admin_client.put(DEPT_BASE_PATH, json=disable_payload)
        assert_ok(put_resp, "TC-DEPT-060")

        # 步骤2：按 status='1'（停用）条件查询部门列表
        list_resp = admin_client.get(
            DEPT_LIST_PATH,
            params={"status": "1"},  # 部门状态过滤条件：1 表示停用
        )
        list_body = assert_ok(list_resp, "TC-DEPT-060")
        rows = list_body.get("data") or []
        actual_ids = {item["deptId"] for item in rows}
        assert actual_ids == {108}, (
            f"TC-DEPT-060 停用部门过滤结果期望仅含 {{108}}，实际 {sorted(actual_ids)}"
        )
        assert all(item.get("status") == "1" for item in rows), (
            f"TC-DEPT-060 返回了非停用状态部门：{rows}"
        )
    finally:
        # 无论前面断言是否通过，都必须将 108 还原为正常状态，防止污染后续用例
        restore_resp = admin_client.put(DEPT_BASE_PATH, json=restore_payload)
        assert_ok(restore_resp, "TC-DEPT-060-还原")
        restored_108 = _get_dept_detail(admin_client, 108, "TC-DEPT-060-还原")
        assert restored_108.get("status") == "0", (
            f"TC-DEPT-060 还原后 108.status 仍非 0：{restored_108.get('status')}"
        )


def test_dept_list_filter_by_parent_and_name(admin_client):
    """TC-DEPT-061：验证 parentId=101 与 deptName=部门 双条件组合过滤取交集。

    Args:
        admin_client: conftest.py 注入的超级管理员 ApiClient 夹具。
    """
    resp = admin_client.get(
        DEPT_LIST_PATH,
        params={
            "parentId": 101,  # 过滤条件1：上级部门为 101
            "deptName": "部门",  # 过滤条件2：部门名称包含「部门」
        },
    )
    body = assert_ok(resp, "TC-DEPT-061")

    rows = body.get("data") or []
    actual_ids = {item["deptId"] for item in rows}
    assert rows, "TC-DEPT-061 组合查询结果不应为空"
    assert all(item.get("parentId") == 101 for item in rows), (
        f"TC-DEPT-061 存在 parentId 非 101 的记录：{rows}"
    )
    assert all("部门" in item.get("deptName", "") for item in rows), (
        f"TC-DEPT-061 存在 deptName 不含「部门」的记录：{rows}"
    )
    assert actual_ids == DEPT_101_CHILD_IDS, (
        f"TC-DEPT-061 组合查询 ID 不符，期望 {sorted(DEPT_101_CHILD_IDS)}，"
        f"实际 {sorted(actual_ids)}"
    )


# =====================================================================
# 模块二：部门详情查询（3 条）
# 覆盖：TC-DEPT-004, 005, 006
# =====================================================================


def test_dept_detail_success(admin_client):
    """TC-DEPT-004：验证查询存在部门 105 的详情返回全部核心字段且与基线一致。

    Args:
        admin_client: conftest.py 注入的超级管理员 ApiClient 夹具。
    """
    detail = _get_dept_detail(admin_client, 105, "TC-DEPT-004")

    assert detail.get("deptId") == 105, (
        f"TC-DEPT-004 期望 deptId=105，实际 {detail.get('deptId')}"
    )
    assert detail.get("deptName") == "测试部门", (
        f"TC-DEPT-004 期望 deptName=测试部门，实际 {detail.get('deptName')}"
    )
    assert detail.get("parentId") == 101, (
        f"TC-DEPT-004 期望 parentId=101，实际 {detail.get('parentId')}"
    )
    assert detail.get("ancestors") == "0,100,101", (
        f"TC-DEPT-004 期望 ancestors=0,100,101，实际 {detail.get('ancestors')}"
    )
    assert detail.get("parentName") == "深圳总公司", (
        f"TC-DEPT-004 期望 parentName=深圳总公司，实际 {detail.get('parentName')}"
    )
    assert detail.get("orderNum") == 3, (
        f"TC-DEPT-004 期望 orderNum=3，实际 {detail.get('orderNum')}"
    )


def test_dept_detail_not_found(admin_client):
    """TC-DEPT-005：验证查询不存在部门 99999 时不报 500 异常也不返回脏数据。

    Args:
        admin_client: conftest.py 注入的超级管理员 ApiClient 夹具。
    """
    resp = admin_client.get(f"{DEPT_BASE_PATH}/99999")
    body = parse_json_ok(resp, "TC-DEPT-005")

    assert body.get("code") in (200, 404), (
        f"TC-DEPT-005 期望 code 为 200 或 404（不得报 500），"
        f"实际 code={body.get('code')}，msg={body.get('msg')}"
    )
    assert not body.get("data"), (
        f"TC-DEPT-005 不存在的部门不得返回 data，实际 data={body.get('data')}"
    )


def test_dept_detail_invalid_id_type(admin_client):
    """TC-DEPT-006：部门 ID 传非数字 abc 应拒绝且不得泄露 Java 内部类名。

    注意：对应真实缺陷，预期当前版本为红（后端返回 code=500 且 msg 泄露 java.lang.Long）。

    Args:
        admin_client: conftest.py 注入的超级管理员 ApiClient 夹具。
    """
    resp = admin_client.get(f"{DEPT_BASE_PATH}/abc")
    body = assert_rejected(
        resp,
        "TC-DEPT-006",
        expect_msg=("类型", "参数"),
        forbid_java_leak=True,
    )
    assert body.get("code") == 400, (
        f"TC-DEPT-006 缺陷：参数类型错误规范上应返回 400，"
        f"实际 code={body.get('code')}"
    )


# =====================================================================
# 模块三：新增部门（16 条）
# 覆盖：TC-DEPT-007, 010, 013, 014, 015, 016, 018, 019, 020, 021, 022,
#       023, 024, 071, 072, 073
# =====================================================================


def test_dept_add_success_and_ancestors(admin_client, dept_cleaner):
    """TC-DEPT-007：正常在 101 下新增子部门，核验 ancestors 自动拼接与逻辑删除生效。

    Args:
        admin_client: conftest.py 注入的超级管理员 ApiClient 夹具。
        dept_cleaner: conftest.py 注入的 DeptCleaner 清理器夹具（用于反查与兜底清理）。
    """
    dept_name = f"自动化测试_007_{_unique_suffix()}"
    # 发送新增请求前预登记名称，防中途失败漏清理
    dept_cleaner.track(dept_name, parent_id=101)
    payload = {
        "parentId": 101,  # 上级部门 ID（深圳总公司）
        "deptName": dept_name,  # 唯一部门名称
        "orderNum": 9,  # 显示排序号
        "leader": "测试",  # 负责人
        "phone": "13800138000",  # 11 位联系电话
        "email": "auto@test.com",  # 合法格式邮箱
        "status": "0",  # 状态：0 正常
    }

    resp = admin_client.post(DEPT_BASE_PATH, json=payload)
    assert_ok(resp, "TC-DEPT-007")

    # 新增接口不返回 deptId，通过列表接口按精确名称与父级反查主键
    dept_id = dept_cleaner.find_id(dept_name, parent_id=101)
    assert dept_id is not None, (
        f"TC-DEPT-007 新增后在列表反查不到部门 '{dept_name}'"
    )
    detail = _get_dept_detail(admin_client, dept_id, "TC-DEPT-007")
    assert detail.get("parentId") == 101, (
        f"TC-DEPT-007 parentId 不符：{detail.get('parentId')}"
    )
    assert detail.get("ancestors") == "0,100,101", (
        f"TC-DEPT-007 ancestors 期望 0,100,101，实际 {detail.get('ancestors')}"
    )
    assert detail.get("status") == "0", (
        f"TC-DEPT-007 status 期望 0，实际 {detail.get('status')}"
    )

    # 显式验证删除流程并确认列表接口不再返回已逻辑删除的部门
    del_resp = admin_client.delete(f"{DEPT_BASE_PATH}/{dept_id}")
    assert_ok(del_resp, "TC-DEPT-007-清理")
    # 已自行删除成功，移出清理队列避免重复删
    dept_cleaner.untrack(dept_id)
    assert dept_cleaner.find_id(dept_name, parent_id=101) is None, (
        f"TC-DEPT-007 删除后列表仍可查到已删部门 {dept_id}"
    )


# 参数化测试新增接口的 5 个合法上/下边界值：
# case_id：用例编号；field_name：待验证字段名；
# field_value：边界内合法值；fixed_dept_name：是否固定部门名（测 30 字名称边界时须固定）。
@pytest.mark.parametrize(
    "case_id, field_name, field_value, fixed_dept_name",
    [
        ("TC-DEPT-013", "deptName", "测" * 30, "测" * 30),  # 部门名称恰好 30 字上边界
        (
            "TC-DEPT-071",
            "leader",
            "一二三四五六七八九十一二三四五六七八九十",
            None,
        ),  # 负责人恰好 20 字上边界
        ("TC-DEPT-072", "phone", "13800138000", None),  # 联系电话恰好 11 位上边界
        (
            "TC-DEPT-073",
            "email",
            f"{'a' * 41}@test.com",
            None,
        ),  # 邮箱恰好 50 字符上边界
        ("TC-DEPT-023", "orderNum", 0, None),  # 显示顺序 0 下边界合法值
    ],
    ids=[
        "TC-DEPT-013",
        "TC-DEPT-071",
        "TC-DEPT-072",
        "TC-DEPT-073",
        "TC-DEPT-023",
    ],
)
def test_dept_add_boundary_allowed(
    admin_client,
    dept_cleaner,
    case_id,
    field_name,
    field_value,
    fixed_dept_name,
):
    """TC-DEPT-013 / 071 / 072 / 073 / 023：新增接口合法边界值应全部落库成功且无截断。

    Args:
        admin_client: conftest.py 注入的超级管理员 ApiClient 夹具。
        dept_cleaner: conftest.py 注入的 DeptCleaner 清理器夹具。
        case_id: 用例编号字符串（来自 parametrize 注入）。
        field_name: 本次被测的 JSON 字段名（如 deptName / leader / phone / email / orderNum）。
        field_value: 传入该字段的合法边界值。
        fixed_dept_name: 测部门名称边界时传入的固定 30 字名称，其余场景传 None 自动生成唯一名。
    """
    dept_name = fixed_dept_name or f"边界测试_{case_id[-3:]}_{_unique_suffix()}"
    payload = {
        "parentId": 101,  # 上级部门 ID
        "deptName": dept_name,  # 部门名称
        "orderNum": 9,  # 默认显示顺序（测 023 时会被 field_value=0 覆盖）
        "status": "0",  # 状态：正常
    }
    # 将当前待测字段写入边界值，验证落库无截断
    payload[field_name] = field_value
    dept_cleaner.track(dept_name, parent_id=101)

    resp = admin_client.post(DEPT_BASE_PATH, json=payload)
    assert_ok(resp, case_id)

    dept_id = dept_cleaner.find_id(dept_name, parent_id=101)
    assert dept_id is not None, (
        f"{case_id} 新增成功后列表反查不到 '{dept_name}'"
    )
    detail = _get_dept_detail(admin_client, dept_id, case_id)
    assert detail.get(field_name) == field_value, (
        f"{case_id} 字段 {field_name} 落库值被截断或篡改，期望 {field_value!r}，"
        f"实际 {detail.get(field_name)!r}"
    )


# 参数化测试新增接口的 7 个非法输入/超长/缺必填校验场景：
# case_id：用例编号；override_payload：要覆盖注入的非法字段字典；
# omit_order_num：是否刻意省略 orderNum 字段；expect_msg：期望后端返回的提示关键字。
@pytest.mark.parametrize(
    "case_id, override_payload, omit_order_num, expect_msg",
    [
        ("TC-DEPT-010", {"deptName": ""}, False, "部门名称不能为空"),  # 名称空串
        (
            "TC-DEPT-014",
            {"deptName": "测" * 31},
            False,
            "部门名称长度不能超过30个字符",
        ),  # 名称 31 字超限
        ("TC-DEPT-018", {"email": "notanemail"}, False, "邮箱格式不正确"),  # 非法邮箱
        (
            "TC-DEPT-019",
            {"email": f"{'a' * 42}@test.com"},
            False,
            "邮箱长度不能超过50个字符",
        ),  # 邮箱 51 字符超限
        (
            "TC-DEPT-020",
            {"leader": "一二三四五六七八九十一二三四五六七八九十一"},
            False,
            "负责人长度不能超过20个字符",
        ),  # 负责人 21 字超限
        (
            "TC-DEPT-021",
            {"phone": "138001380001"},
            False,
            "联系电话长度不能超过11个字符",
        ),  # 电话 12 位超限
        ("TC-DEPT-022", {}, True, "显示顺序不能为空"),  # 缺失必填字段 orderNum
    ],
    ids=[
        "TC-DEPT-010",
        "TC-DEPT-014",
        "TC-DEPT-018",
        "TC-DEPT-019",
        "TC-DEPT-020",
        "TC-DEPT-021",
        "TC-DEPT-022",
    ],
)
def test_dept_add_validation_rejected(
    admin_client,
    dept_cleaner,
    case_id,
    override_payload,
    omit_order_num,
    expect_msg,
):
    """TC-DEPT-010 / 014 / 018 / 019 / 020 / 021 / 022：新增接口异常与超长入参应被拒绝。

    Args:
        admin_client: conftest.py 注入的超级管理员 ApiClient 夹具。
        dept_cleaner: conftest.py 注入的 DeptCleaner 清理器夹具（防校验失效产生脏数据）。
        case_id: 用例编号字符串（来自 parametrize 注入）。
        override_payload: 覆盖到请求体中的非法字段键值对。
        omit_order_num: 布尔值，为 True 时不传 orderNum 以测 @NotNull 拦截。
        expect_msg: 期望响应 msg 中必须包含的中文提示片段。
    """
    payload = {
        "parentId": 101,  # 上级部门 ID
        "deptName": f"异常校验_{case_id[-3:]}_{_unique_suffix()}",  # 默认合法唯一名
        "status": "0",  # 状态：正常
    }
    if not omit_order_num:
        # 非缺参用例默认补齐必填显示顺序
        payload["orderNum"] = 1
    # 注入待测非法字段值，覆盖默认合法值
    payload.update(override_payload)

    # 非空部门名称提前纳入防污染追踪，避免后端意外放行落库产生脏数据
    if payload.get("deptName"):
        dept_cleaner.track(payload["deptName"], parent_id=101)

    resp = admin_client.post(DEPT_BASE_PATH, json=payload)
    assert_rejected(resp, case_id, expect_msg=expect_msg)


def test_dept_add_duplicate_name_same_parent(admin_client):
    """TC-DEPT-015：同父级（101）下新增已存在的「研发部门」应被重名校验拒绝。

    Args:
        admin_client: conftest.py 注入的超级管理员 ApiClient 夹具。
    """
    payload = {
        "parentId": 101,  # 101 下基线已存在 103「研发部门」
        "deptName": "研发部门",  # 刻意传同名触发同级判重
        "orderNum": 1,  # 显示顺序
        "status": "0",  # 状态：正常
    }
    resp = admin_client.post(DEPT_BASE_PATH, json=payload)
    assert_rejected(resp, "TC-DEPT-015", expect_msg="部门名称已存在")

    # 二次反查确认 101 下仍仅有原 103 一条「研发部门」
    list_resp = admin_client.get(
        DEPT_LIST_PATH,
        params={
            "parentId": 101,  # 按上级部门 101 过滤
            "deptName": "研发部门",  # 按重名目标部门名称过滤
        },
    )
    rows = assert_ok(list_resp, "TC-DEPT-015").get("data") or []
    exact_rows = [r for r in rows if r.get("deptName") == "研发部门"]
    assert len(exact_rows) == 1, (
        f"TC-DEPT-015 101 下同名部门应仍仅有 1 条，实际 {len(exact_rows)} 条：{exact_rows}"
    )
    assert exact_rows[0]["deptId"] == 103, (
        f"TC-DEPT-015 101 下同名部门应仍为 103，实际 {exact_rows[0]['deptId']}"
    )


def test_dept_add_duplicate_name_different_parent(admin_client, dept_cleaner):
    """TC-DEPT-016：不同父级（102）下允许新增与 101 下同名的「研发部门」。

    Args:
        admin_client: conftest.py 注入的超级管理员 ApiClient 夹具。
        dept_cleaner: conftest.py 注入的 DeptCleaner 清理器夹具（测后自动删除）。
    """
    dept_cleaner.track("研发部门", parent_id=102)
    payload = {
        "parentId": 102,  # 换到长沙分公司（102）下，验证判重范围仅限同级
        "deptName": "研发部门",  # 与 101 下的 103 同名但不同父级
        "orderNum": 1,  # 显示顺序
        "status": "0",  # 状态：正常
    }
    resp = admin_client.post(DEPT_BASE_PATH, json=payload)
    assert_ok(resp, "TC-DEPT-016")

    created_id = dept_cleaner.find_id("研发部门", parent_id=102)
    assert created_id is not None, (
        "TC-DEPT-016 102 下未查到新增部门「研发部门」"
    )
    assert created_id != 103, (
        f"TC-DEPT-016 新增部门 ID 误匹配到 101 下的 103：{created_id}"
    )


def test_dept_add_negative_order_num_rejected(admin_client, dept_cleaner):
    """TC-DEPT-024：显示顺序传负数 -1 应被校验拒绝。

    注意：对应真实缺陷，预期当前版本为红（后端未校验负数下限，code=200 直接落库）。

    Args:
        admin_client: conftest.py 注入的超级管理员 ApiClient 夹具。
        dept_cleaner: conftest.py 注入的 DeptCleaner 清理器夹具（防负数落库污染环境）。
    """
    dept_name = f"排序负数_024_{_unique_suffix()}"
    dept_cleaner.track(dept_name, parent_id=101)
    payload = {
        "parentId": 101,  # 上级部门 ID
        "deptName": dept_name,  # 唯一部门名称
        "orderNum": -1,  # 负数排序号（非法下越界值）
        "status": "0",  # 状态：正常
    }

    resp = admin_client.post(DEPT_BASE_PATH, json=payload)
    assert_rejected(
        resp,
        "TC-DEPT-024",
        expect_msg=("非负", "不能小于", "显示顺序"),
    )


# =====================================================================
# 模块四：修改部门（9 条）
# 覆盖：TC-DEPT-026, 027, 028, 030, 033, 062, 063, 064, 065
# =====================================================================


def test_dept_update_name_success(admin_client, dept_cleaner):
    """TC-DEPT-026：正常修改自建测试部门名称并核验修改落库。

    Args:
        admin_client: conftest.py 注入的超级管理员 ApiClient 夹具。
        dept_cleaner: conftest.py 注入的 DeptCleaner 清理器夹具（自带造数与清理）。
    """
    suffix = _unique_suffix()
    orig_name = f"原名_026_{suffix}"
    new_name = f"改名后_026_{suffix}"
    # 前置自建临时部门并自动纳入清理队列
    dept_id = dept_cleaner.create(orig_name, parent_id=101, order_num=1)
    # 改名后名称变更，同步登记新名称与 ID 双重兜底
    dept_cleaner.track(new_name, parent_id=101, dept_id=dept_id)

    payload = {
        "deptId": dept_id,  # 待修改部门主键 ID
        "deptName": new_name,  # 修改后的新部门名
        "parentId": 101,  # 保持上级部门 101 不变
        "orderNum": 1,  # 显示顺序
        "status": "0",  # 状态：正常
    }
    resp = admin_client.put(DEPT_BASE_PATH, json=payload)
    assert_ok(resp, "TC-DEPT-026")

    detail = _get_dept_detail(admin_client, dept_id, "TC-DEPT-026")
    assert detail.get("deptName") == new_name, (
        f"TC-DEPT-026 改名未生效，期望 {new_name}，实际 {detail.get('deptName')}"
    )


def test_dept_update_duplicate_name_rejected(admin_client, dept_cleaner):
    """TC-DEPT-027：修改部门名称为同级已有名称「研发部门」应被拒绝且原名不变。

    Args:
        admin_client: conftest.py 注入的超级管理员 ApiClient 夹具。
        dept_cleaner: conftest.py 注入的 DeptCleaner 清理器夹具。
    """
    orig_name = f"A_027_{_unique_suffix()}"
    dept_id = dept_cleaner.create(orig_name, parent_id=101, order_num=9)

    payload = {
        "deptId": dept_id,  # 待修改部门主键 ID
        "deptName": "研发部门",  # 与同级 103 撞名
        "parentId": 101,  # 上级部门 ID
        "orderNum": 9,  # 显示顺序
        "status": "0",  # 状态：正常
    }
    resp = admin_client.put(DEPT_BASE_PATH, json=payload)
    assert_rejected(resp, "TC-DEPT-027", expect_msg="部门名称已存在")

    detail = _get_dept_detail(admin_client, dept_id, "TC-DEPT-027")
    assert detail.get("deptName") == orig_name, (
        f"TC-DEPT-027 失败后原名称不应被修改，实际 {detail.get('deptName')}"
    )


def test_dept_update_keep_own_name_success(admin_client, dept_cleaner):
    """TC-DEPT-028：保持部门原名称不变、仅修改负责人字段应允许提交成功（不误判重名）。

    Args:
        admin_client: conftest.py 注入的超级管理员 ApiClient 夹具。
        dept_cleaner: conftest.py 注入的 DeptCleaner 清理器夹具。
    """
    orig_name = f"A_028_{_unique_suffix()}"
    dept_id = dept_cleaner.create(orig_name, parent_id=101, order_num=9)

    payload = {
        "deptId": dept_id,  # 待修改部门主键 ID
        "deptName": orig_name,  # 保持自身原名称不变
        "leader": "新负责人",  # 仅修改负责人字段
        "parentId": 101,  # 上级部门 ID
        "orderNum": 9,  # 显示顺序
        "status": "0",  # 状态：正常
    }
    resp = admin_client.put(DEPT_BASE_PATH, json=payload)
    assert_ok(resp, "TC-DEPT-028")

    detail = _get_dept_detail(admin_client, dept_id, "TC-DEPT-028")
    assert detail.get("deptName") == orig_name, (
        f"TC-DEPT-028 部门名称不应变化，实际 {detail.get('deptName')}"
    )
    assert detail.get("leader") == "新负责人", (
        f"TC-DEPT-028 负责人更新未生效，实际 {detail.get('leader')}"
    )


def test_dept_update_parent_to_self_rejected(admin_client):
    """TC-DEPT-030：将部门 104 的上级部门改成自身（104）应被拒绝且关系不变。

    Args:
        admin_client: conftest.py 注入的超级管理员 ApiClient 夹具。
    """
    orig_104 = _get_dept_detail(admin_client, 104, "TC-DEPT-030")
    # 基于原详情仅把 parentId 覆盖为 104 自己
    bad_payload = _build_put_payload_from_detail(orig_104, parentId=104)

    resp = admin_client.put(DEPT_BASE_PATH, json=bad_payload)
    assert_rejected(resp, "TC-DEPT-030", expect_msg="上级部门不能是自己")

    after_104 = _get_dept_detail(admin_client, 104, "TC-DEPT-030")
    assert after_104.get("parentId") == 101, (
        f"TC-DEPT-030 104 的 parentId 不应变更，实际 {after_104.get('parentId')}"
    )


def test_dept_update_missing_dept_id(admin_client):
    """TC-DEPT-033：修改部门时不传 deptId 应明确提示部门 ID 不能为空。

    注意：对应真实缺陷，预期当前版本为红（后端返回 code=500 且 msg 仅为笼统的「操作失败」）。

    Args:
        admin_client: conftest.py 注入的超级管理员 ApiClient 夹具。
    """
    payload = {
        "deptName": "无id修改",  # 部门名称（刻意不传 deptId 主键）
        "parentId": 101,  # 上级部门 ID
        "orderNum": 1,  # 显示顺序
        "status": "0",  # 状态：正常
    }
    resp = admin_client.put(DEPT_BASE_PATH, json=payload)
    body = assert_rejected(resp, "TC-DEPT-033")
    msg = str(body.get("msg") or "")

    assert msg != "操作失败", (
        f"TC-DEPT-033 缺陷：修改缺 deptId 仅返回笼统提示 '{msg}'，未指出缺少部门ID"
    )
    assert "部门ID" in msg or "deptId" in msg, (
        f"TC-DEPT-033 缺陷：提示信息未明确指出缺少部门ID，实际 msg='{msg}'"
    )


# 参数化测试修改接口的 4 个字段校验场景（与新增接口对称）：
# case_id：用例编号；override_payload：覆盖的非法字段；
# omit_order_num：是否省略 orderNum；expect_msg：期望报错关键字。
@pytest.mark.parametrize(
    "case_id, override_payload, omit_order_num, expect_msg",
    [
        ("TC-DEPT-062", {"deptName": ""}, False, "部门名称不能为空"),  # 改名为空串
        (
            "TC-DEPT-063",
            {"deptName": "测" * 31},
            False,
            "部门名称长度不能超过30个字符",
        ),  # 改名超 30 字
        ("TC-DEPT-064", {}, True, "显示顺序不能为空"),  # 缺必填 orderNum
        ("TC-DEPT-065", {"email": "notanemail"}, False, "邮箱格式不正确"),  # 非法邮箱
    ],
    ids=["TC-DEPT-062", "TC-DEPT-063", "TC-DEPT-064", "TC-DEPT-065"],
)
def test_dept_update_validation_rejected(
    admin_client,
    dept_cleaner,
    case_id,
    override_payload,
    omit_order_num,
    expect_msg,
):
    """TC-DEPT-062 / 063 / 064 / 065：修改接口非法参数应被拒绝且原记录不被篡改。

    Args:
        admin_client: conftest.py 注入的超级管理员 ApiClient 夹具。
        dept_cleaner: conftest.py 注入的 DeptCleaner 清理器夹具。
        case_id: 用例编号字符串（来自 parametrize 注入）。
        override_payload: 覆盖到修改请求体中的非法字段键值对。
        omit_order_num: 布尔值，为 True 时不传 orderNum 字段。
        expect_msg: 期望响应 msg 中必须包含的中文提示片段。
    """
    orig_name = f"D_{case_id[-3:]}_{_unique_suffix()}"
    # 前置创建一个带合法邮箱的独立测试部门，防止影响基线
    dept_id = dept_cleaner.create(
        orig_name,
        parent_id=101,
        order_num=9,
        email="valid@test.com",
    )

    payload = {
        "deptId": dept_id,  # 待修改部门主键 ID
        "parentId": 101,  # 上级部门 ID
        "deptName": orig_name,  # 原部门名（若 override_payload 含 deptName 则会被覆盖）
        "status": "0",  # 状态：正常
    }
    if not omit_order_num:
        # 非缺参用例默认补齐必填显示顺序
        payload["orderNum"] = 9
    # 注入待测非法字段值，覆盖默认合法值
    payload.update(override_payload)

    resp = admin_client.put(DEPT_BASE_PATH, json=payload)
    assert_rejected(resp, case_id, expect_msg=expect_msg)

    # 反查确认校验失败后，数据库中原字段毫发无损
    after = _get_dept_detail(admin_client, dept_id, case_id)
    assert after.get("deptName") == orig_name, (
        f"{case_id} 校验失败后原 deptName 被篡改：{after.get('deptName')}"
    )
    assert after.get("orderNum") == 9, (
        f"{case_id} 校验失败后原 orderNum 被篡改：{after.get('orderNum')}"
    )
    assert after.get("email") == "valid@test.com", (
        f"{case_id} 校验失败后原 email 被篡改：{after.get('email')}"
    )


# =====================================================================
# 模块五：删除部门（3 条）
# 覆盖：TC-DEPT-041, 042, 046
# =====================================================================


# 参数化测试受保护部门禁止删除场景：
# case_id：用例编号；dept_id：受保护部门 ID；expect_msg：期望拦截提示语。
@pytest.mark.parametrize(
    "case_id, dept_id, expect_msg",
    [
        ("TC-DEPT-041", 101, "存在下级部门"),  # 101 下挂 103-107 五个子部门
        ("TC-DEPT-042", 103, "部门存在用户"),  # 103 下挂超级管理员 admin 用户
    ],
    ids=["TC-DEPT-041", "TC-DEPT-042"],
)
def test_dept_delete_blocked_by_relations(
    admin_client,
    case_id,
    dept_id,
    expect_msg,
):
    """TC-DEPT-041 / TC-DEPT-042：存在下级部门或存在用户的部门必须禁止删除。

    Args:
        admin_client: conftest.py 注入的超级管理员 ApiClient 夹具。
        case_id: 用例编号字符串（来自 parametrize 注入）。
        dept_id: 待尝试删除的受保护部门主键 ID。
        expect_msg: 期望响应 msg 包含的业务拒绝提示片段。
    """
    resp = admin_client.delete(f"{DEPT_BASE_PATH}/{dept_id}")
    assert_rejected(resp, case_id, expect_msg=expect_msg)

    still_exists = _get_dept_detail(admin_client, dept_id, case_id)
    assert still_exists.get("deptId") == dept_id, (
        f"{case_id} 部门 {dept_id} 应保持有效状态"
    )


def test_dept_delete_not_found(admin_client):
    """TC-DEPT-046：删除不存在部门 99999 应明确提示部门不存在。

    注意：对应真实缺陷，预期当前版本为红（后端返回 code=500 且 msg 仅为笼统的「操作失败」）。

    Args:
        admin_client: conftest.py 注入的超级管理员 ApiClient 夹具。
    """
    resp = admin_client.delete(f"{DEPT_BASE_PATH}/99999")
    body = assert_rejected(resp, "TC-DEPT-046")
    msg = str(body.get("msg") or "")

    assert msg != "操作失败", (
        f"TC-DEPT-046 缺陷：删除不存在部门仅返回笼统提示 '{msg}'，未提示部门不存在"
    )
    assert "不存在" in msg, (
        f"TC-DEPT-046 缺陷：提示信息未明确指出部门不存在，实际 msg='{msg}'"
    )


# =====================================================================
# 模块六：排除子节点接口（5 条）
# 覆盖：TC-DEPT-047, 048, 049, 050, 051
# =====================================================================


# 参数化测试排除自身及子孙节点接口（用于编辑弹窗的上级部门下拉过滤）：
# case_id：用例编号；role：调用角色（'admin' 或 'ry'）；
# exclude_id：路径中要排除的节点 ID；expected_ids：期望返回的剩余部门 ID 集合。
@pytest.mark.parametrize(
    "case_id, role, exclude_id, expected_ids",
    [
        ("TC-DEPT-047", "admin", 101, {100, 102, 108, 109}),  # 排 101 及 103-107
        (
            "TC-DEPT-048",
            "admin",
            108,
            {100, 101, 102, 103, 104, 105, 106, 107, 109},
        ),  # 叶子节点只排自己
        ("TC-DEPT-050", "admin", 100, set()),  # 排根节点 100，全部被排空返回空集
        ("TC-DEPT-051", "ry", 101, {100}),  # ry 权限(100/101/105) 叠加排 101 仅剩 100
    ],
    ids=["TC-DEPT-047", "TC-DEPT-048", "TC-DEPT-050", "TC-DEPT-051"],
)
def test_dept_exclude_valid(
    admin_client,
    ry_client,
    case_id,
    role,
    exclude_id,
    expected_ids,
):
    """TC-DEPT-047 / 048 / 050 / 051：验证排除自身及子孙节点与数据权限叠加过滤。

    Args:
        admin_client: conftest.py 注入的超级管理员 ApiClient 夹具。
        ry_client: conftest.py 注入的普通角色（ry）ApiClient 夹具。
        case_id: 用例编号字符串（来自 parametrize 注入）。
        role: 本次测试使用的角色标识（'admin' 或 'ry'）。
        exclude_id: 要排除的部门主键 ID。
        expected_ids: 期望最终返回结果的部门 ID 集合。
    """
    client = admin_client if role == "admin" else ry_client
    resp = client.get(f"{DEPT_EXCLUDE_PATH}/{exclude_id}")
    body = assert_ok(resp, case_id)

    rows = body.get("data") or []
    actual_ids = {item["deptId"] for item in rows}
    assert actual_ids == expected_ids, (
        f"{case_id} 排除 {exclude_id}（{role}）结果不符，"
        f"期望 {sorted(expected_ids)}，实际 {sorted(actual_ids)}"
    )


def test_dept_exclude_not_found(admin_client):
    """TC-DEPT-049：排除不存在部门 99999 应报错提示不存在或返回空列表，不得返回全量数据。

    注意：对应真实缺陷，预期当前版本为红（后端静默忽略不存在 ID 并返回全量 10 条部门）。

    Args:
        admin_client: conftest.py 注入的超级管理员 ApiClient 夹具。
    """
    resp = admin_client.get(f"{DEPT_EXCLUDE_PATH}/99999")
    body = parse_json_ok(resp, "TC-DEPT-049")
    code = body.get("code")
    msg = str(body.get("msg") or "")
    rows = body.get("data")

    # 满足「明确报错部门不存在」或「返回空数组」任一规范形态即可通过
    rejected_explicitly = code != 200 and "不存在" in msg
    returned_empty = code == 200 and rows == []
    assert rejected_explicitly or returned_empty, (
        f"TC-DEPT-049 缺陷：排除不存在部门 99999 不得返回全量数据，"
        f"实际 code={code}，返回条数={len(rows or [])}"
    )


# =====================================================================
# 模块七：数据权限与越权安全校验（5 条，全部对应真实缺陷）
# 覆盖：TC-DEPT-039, 054, 055, 056, 067
# =====================================================================


def test_dept_ry_query_out_of_scope_rejected(ry_client):
    """TC-DEPT-054：ry 越权查询权限外部门 106 详情应返回 403 且不泄露数据。

    注意：对应真实缺陷，预期当前版本为红（后端拦截成功但业务码返回 500 而非 403）。

    Args:
        ry_client: conftest.py 注入的普通角色（ry）ApiClient 夹具。
    """
    resp = ry_client.get(f"{DEPT_BASE_PATH}/106")
    assert_forbidden(resp, "TC-DEPT-054")


def test_dept_ry_update_out_of_scope_rejected(admin_client, ry_client):
    """TC-DEPT-055：ry 越权修改权限外部门 106 应返回 403 且数据不被篡改。

    注意：对应真实缺陷，预期当前版本为红（后端拦截成功但业务码返回 500 而非 403）。

    Args:
        admin_client: conftest.py 注入的超级管理员 ApiClient 夹具（用于前后查库核对与兜底还原）。
        ry_client: conftest.py 注入的普通角色（ry）ApiClient 夹具（用于发起越权请求）。
    """
    orig_106 = _get_dept_detail(admin_client, 106, "TC-DEPT-055")
    restore_payload = _build_put_payload_from_detail(orig_106)
    attack_payload = {
        "deptId": 106,  # 106（财务部门）不在 ry 的数据权限范围（100/101/105）内
        "deptName": "越权修改",  # 尝试篡改的部门名称
        "parentId": 102,  # 尝试篡改的上级部门
        "orderNum": 1,  # 尝试篡改的显示顺序
        "status": "0",  # 状态：正常
    }

    try:
        resp = ry_client.put(DEPT_BASE_PATH, json=attack_payload)
        after_106 = _get_dept_detail(admin_client, 106, "TC-DEPT-055")

        assert after_106.get("deptName") == orig_106.get("deptName"), (
            f"TC-DEPT-055 106 名称被越权篡改：{after_106.get('deptName')}"
        )
        assert after_106.get("parentId") == orig_106.get("parentId"), (
            f"TC-DEPT-055 106 父级被越权篡改：{after_106.get('parentId')}"
        )
        assert_forbidden(resp, "TC-DEPT-055")
    finally:
        # 兜底防护：若后端变更导致 106 被意外篡改，自动用 admin 还原基线数据
        latest_106 = _get_dept_detail(admin_client, 106, "TC-DEPT-055-校验")
        if (
            latest_106.get("deptName") != orig_106.get("deptName")
            or latest_106.get("parentId") != orig_106.get("parentId")
            or latest_106.get("orderNum") != orig_106.get("orderNum")
        ):
            admin_client.put(DEPT_BASE_PATH, json=restore_payload)


def test_dept_ry_add_under_out_of_scope_parent_rejected(ry_client, dept_cleaner):
    """TC-DEPT-056：ry 越权在权限外父部门 106 下新增子部门应返回 403 且不得落库。

    注意：对应真实 P0 高危越权缺陷，预期当前版本为红（SysDeptController#add 未校数据权限，
    当前直接返回 code=200 并写入数据库）；已通过 dept_cleaner 确保结束后自动删除测试部门。

    Args:
        ry_client: conftest.py 注入的普通角色（ry）ApiClient 夹具。
        dept_cleaner: conftest.py 注入的 DeptCleaner 清理器夹具（用 admin 回收越权落库数据）。
    """
    dept_name = f"越权新增_056_{_unique_suffix()}"
    # 关键防污染：发送越权请求前先登记，确保返回 200 落库后 teardown 必删
    dept_cleaner.track(dept_name, parent_id=106)
    payload = {
        "parentId": 106,  # 权限外父部门 ID（106 不在 ry 数据权限内）
        "deptName": dept_name,  # 尝试越权新增的部门名
        "orderNum": 1,  # 显示顺序
        "status": "0",  # 状态：正常
    }

    resp = ry_client.post(DEPT_BASE_PATH, json=payload)
    assert_forbidden(resp, "TC-DEPT-056")
    assert dept_cleaner.find_id(dept_name, parent_id=106) is None, (
        f"TC-DEPT-056 越权新增不应落库：{dept_name}"
    )


def test_dept_ry_delete_out_of_scope_rejected(admin_client, ry_client):
    """TC-DEPT-067：ry 越权删除权限外部门 106 应返回 403 且 106 保持未被删除。

    注意：对应真实缺陷，预期当前版本为红（后端拦截成功但业务码返回 500 而非 403）。

    Args:
        admin_client: conftest.py 注入的超级管理员 ApiClient 夹具（用于核实 106 存活）。
        ry_client: conftest.py 注入的普通角色（ry）ApiClient 夹具。
    """
    resp = ry_client.delete(f"{DEPT_BASE_PATH}/106")
    still_106 = _get_dept_detail(admin_client, 106, "TC-DEPT-067")
    assert still_106.get("deptId") == 106, (
        "TC-DEPT-067 106 不应被越权删除"
    )
    assert_forbidden(resp, "TC-DEPT-067")


def test_dept_ry_update_sort_out_of_scope_rejected(admin_client, ry_client):
    """TC-DEPT-039：ry 越权修改权限外部门 106 的排序应返回 403 且排序值保持为 4。

    注意：对应真实高危越权缺陷，预期当前版本为红（updateSort 未校验数据权限，
    当前会将 106.order_num 改成 88）；已通过 finally 强制还原为原排序值 4。

    Args:
        admin_client: conftest.py 注入的超级管理员 ApiClient 夹具（用于前后查库与强制还原）。
        ry_client: conftest.py 注入的普通角色（ry）ApiClient 夹具（用于发起越权排序请求）。
    """
    orig_106 = _get_dept_detail(admin_client, 106, "TC-DEPT-039")
    orig_order = orig_106.get("orderNum")
    assert orig_order == 4, (
        f"TC-DEPT-039 基线异常：106 原 orderNum 应为 4，实际 {orig_order}"
    )

    try:
        # 使用普通角色 ry 提交 JSON body 尝试篡改 106 的排序号为 88
        resp = ry_client.put(
            DEPT_SORT_PATH,
            json={
                "deptIds": "106",  # 逗号分隔的目标部门 ID 字符串
                "orderNums": "88",  # 逗号分隔的对应新排序号字符串
            },
        )
        assert_forbidden(resp, "TC-DEPT-039")
        after_106 = _get_dept_detail(admin_client, 106, "TC-DEPT-039")
        after_order = after_106.get("orderNum")
        assert after_order == orig_order, (
            f"TC-DEPT-039 106 排序号不应被修改，期望 {orig_order}，"
            f"实际 {after_order}"
        )
    finally:
        # 无论越权断言通过还是失败，均强制调用管理员接口将 106 排序还原为原值 4
        restore_resp = admin_client.put(
            DEPT_SORT_PATH,
            json={
                "deptIds": "106",  # 需还原的部门 ID
                "orderNums": str(orig_order),  # 还原回原始排序号 '4'
            },
        )
        assert_ok(restore_resp, "TC-DEPT-039-还原")
        restored_106 = _get_dept_detail(admin_client, 106, "TC-DEPT-039-还原")
        assert restored_106.get("orderNum") == orig_order, (
            f"TC-DEPT-039 还原后 106.orderNum 仍非 {orig_order}："
            f"{restored_106.get('orderNum')}"
        )
