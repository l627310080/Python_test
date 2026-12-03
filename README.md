# 若依（RuoYi-Vue）部门管理接口自动化测试

基于 `requests` + `pytest` + `pytest-html` 构建的若依（RuoYi-Vue）后端「部门管理」模块接口自动化测试项目，聚焦部门增删改查、树形节点排除、参数边界校验及数据权限越权防护。

## 用例覆盖情况

- **完整用例设计**：`doc/测试用例-部门管理.xlsx`（共 85 条完整测试用例，含 49 条自动化 + 36 条手工实测结果）
- **接口自动化实现**：`testcases/test_dept.py`（覆盖上述文档中全部 49 条自动化用例）
- **最新运行结果**：49 条自动化执行完成，39 条通过（PASS），10 条失败（FAIL，对应后端真实缺陷留红，未迎合缺陷修改断言）；手工 36 条执行完成，22 条 PASS，14 条 FAIL
- **独立缺陷报告**：`doc/部门管理缺陷报告.xlsx`（将全部 24 条 FAIL 按真实根因归并为 15 条独立缺陷单，含 S/P 分级、动态公式汇总与源码根因定位）

## 目录结构

```text
Python_test/
├─ common/
│  ├─ config.py                 # 服务地址、账号凭据与请求超时配置（支持环境变量覆盖）
│  ├─ api_client.py             # 通用 HTTP 客户端封装（独立 Session 复用连接、统一 _request 注入鉴权）
│  └─ assertions.py             # 公共接口断言封装（200/拒绝/401/403/列表 ID 集合/详情多字段/防信息泄露，__tracebackhide__ 精准定位）
├─ testcases/
│  ├─ conftest.py               # session 级登录夹具（admin / ry）与 DeptCleaner 零污染清理器
│  └─ test_dept.py              # 部门管理模块 49 条接口自动化测试用例
├─ doc/
│  ├─ 测试用例-部门管理.xlsx     # 部门管理模块 85 条完整测试用例与实测结果
│  └─ 部门管理缺陷报告.xlsx     # 24 条 FAIL 用例归并的 15 条独立缺陷报告（含源码根因与修复建议）
├─ hello_world/                 # 早期接口基础语法练习脚本
└─ report.html                  # pytest-html 生成的自包含测试报告
```

## 运行方式

在项目根目录下执行：

```bash
python -m pytest testcases/test_dept.py --html=report.html --self-contained-html -v
```
