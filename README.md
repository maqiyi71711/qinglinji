# 青邻集

校园闲置物品交易与面交预约系统，基于现有 Django 工程完成 A/B 双人模块集成。

## 功能

- 注册、登录、POST 退出、个人资料及密码修改。
- 商品发布、图片上传、编辑、下架、重新上架、个人商品管理。
- 首页、关键词搜索、分类与校区筛选、排序、分页、教材专区。
- 预约面交、我买到的/我卖出的、卖家确认、买家完成、双方取消。
- Django Admin 商品/订单搜索与筛选、安全下架、交易记录只读保护。
- 中文、北京时间、绿色校园风格；订单页面独立样式并继承公共模板。

## 技术栈与目录

Python 3.13、Django 5.2.19、SQLite、Pillow、Django Templates、HTML/CSS/JavaScript。

```text
accounts/              用户业务（A）
market/                商品业务（A）、商品 Admin（B）
orders/                订单表单、服务、视图、后台及测试（B）
config/                正式路由与公共配置（B）
templates/orders/      订单页面（B）
static/orders/         订单独立样式与操作确认提示（B）
qa_tests/              模型、系统集成、后台及演示脚本测试
docs/                  历史交接资料及本轮交付记录
manage.py
requirements.txt
```

## Windows 安装与启动

在 PowerShell 中执行：

```powershell
cd C:\Users\17686\Desktop\qinglingji\qinglinji
# 已有 .venv 时不必重复创建
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py runserver
```

打开 http://127.0.0.1:8000/ 。正式设置为 `config.settings`，无需指定 `accounts.local_settings`。
端口被占用时可使用 `manage.py runserver 127.0.0.1:8001`。
本轮未修改模型，无新增迁移；保留原有商品、订单表及有效订单唯一约束。

## 演示数据与管理员

```powershell
.\.venv\Scripts\python.exe manage.py shell -c "from qa_tests.seed_demo import seed_demo; seed_demo()"
.\.venv\Scripts\python.exe manage.py createsuperuser --username admin_demo
```

初始化脚本在终端交互设置密码，提供 `seller_demo`、`buyer_demo`、`buyer_test` 和八件商品。
重复执行保留已有密码、商品状态、内容和历史订单；不创建管理员。创建管理员前先确认同名账号是否存在。
2026-12-01 本机只读核验：上述四个账号不存在、演示商品 0 件、订单 0 条；本轮未代设正式演示密码。
不要提交本地数据库、媒体、`.venv`、`.env`、密码或 `handoff_local/`。

## 完整演示

1. 使用两个独立浏览器会话，分别以卖家和买家登录。
2. 卖家发布商品并上传图片；买家搜索、筛选并打开详情。
3. 买家预约面交，填写地点和未来北京时间；商品变为已预订。
4. 卖家在订单中心“我卖出的”确认；买家在详情确认完成，商品变为已售出。
5. 对另一件商品预约后取消，核验恢复在售，再重新预约；旧订单不可改变新预约。
6. 后台搜索商品和订单，安全下架在售且无进行中订单的商品；预订中商品被跳过。

本轮通过 Django 测试客户端验证完整交易链路。浏览器访问授权被拒，真实视觉、浏览器点击链路及图片预览仍待人工验收，详见 [系统联调验收记录](docs/系统联调验收记录.md)。

## 状态与权限

| 操作 | 订单 | 商品 |
| --- | --- | --- |
| 买家预约 | PENDING | ON_SALE → RESERVED |
| 卖家确认 | PENDING → CONFIRMED | RESERVED |
| 买家完成 | CONFIRMED → COMPLETED | RESERVED → SOLD |
| 买卖任一方取消 | PENDING/CONFIRMED → CANCELLED | RESERVED → ON_SALE |

完成/取消为终态。第三方不可查看或操作；变更接口要求登录、POST 和 CSRF。
预约在同一事务内条件争抢商品后读取价格快照，再写订单。状态变更通过条件更新并检查行数，冲突整体回滚。
SQLite 锁竞争返回明确提示，可稍后重试；不进行无限自动重试。

## 测试

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py test orders -v 2
.\.venv\Scripts\python.exe manage.py test qa_tests -v 2
.\.venv\Scripts\python.exe manage.py test -v 2
git diff --check
```

测试使用独立数据库；上传测试使用临时媒体目录，演示脚本幂等测试不会触及本地演示数据库。
并发测试使用两个线程、独立数据库连接及同步屏障，验证一次竞争只生成一个有效订单；不是生产压力测试。

## 分工、集成与限制

A：用户、商品、首页、公共模板与样式。B：交易、Admin、公共路由、集成测试、交付文档。
`origin/main` 的 `9716d3e` 已合入 A 的 `b710057`；本地 `feature/transaction` 另合入公共路由 `0fcbb46`。
`catalog` 优先匹配实际商品路由，`market` 保留统一接口别名；不再有占位业务拦截。
用户批准的 A 模块唯一额外修改为商品测试 URL 隔离，原断言全部保留。

本项目当前为本地开发系统：DEBUG 开启；生产部署、真实支付、聊天、退款、信用及推荐不在本轮范围。
管理员商品/订单对象只读，商品只可通过专用下架动作修改；不提供后台改价或手动订单状态编辑。
未经批准未推送分支或修改远程 PR。推送与合并步骤见 [B 模块交接](docs/B模块开发与交接说明.md)。


<!-- A????????? -->

# 青邻集

校园闲置物品交易与面交预约系统，基于现有 Django 工程完成 A/B 双人模块集成。

## 功能

- 注册、登录、POST 退出、个人资料及密码修改。
- 商品发布、图片上传、编辑、下架、重新上架、个人商品管理。
- 首页、关键词搜索、分类与校区筛选、排序、分页、教材专区。
- 预约面交、我买到的/我卖出的、卖家确认、买家完成、双方取消。
- Django Admin 商品/订单搜索与筛选、安全下架、交易记录只读保护。
- 中文、北京时间、绿色校园风格；订单页面独立样式并继承公共模板。

## 技术栈与目录

Python 3.13、Django 5.2.19、SQLite、Pillow、Django Templates、HTML/CSS/JavaScript。

```text
accounts/              用户业务（A）
market/                商品业务（A）、商品 Admin（B）
orders/                订单表单、服务、视图、后台及测试（B）
config/                正式路由与公共配置（B）
templates/orders/      订单页面（B）
static/orders/         订单独立样式与操作确认提示（B）
qa_tests/              模型、系统集成、后台及演示脚本测试
docs/                  历史交接资料及本轮交付记录
manage.py
requirements.txt
```

## Windows 安装与启动

在 PowerShell 中执行：

```powershell
cd C:\Users\17686\Desktop\qinglingji\qinglinji
# 已有 .venv 时不必重复创建
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py runserver
```

打开 http://127.0.0.1:8000/ 。正式设置为 `config.settings`，无需指定 `accounts.local_settings`。
端口被占用时可使用 `manage.py runserver 127.0.0.1:8001`。
本轮未修改模型，无新增迁移；保留原有商品、订单表及有效订单唯一约束。

## 演示数据与管理员

```powershell
.\.venv\Scripts\python.exe manage.py shell -c "from qa_tests.seed_demo import seed_demo; seed_demo()"
.\.venv\Scripts\python.exe manage.py createsuperuser --username admin_demo
```

初始化脚本在终端交互设置密码，提供 `seller_demo`、`buyer_demo`、`buyer_test` 和 30 件带实物照片的课程演示商品。图片来源及许可见 [照片署名页](static/market/demo-photo-credits.html)。
重复执行保留已有密码、商品状态、内容和历史订单；不创建管理员。创建管理员前先确认同名账号是否存在。
2026-12-01 本机只读核验：上述四个账号不存在、演示商品 0 件、订单 0 条；本轮未代设正式演示密码。
不要提交本地数据库、媒体、`.venv`、`.env`、密码或 `handoff_local/`。

## 完整演示

1. 使用两个独立浏览器会话，分别以卖家和买家登录。
2. 卖家发布商品并上传图片；买家搜索、筛选并打开详情。
3. 买家预约面交，填写地点和未来北京时间；商品变为已预订。
4. 卖家在订单中心“我卖出的”确认；买家在详情确认完成，商品变为已售出。
5. 对另一件商品预约后取消，核验恢复在售，再重新预约；旧订单不可改变新预约。
6. 后台搜索商品和订单，安全下架在售且无进行中订单的商品；预订中商品被跳过。

本轮通过 Django 测试客户端验证完整交易链路。浏览器访问授权被拒，真实视觉、浏览器点击链路及图片预览仍待人工验收，详见 [系统联调验收记录](docs/系统联调验收记录.md)。

## 状态与权限

| 操作 | 订单 | 商品 |
| --- | --- | --- |
| 买家预约 | PENDING | ON_SALE → RESERVED |
| 卖家确认 | PENDING → CONFIRMED | RESERVED |
| 买家完成 | CONFIRMED → COMPLETED | RESERVED → SOLD |
| 买卖任一方取消 | PENDING/CONFIRMED → CANCELLED | RESERVED → ON_SALE |

完成/取消为终态。第三方不可查看或操作；变更接口要求登录、POST 和 CSRF。
预约在同一事务内条件争抢商品后读取价格快照，再写订单。状态变更通过条件更新并检查行数，冲突整体回滚。
SQLite 锁竞争返回明确提示，可稍后重试；不进行无限自动重试。

## 测试

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py test orders -v 2
.\.venv\Scripts\python.exe manage.py test qa_tests -v 2
.\.venv\Scripts\python.exe manage.py test -v 2
git diff --check
```

测试使用独立数据库；上传测试使用临时媒体目录，演示脚本幂等测试不会触及本地演示数据库。
并发测试使用两个线程、独立数据库连接及同步屏障，验证一次竞争只生成一个有效订单；不是生产压力测试。

## 分工、集成与限制

A：用户、商品、首页、公共模板与样式。B：交易、Admin、公共路由、集成测试、交付文档。
`origin/main` 的 `9716d3e` 已合入 A 的 `b710057`；本地 `feature/transaction` 另合入公共路由 `0fcbb46`。
`catalog` 优先匹配实际商品路由，`market` 保留统一接口别名；不再有占位业务拦截。
用户批准的 A 模块唯一额外修改为商品测试 URL 隔离，原断言全部保留。

本项目当前为本地开发系统：DEBUG 开启；生产部署、真实支付、聊天、退款、信用及推荐不在本轮范围。
管理员商品/订单对象只读，商品只可通过专用下架动作修改；不提供后台改价或手动订单状态编辑。
未经批准未推送分支或修改远程 PR。推送与合并步骤见 [B 模块交接](docs/B模块开发与交接说明.md)。
