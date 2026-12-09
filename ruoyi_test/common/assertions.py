"""公共接口响应断言模块。

封装 HTTP 协议层、若依业务状态码、错误拦截（含防笼统提示与防 Java 内部实现泄露）、
未认证（401）、越权（403）、列表 ID 集合校验及单条详情多字段比对等通用断言逻辑，
彻底消除用例文件中的重复样板代码。

所有断言函数首行均设置 ``__tracebackhide__ = True``，确保断言失败时
pytest 错误堆栈直接定位到调用方的具体测试函数行，提升缺陷定位效率。
"""

# 错误响应敏感内部信息黑名单关键字（命中任意一项即判定泄露 Java 内部实现）
JAVA_LEAK_KEYWORDS = ("java.", "com.ruoyi", "Exception", "StackTrace")


def _assert_msg_contains(msg, expect_msg, case_id):
    """内部辅助函数：校验响应提示文本是否包含预期关键字。

    支持传入单个关键字字符串或候选关键字序列（任意一项命中即视为匹配）。

    Args:
        msg: 后端实际返回的提示字符串（已做空值兜底）。
        expect_msg: 期望包含的关键字字符串，或候选关键字元组/列表；为空时跳过。
        case_id: 当前用例编号字符串，用于拼装失败断言信息。
    """
    __tracebackhide__ = True
    if not expect_msg:
        return
    # 同时支持单字符串精确包含与多候选关键字任一匹配两种口径
    if isinstance(expect_msg, str):
        assert expect_msg in msg, (
            f"{case_id} 期望提示包含「{expect_msg}」，实际 msg={msg}"
        )
        return
    keywords = tuple(expect_msg)
    assert any(kw in msg for kw in keywords), (
        f"{case_id} 期望提示包含 {keywords} 之一，实际 msg={msg}"
    )


def _assert_msg_not_forbidden(msg, forbid_msg, case_id):
    """内部辅助函数：校验响应提示文本不得等于或落入笼统禁用提示。

    典型场景：校验缺参或资源不存在时，后端不得只返回无意义的「操作失败」。

    Args:
        msg: 后端实际返回的提示字符串（已做空值兜底）。
        forbid_msg: 禁止返回的精确提示字符串或候选字符串序列；为空时跳过。
        case_id: 当前用例编号字符串，用于拼装失败断言信息。
    """
    __tracebackhide__ = True
    if not forbid_msg:
        return
    forbidden = (
        (forbid_msg,) if isinstance(forbid_msg, str) else tuple(forbid_msg)
    )
    assert msg not in forbidden, (
        f"{case_id} 缺陷：错误响应仅返回笼统提示 '{msg}'，缺少明确错误原因"
    )


def parse_json_ok(resp, case_id):
    """校验 HTTP 状态码为 200 并解析响应体为 JSON 字典。

    Args:
        resp: requests 接口调用返回的 Response 响应对象。
        case_id: 当前用例编号字符串（如 'TC-DEPT-001'），用于定位失败来源。

    Returns:
        dict: 解析后的 JSON 响应体字典（通常含 code、msg、data 字段）。
    """
    __tracebackhide__ = True
    assert resp.status_code == 200, (
        f"{case_id} HTTP 状态码异常，期望 200，实际 {resp.status_code}"
    )
    try:
        body = resp.json()
    except ValueError as exc:
        raise AssertionError(
            f"{case_id} 响应体不是合法 JSON：{resp.text[:200]}"
        ) from exc
    assert isinstance(body, dict), (
        f"{case_id} 响应体顶层结构异常，期望 dict，实际 {type(body).__name__}"
    )
    return body


def assert_ok(resp, case_id):
    """校验接口 HTTP 200 且若依业务状态码 code 为 200，并返回响应字典。

    Args:
        resp: requests 接口调用返回的 Response 响应对象。
        case_id: 当前用例编号字符串（如 'TC-DEPT-001'），用于定位失败来源。

    Returns:
        dict: 校验通过的 JSON 响应体字典。
    """
    __tracebackhide__ = True
    body = parse_json_ok(resp, case_id)
    assert body.get("code") == 200, (
        f"{case_id} 期望业务码 code=200，实际 {body.get('code')}，"
        f"msg={body.get('msg')}"
    )
    return body


def assert_rejected(
    resp,
    case_id,
    expect_msg=None,
    forbid_msg=None,
    forbid_java_leak=False,
):
    """校验非法或异常请求被后端拒绝（HTTP 200 且业务 code 非 200）。

    支持可选的笼统提示黑名单拦截、错误提示关键字匹配，以及防 Java 内部类名/堆栈泄露。

    Args:
        resp: requests 接口调用返回的 Response 响应对象。
        case_id: 当前用例编号字符串（如 'TC-DEPT-010'），用于定位失败来源。
        expect_msg: 可选期望提示关键字（支持字符串或候选关键字元组），默认 None。
        forbid_msg: 可选禁止出现的笼统提示（如 '操作失败'），默认 None。
        forbid_java_leak: 布尔开关，为 True 时严禁 msg 含 Java 内部实现关键字，
            默认 False。

    Returns:
        dict: 解析后的 JSON 响应体字典，供调用方继续做落库防篡改等业务校验。
    """
    __tracebackhide__ = True
    body = parse_json_ok(resp, case_id)
    msg = str(body.get("msg") or "")
    assert body.get("code") != 200, (
        f"{case_id} 非法或异常请求应被拒绝，实际 code={body.get('code')}，"
        f"msg={msg}"
    )
    # 优先拦截无意义的笼统提示（如「操作失败」），使缺陷报告首因更直观
    _assert_msg_not_forbidden(msg, forbid_msg, case_id)
    _assert_msg_contains(msg, expect_msg, case_id)
    if forbid_java_leak:
        # 安全审计：拦截 java. / com.ruoyi / Exception / StackTrace 等内部信息泄露
        leaked = [kw for kw in JAVA_LEAK_KEYWORDS if kw in msg]
        assert not leaked, (
            f"{case_id} 缺陷：错误响应泄露 Java 类名/内部细节 {leaked}，"
            f"msg={msg}"
        )
    return body


def assert_auth_failed(resp, case_id):
    """专测未登录或无效 Token 拦截（HTTP 200 + code=401 + 认证失败提示 + 无数据）。

    Args:
        resp: requests 接口调用返回的 Response 响应对象。
        case_id: 当前用例编号字符串（如 'TC-DEPT-003'），用于定位失败来源。

    Returns:
        dict: 校验通过的 JSON 响应体字典。
    """
    __tracebackhide__ = True
    body = parse_json_ok(resp, case_id)
    msg = str(body.get("msg") or "")
    assert body.get("code") == 401, (
        f"{case_id} 期望业务码 401，实际 {body.get('code')}，msg={msg}"
    )
    assert "认证失败" in msg, (
        f"{case_id} 期望提示包含「认证失败」，实际 msg={msg}"
    )
    assert not body.get("data"), (
        f"{case_id} 认证失败时不得返回业务数据，实际 data={body.get('data')}"
    )
    return body


def assert_forbidden(
    resp,
    case_id,
    expect_msg="没有权限",
    check_empty_data=True,
):
    """专测越权访问拦截（HTTP 200 + code=403 + 无权限提示 + 可选校验 data 为空）。

    Args:
        resp: requests 接口调用返回的 Response 响应对象。
        case_id: 当前用例编号字符串（如 'TC-DEPT-054'），用于定位失败来源。
        expect_msg: 期望提示包含的无权限关键字（或候选元组），默认 '没有权限'。
        check_empty_data: 是否强制校验响应 data 为空，默认 True 防越权数据泄露。

    Returns:
        dict: 校验通过的 JSON 响应体字典。
    """
    __tracebackhide__ = True
    body = parse_json_ok(resp, case_id)
    if check_empty_data:
        assert not body.get("data"), (
            f"{case_id} 越权请求不得返回业务数据，实际 data={body.get('data')}"
        )
    msg = str(body.get("msg") or "")
    assert body.get("code") == 403, (
        f"{case_id} 缺陷：越权访问规范应返回 code=403，"
        f"实际 code={body.get('code')}，msg={msg}"
    )
    _assert_msg_contains(msg, expect_msg, case_id)
    return body


def assert_list_ids(
    body,
    expected_ids,
    case_id,
    id_key="deptId",
    check_count=True,
    scene="",
):
    """校验列表响应 data 中的主键 ID 集合及记录条数与预期完全一致。

    先核对记录条数（防止返回重复 ID 脏数据），再核对去重后的 ID 集合，
    校验通过后返回原始列表 rows，方便调用方继续校验过滤字段是否逐条命中。

    Args:
        body: 已解析的响应 JSON 字典（需含列表形态的 data 字段）。
        expected_ids: 期望返回的全部主键 ID 集合或可迭代对象。
        case_id: 当前用例编号字符串（如 'TC-DEPT-002'），用于定位失败来源。
        id_key: 每条记录中主键字段名，默认 'deptId'（可复用于 userId/roleId 等）。
        check_count: 是否校验记录总数与预期集合大小相等（防重复行），默认 True。
        scene: 可选业务场景说明前缀（如 'ry 数据权限'），使失败提示更易读。

    Returns:
        list[dict]: 响应体中提取的原始数据列表 rows。
    """
    __tracebackhide__ = True
    rows = body.get("data")
    if rows is None:
        rows = []
    assert isinstance(rows, list), (
        f"{case_id} 响应 data 应为列表，实际 {type(rows).__name__}：{rows}"
    )
    expected_set = set(expected_ids)
    actual_ids = {item[id_key] for item in rows}
    prefix = f"{case_id} {scene}" if scene else case_id
    if check_count:
        assert len(rows) == len(expected_set), (
            f"{prefix} 期望返回 {len(expected_set)} 条记录，"
            f"实际 {len(rows)} 条：{sorted(actual_ids)}"
        )
    assert actual_ids == expected_set, (
        f"{prefix} 返回 {id_key} 集合不符，"
        f"期望 {sorted(expected_set)}，实际 {sorted(actual_ids)}"
    )
    return rows


def assert_fields_equal(record, expected_fields, case_id, scene=""):
    """批量校验单条业务详情字典中多个目标字段是否与期望值逐一相等。

    Args:
        record: 从接口反查得到的单条业务详情字典（如部门 detail）。
        expected_fields: 期望键值对字典（格式 {字段名: 期望值}）。
        case_id: 当前用例编号字符串（如 'TC-DEPT-004'），用于定位失败来源。
        scene: 可选场景描述（如 '校验失败防篡改'），默认空字符串。

    Returns:
        dict: 校验通过的原始业务详情字典。
    """
    __tracebackhide__ = True
    assert isinstance(record, dict), (
        f"{case_id} 待校验详情应为 dict，实际 {type(record).__name__}：{record}"
    )
    prefix = f"{case_id} {scene}" if scene else case_id
    for field_name, expected_val in expected_fields.items():
        actual_val = record.get(field_name)
        assert actual_val == expected_val, (
            f"{prefix} 字段 {field_name} 不符，"
            f"期望 {expected_val!r}，实际 {actual_val!r}"
        )
    return record
