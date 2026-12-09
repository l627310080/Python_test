from playwright.sync_api import Page, Locator


def fill_and_enter(input_box: Locator, content: str) -> None:
    """通用底层工具方法：往任意输入框填值并按回车提交"""
    # fill 会自动等待输入框可见且可编辑，先清空再填入文本，无需写 sleep
    input_box.fill(content)
    input_box.press("Enter")


def add_todo_item(page: Page, task_name: str) -> None:
    """业务工具方法：定位待办输入框，新增一条待办任务"""
    todo_input = page.get_by_placeholder("What needs to be done?")
    fill_and_enter(todo_input, task_name)


def check_todo_item(page: Page, task_name: str) -> None:
    """业务工具方法：在列表中筛出包含指定文字的那一行，勾选左侧完成框"""
    # 1. 先找到所有待办行（data-testid="todo-item"），再按文本筛出目标行
    target_row = page.get_by_test_id("todo-item").filter(has_text=task_name)
    # 2. 在这一行内部找到复选框并打勾
    target_row.get_by_role("checkbox", name="Toggle Todo").check()