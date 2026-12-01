"""测试环境全局配置模块。

集中管理被测服务地址、各角色测试账号凭据与请求超时设置。
所有配置参数均支持通过系统环境变量覆盖默认值，避免在用例代码中散落硬编码凭据。
"""

import os

# 若依后端服务根地址；参数1为环境变量名，参数2为本地默认值
BASE_URL = os.getenv("RY_BASE_URL", "http://localhost:8080")

# 超级管理员登录用户名（全量部门权限，用于正常查询与基线数据管理）
USERNAME = os.getenv("RY_ADMIN_USER", "admin")

# 超级管理员登录密码（优先读环境变量，未配时取本地测试默认密码）
PASSWORD = os.getenv("RY_ADMIN_PASSWORD", "admin123")

# 普通角色测试用户名（部门数据权限固定为 100/101/105，用于权限过滤与越权验证）
RY_USERNAME = os.getenv("RY_NORMAL_USER", "ry")

# 普通角色测试密码（优先读环境变量，未配时取本地测试默认密码）
RY_PASSWORD = os.getenv("RY_NORMAL_PASSWORD", "admin123")

# 单次 HTTP 接口请求默认超时时间（单位：秒），防止服务端假死导致测试无限卡住
REQUEST_TIMEOUT = int(os.getenv("RY_REQUEST_TIMEOUT", "10"))
