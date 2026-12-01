# B 模块开发与交接说明

日期：2026-12-01。项目目录：`C:\Users\17686\Desktop\qinglingji\qinglinji`。

## Git 集成

已成功 fetch：`origin/main=9716d3e`，A 分支 `origin/feature/user-market=b710057`，A 已由 PR #3 合入 main。
公共路由 `0fcbb46` 未合入远端 main；本地从最新 main 创建 `feature/transaction`，再合入 `chore/shared-routing`。
本地集成提交 `9fa28f8`；账户 add/add 冲突保留 A 完整实现，随后恢复 A 文件原始字节，避免 BOM/空行差异。
原本无未提交修改，没有覆盖已有交易分支，没有强制操作或远端写入。
本地 main 仍保留原 `b521129`，没有修改用户原分支历史。

## 文件清单

- 新增：`orders/forms.py`、`orders/services.py`。
- 修改：`orders/views.py`、`orders/urls.py`、`orders/admin.py`、`orders/tests.py`。
- 新增：`templates/orders/base.html`、`create.html`、`list.html`、`detail.html`、`conflict.html`、`_actions.html`。
- 新增：`static/orders/orders.css`、`orders.js`。
- 修改：`config/settings.py`、`config/urls.py`、原公共占位 `market/urls.py`、`market/admin.py`、`.gitignore`。
- 经用户明确批准最小修改：`market/tests_manage.py` 仅切换到不含订单的测试 URLConf；无断言删减。
- 新增：`qa_tests/urls_without_orders.py`、`test_integration.py`、`test_seed_demo.py`。
- 新增：`README.md`、本文、`系统联调验收记录.md`、`最终演示说明.md`、`transaction-pr.md`。
- A 的业务代码、Product/Order 模型、迁移、公共模板与公共 CSS 均保留；`accounts/admin.py` 复用 Django 自带 User 注册，无需重复注册。
- `handoff_local/` 为被忽略的临时本地验收目录，不提交。

## 接口与规则

正式配置挂载 `/`、`accounts/`、`products/`、`orders/`、`admin/`。登录跳转及中文/上海时区已设置。
订单 URL 使用 `orders:list/create/detail/confirm/complete/cancel`，参数名 `product_id`、`id`。
商品 `catalog:*` 路由优先匹配；共享 `market:list/detail/publish/mine/edit/off_shelf/relist` 别名映射 A 的真实视图，兼容 id/pk。
A 的模板标签自动启用商品详情预约、导航及个人中心订单入口，无需改模板。

买卖双方均可取消 PENDING/CONFIRMED；只有卖家能确认 PENDING，只有买家能完成 CONFIRMED。COMPLETED/CANCELLED 不可再次转换。
地点不超过模型的 100 字；备注在表单限制 1000 字；时间使用上海时区且必须在未来。
列表分买入/卖出，每页 12 条；详情显示价格快照、双方、预约地点时间、备注及交易进度；取消和完成具有确认提示。

## 事务与安全

`reserve()` 的首条 SQL 是 `ON_SALE → RESERVED` 条件更新并检查影响行数；之后读取价格，避免编辑与下单之间使用旧价。
订单和商品在同一 atomic 内写入；复用 `unique_active_order_per_product` 部分唯一约束，额外检查已有有效订单。
`transition()` 对订单原状态做条件更新，再核验有效订单关系与商品 RESERVED 状态；失败回滚。
历史取消订单无法通过原状态匹配，因此不能释放新订单商品。完整性冲突和已知 SQLite busy/locked 错误向用户显示 409 提示；其他数据库故障继续抛出，不伪装成功。
登录/角色/参与者权限及 POST、CSRF 均保留。数据库异常模拟测试与真实并发测试分别记录。

Product Admin 对象禁止写入/新增/删除，避免只读表单仍保存旧实例覆盖并发交易；只在列表提供有权限的安全下架动作。
动作单条 SQL 同时要求 ON_SALE 且无有效订单。Order Admin 只读、禁新增/删除/批量操作。

## 交接限制

自动化、迁移及静态差异检查详见验收记录。浏览器访问授权被拒，三个尺寸视觉与实际浏览器交易链路未验收。
现有数据库未被测试污染；演示账号/商品目前不存在，须用户运行脚本交互设置密码。
SQLite 双连接单次竞争测试不代表生产高并发容量；本轮未部署互联网环境。

## 推送与 PR（尚未执行）

用户批准远程操作后，在当前功能分支执行：

```powershell
git status -sb
git fetch origin
git log --oneline --left-right origin/main...feature/transaction
git merge origin/main
.\.venv\Scripts\python.exe manage.py test -v 2
git push -u origin feature/transaction
gh pr create --base main --head feature/transaction --title "完成面交交易、管理后台及系统集成" --body-file docs/transaction-pr.md
```

上述 `gh` 命令仅在本机安装并登录 GitHub CLI 后可用。PR 正文文件见 `docs/transaction-pr.md`。
也可在 GitHub compare 页面选择 base `main`、compare `feature/transaction` 创建 PR。
审核先确认 A 成果保留、测试通过、完成浏览器视觉验收，再合并该 PR；共享路由提交已随此分支纳入，无需另行重复合并。
合并后 `git switch main`、`git pull --ff-only origin main`，再 migrate/check/test/runserver。不得强制推送或覆盖 main。
