"""
对应 TAPD 提测单：TAPD-TEST-20261210-001 (GitHub Issue #1)
被测接口：GET http://127.0.0.1:18765/api/bootstrap
测试目标：无任何封装的「第一版原生冒烟测试」，用四层漏斗断言法验证拼豆工作台冷启动核心契约。
"""

import os
import time
import requests


# 允许通过环境变量覆盖端口（方便后续 CI 或临时改端口调试），默认直连本机桌面端 18765 端口
BASE_URL = os.environ.get("PINDOU_SUT_URL", "http://127.0.0.1:18765")


def test_bootstrap_core_contract():
    """验证冷启动初始化接口的通信耗时、业务信封、数据结构类型与核心商业不变量。"""

    # ==================== 1. Arrange & Act（准备与计时发包） ====================
    url = f"{BASE_URL}/api/bootstrap"

    #     perf_counter() 是单调递增的高精度硬件性能计数器，专门用于测量短时间间隔。
    t0 = time.perf_counter()

    # requests 默认 timeout=None（无限等待）；一旦被测服务死锁卡住，不加 timeout 会导致整个自动化流水线永久挂死。
    resp = requests.get(url, timeout=3.0)

    # 计算端到端响应耗时（秒转毫秒）
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    # ==================== 2. Assert 第 1 层：通信与性能水位线（HTTP & SLA） ====================
    assert resp.status_code == 200, f"HTTP 状态码异常，期望 200，实际返回 {resp.status_code}"
    assert elapsed_ms < 500.0, f"冷启动接口响应超时（SLA 要求 <500ms），实际耗时 {elapsed_ms:.1f}ms"

    # ==================== 3. Assert 第 2 层：业务信封层（Envelope） ====================
    # 很多后端在业务报错时 HTTP 状态码依然是 200，但返回 {"ok": false, "error": "..."}
    # 所以必须先校验顶层 ok 标志位，防止被「假 200」骗过。
    body = resp.json()
    assert body.get("ok") is True, f"业务信封 ok 不为 True，后端返回错误信息: {body.get('error')}"
    assert "data" in body and isinstance(body["data"], dict), "响应缺少顶层 data 字典字段"

    data = body["data"]

    # ==================== 4. Assert 第 3 层：核心结构与数据类型契约（Schema & Types） ====================
    # 使用集合 issubset() 一行校验 4 大拼豆品牌键名齐全，比写 4 个 and 更简洁优雅，且兼容未来新增第 5 品牌
    expected_brands = {"mard", "perler", "hama", "artkal"}
    actual_brands = set(data.get("brands", {}).keys())
    assert expected_brands.issubset(actual_brands), f"{len(expected_brands)}大品牌色卡缺失，当前仅返回: {actual_brands}"

    # 校验偏好设置结构，特别是 V1.8.4 新增的 custom_shortcuts 必须是 dict（不能是 None，否则前端读取会崩）
    prefs = data.get("prefs", {})
    assert isinstance(prefs, dict), "prefs 字段必须是字典类型"
    for required_pref_key in ("brand_id", "theme", "lang", "bead_mm", "custom_shortcuts"):
        assert required_pref_key in prefs, f"prefs 缺少核心配置项: {required_pref_key}"
    assert isinstance(prefs["custom_shortcuts"], dict), (
        f"custom_shortcuts 必须是字典类型，实际为: {type(prefs['custom_shortcuts'])}"
    )

    # ==================== 5. Assert 第 4 层：核心商业规则不变量（Business Invariants） ====================
    # 商业底线 1：默认 MARD 色卡体系至少包含 221 种基础标准色号（V1.8.4 全系含珠光/夜光实际为 291 色）
    colors = data.get("colors", [])
    assert isinstance(colors, list) and len(colors) >= 221, (
        f"MARD 主色卡数量不足 221 色，实际仅 {len(colors)} 色"
    )

    # 商业底线 2：零件库默认预置至少 3 款高清精修示例图纸（猫咪/柴犬/独角兽），确保新用户开箱即玩
    parts = data.get("parts", [])
    assert isinstance(parts, list) and len(parts) >= 3, (
        f"内置示例图纸数量异常（期望 >=3 款），实际仅 {len(parts)} 款"
    )

    # 商业底线 3：许可证模块必须生成以拼豆专属前缀 'PD-' 开头的本机机器码，且 is_pro 为布尔值
    lic = data.get("license", {})
    machine_code = str(lic.get("machine_code", ""))
    assert machine_code.startswith("PD-"), f"机器码前缀不符合拼豆产品规范(PD-): {machine_code}"
    assert isinstance(lic.get("is_pro"), bool), "license.is_pro 授权标记必须为布尔类型"