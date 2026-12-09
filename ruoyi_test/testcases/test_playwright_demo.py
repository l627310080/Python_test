from playwright.sync_api import Page, expect
from ruoyi_test.common.playwight_demo_util import add_todo_item, check_todo_item

TODO_URL = "https://demo.playwright.dev/todomvc/"


def test_add_two_todos(page: Page) -> None:
    """单测 1：验证连续新增两条待办后，列表内容与未完成计数正确"""
    page.goto(TODO_URL)

    add_todo_item(page, "第一条：熟悉 PyCharm 点三角运行")
    add_todo_item(page, "第二条：理解工具方法分层封装")

    # 断言页面上的待办标题列表与预期完全一致
    expect(page.get_by_test_id("todo-title")).to_have_text([
        "第一条：熟悉 PyCharm 点三角运行",
        "第二条：理解工具方法分层封装",
    ])
    # 断言左下角显示剩余 2 项未完成
    expect(page.get_by_test_id("todo-count")).to_have_text("2 items left")


def test_complete_one_todo(page: Page) -> None:
    """单测 2：验证勾选完成其中一条后，剩余计数自动减 1"""
    page.goto(TODO_URL)

    add_todo_item(page, "买牛奶")
    add_todo_item(page, "写 UI 单测")

    # 调用工具方法勾选「买牛奶」
    check_todo_item(page, "买牛奶")

    # 断言该行复选框已处于勾选状态，且左下角剩余数量变为 1
    milk_row = page.get_by_test_id("todo-item").filter(has_text="买牛奶")
    expect(milk_row.get_by_role("checkbox", name="Toggle Todo")).to_be_checked()
    expect(page.get_by_test_id("todo-count")).to_have_text("1 item left")