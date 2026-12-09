"""部门管理接口自动化测试公共夹具（Fixture）与防污染清理器模块。

pytest 会自动发现同目录及子目录下的 conftest.py，无需手工 import。
本模块提供管理员与普通角色两套 session 级登录客户端，以及 function 级测试数据
清理器，保障部门管理模块测试用例的鉴权复用与环境零污染隔离。
"""

import pytest

from ruoyi_test.common.api_client import ApiClient
from ruoyi_test.common.assertions import assert_ok
from ruoyi_test.common.config import PASSWORD, RY_PASSWORD, RY_USERNAME, USERNAME

# 数据库基线有效部门 ID 不可变集合（100-109 共 10 条），清理逻辑严禁误删基线
BASELINE_DEPT_IDS = frozenset(range(100, 110))
# 部门增删改查根接口路径
DEPT_BASE_PATH = "/system/dept"
# 部门列表查询接口路径
DEPT_LIST_PATH = "/system/dept/list"


class DeptCleaner:
    """测试部门生命周期管理与防污染清理器。

    负责记录用例执行期间新建（或预期外被后端放行落库）的测试部门，并在用例结束时
    无论断言成功还是失败，统一通过管理员 DELETE 接口逻辑删除，保障环境零脏数据。

    Attributes:
        _admin: 已登录超级管理员角色的 ApiClient 实例（用于反查与清理）。
        _targets: 待清理目标字典列表，每项记录 dept_name、parent_id、dept_id。
    """

    def __init__(self, admin_client):
        """初始化部门清理器。

        Args:
            admin_client: 已登录超级管理员角色的 ApiClient 实例。
        """
        # 持有管理员客户端，保证即便越权用例由 ry 触发，也能用 admin 权限彻底清理
        self._admin = admin_client
        # 按登记顺序记录所有可能需要清理的临时部门目标
        self._targets = []

    def track(self, dept_name, parent_id=None, dept_id=None):
        """预登记待清理的测试部门（须在发送写库请求前调用，防止中途报错漏删）。

        Args:
            dept_name: 部门名称（用于精准匹配反查；若与 dept_id 同时为空则跳过登记）。
            parent_id: 可选父部门 ID，用于在「不同父级同名部门」场景下精准区分目标。
            dept_id: 可选已知部门 ID；新增前通常为 None，清理阶段再按名称反查。
        """
        if dept_id is None and not dept_name:
            return
        self._targets.append(
            {
                "dept_name": dept_name,  # 待清理部门的精确名称
                "parent_id": parent_id,  # 可选父部门 ID 过滤条件
                "dept_id": dept_id,  # 已知部门 ID（暂未知时为 None）
            }
        )

    def untrack(self, dept_id=None, dept_name=None):
        """将已由用例自身完成删除的部门移出清理队列，避免清理阶段重复删除。

        支持按已知 dept_id 或按 dept_name 移除（解决先 track 名称、后获取 ID 再删的场景）。

        Args:
            dept_id: 可选用例内部已自行删除成功的部门主键 ID，默认 None。
            dept_name: 可选用例内部已自行删除成功的部门精确名称，默认 None。
        """
        self._targets = [
            item
            for item in self._targets
            if not (
                (dept_id is not None and item.get("dept_id") == dept_id)
                or (dept_name is not None and item.get("dept_name") == dept_name)
            )
        ]

    def find_ids(self, dept_name, parent_id=None):
        """按精确部门名称（及可选父部门 ID）反查所有匹配的非基线部门 ID。

        Args:
            dept_name: 要精确匹配的部门名称（若依列表接口为模糊匹配，故需二次精确比对）。
            parent_id: 可选父部门 ID 过滤条件，默认 None 表示不限父级。

        Returns:
            list[int]: 匹配到的非基线（不在 100-109 内）有效部门 ID 列表。
        """
        # 构造列表接口查询参数
        params = {"deptName": dept_name}
        if parent_id is not None:
            params["parentId"] = parent_id

        resp = self._admin.get(DEPT_LIST_PATH, params=params)
        if resp.status_code != 200:
            return []
        body = resp.json()
        if body.get("code") != 200:
            return []

        matched = []
        for row in body.get("data") or []:
            row_id = row.get("deptId")
            # 安全保护：跳过 100-109 基线部门，绝对不允许把基线部门加入删除列表
            if row_id in BASELINE_DEPT_IDS:
                continue
            # 二次精确匹配部门名称，避免列表模糊查询误伤其他含同前缀的部门
            if row.get("deptName") != dept_name:
                continue
            # 若指定了父部门 ID，校验 parentId 完全一致
            if parent_id is not None and row.get("parentId") != parent_id:
                continue
            matched.append(row_id)
        return matched

    def find_id(self, dept_name, parent_id=None):
        """反查单个匹配的非基线有效部门 ID（若存在多条则返回最新一条）。

        Args:
            dept_name: 要精确匹配的部门名称。
            parent_id: 可选父部门 ID 过滤条件，默认 None。

        Returns:
            int | None: 匹配到的部门主键 ID；若未查到返回 None。
        """
        ids = self.find_ids(dept_name, parent_id=parent_id)
        return ids[-1] if ids else None

    def create(self, dept_name, parent_id=101, order_num=9, **extra):
        """以管理员身份前置创建临时测试部门，并自动纳入用例结束后的清理队列。

        Args:
            dept_name: 新建部门名称（建议拼接随机后缀防撞名）。
            parent_id: 上级部门 ID，默认 101（深圳总公司）。
            order_num: 显示排序号，默认 9。
            **extra: 可选扩展字段字典（如 leader 负责人、phone 电话、email 邮箱、status 状态）。

        Returns:
            int: 新建成功并经列表接口反查确认的部门主键 ID。

        Raises:
            AssertionError: 前置造数接口失败或列表反查不到新部门 ID 时直接中断报错。
        """
        # 组装若依新增部门标准请求体
        payload = {
            "parentId": parent_id,  # 上级部门 ID
            "deptName": dept_name,  # 部门名称
            "orderNum": order_num,  # 显示顺序
            "status": "0",  # 部门状态：0 正常，1 停用
        }
        # 合并调用方传入的额外可选字段
        payload.update(extra)
        # 在发请求前预先登记，确保即使后续断言报错也能触发清理
        self.track(dept_name, parent_id=parent_id)

        resp = self._admin.post(DEPT_BASE_PATH, json=payload)
        assert_ok(resp, f"前置造数-{dept_name}")

        # 若依新增接口不直接返回 deptId，需调用列表接口按名称反查主键
        dept_id = self.find_id(dept_name, parent_id=parent_id)
        assert dept_id is not None, (
            f"前置创建部门 '{dept_name}' 成功但列表反查不到对应 ID"
        )
        # 将确认好的主键回填到追踪项，清理时可直接按 ID 精确删除
        self._targets[-1]["dept_id"] = dept_id
        return dept_id

    def cleanup(self):
        """倒序清理所有已登记的非基线测试部门（先删子部门、再删父部门防外键/下级阻断）。"""
        # 记录本轮已删除过的 ID，防止同一部门被重复调用删除接口
        seen_ids = set()
        for target in reversed(self._targets):
            dept_id = target.get("dept_id")
            if dept_id is not None:
                candidate_ids = [dept_id]
            else:
                candidate_ids = self.find_ids(
                    target["dept_name"],
                    parent_id=target.get("parent_id"),
                )

            for cid in reversed(candidate_ids):
                # 双重防线：绝不删基线部门（100-109），也不重复删同一 ID
                if cid in BASELINE_DEPT_IDS or cid in seen_ids:
                    continue
                seen_ids.add(cid)
                self._admin.delete(f"{DEPT_BASE_PATH}/{cid}")


@pytest.fixture(scope="session")
def admin_client():
    """提供超级管理员角色的 session 级已登录接口客户端夹具。

    scope="session" 表示整轮 pytest 运行全程仅登录一次，所有声明 admin_client 参数的
    用例共用同一个客户端与 Token，既提速又避免高频登录触发限流。

    Returns:
        ApiClient: 持有 admin 有效 JWT Token 的客户端实例。
    """
    client = ApiClient()
    client.login(username=USERNAME, password=PASSWORD)
    return client


@pytest.fixture(scope="session")
def ry_client():
    """提供普通角色（ry）的 session 级已登录接口客户端夹具。

    ry 角色的数据权限固定为部门 {100, 101, 105}，专门用于数据权限过滤与越权对照测试。

    Returns:
        ApiClient: 持有 ry 有效 JWT Token 的客户端实例。
    """
    client = ApiClient()
    client.login(username=RY_USERNAME, password=RY_PASSWORD)
    return client


@pytest.fixture
def dept_cleaner(admin_client):
    """提供 function 级测试部门清理器夹具（默认每条用例独立创建与销毁）。

    使用 yield + try...finally 实现 teardown：yield 之前把清理器交给用例，
    用例跑完后无论 PASS 还是 FAIL，finally 中的 cleaner.cleanup() 都必然执行。

    Args:
        admin_client: pytest 自动注入的超级管理员客户端夹具。

    Yields:
        DeptCleaner: 供当前用例造数与预登记清理目标的辅助对象。
    """
    cleaner = DeptCleaner(admin_client)
    try:
        # 暂停并将清理器对象注入给测试用例函数使用
        yield cleaner
    finally:
        # 用例执行结束后（含断言失败或抛异常）强制回收全部临时部门
        cleaner.cleanup()
