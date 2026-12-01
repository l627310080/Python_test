"""公共接口响应断言模块。

封装 HTTP 协议层、若依业务状态码、错误拦截（含防 Java 内部实现泄露）、
未认证（401）及越权（403）等通用断言逻辑，消除用例文件中的重复样板代码。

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


def assert_rejected(resp, case_id, expect_msg=None, forbid_java_leak=False):
    """校验非法或异常请求被后端拒绝（HTTP 200 且业务 code 非 200）。

    支持可选的错误提示关键字匹配，以及防 Java 内部类名/堆栈泄露安全校验。

    Args:
        resp: requests 接口调用返回的 Response 响应对象。
        case_id: 当前用例编号字符串，用于定位失败来源。
        expect_msg: 可选期望提示关键字（支持字符串或候选关键字元组），默认 None。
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
        case_id: 当前用例编号字符串，用于定位失败来源。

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
        case_id: 当前用例编号字符串，用于定位失败来源。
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
