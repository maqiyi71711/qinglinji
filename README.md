# 青邻集

## 第二阶段：商品改价与私聊（2026-12-01，尚未部署公网）

开发分支 `feature/price-chat`，从稳定版 `1c59113` 创建独立工作区 `qinglinji-price-chat`。原 `qinglinji` 目录、`feature/lan-mobile` 分支和正在运行的公网服务保持原状。本节为当前开发状态；下文部署记录描述上一阶段。

- 卖家在“我的发布”或自己的商品详情点击“修改价格”；仅无有效预约的在售商品允许改价。旧订单金额保持不变，买家提交旧价格时必须重新确认。
- 买家从在售商品详情点击“联系卖家”；双方在导航“消息中心”查看私聊、未读数与历史记录。纯文字，最多1000字，按消息ID增量同步。
- 公网10秒、局域网4秒轮询，隐藏暂停，429和断网退避；发送重试去重、CSRF和会话参与者权限校验。
- 新增 `chat` 应用及 `chat.0001_initial`，只新增聊天表、索引和约束，不修改用户/商品/订单表。不要在现有公网库中直接运行迁移。
- 自动化测试 **141/141 通过**（原108项保留，新增33项）；另有两组Node轮询行为检查通过。

完整使用方法、接口和文件清单见 [第二阶段开发与验收记录](docs/第二阶段_改价与私聊开发验收.md)。
正式更新前必须按 [公网更新及回退方案](docs/第二阶段_公网更新与回退方案.md) 获得用户批准，随后才能备份实际公网库、迁移及重启。未经批准不推送GitHub、不合并main。

## 上一阶段局域网与公网演示记录（2026-12-01）

最新部署：用户已批准并启用单一cpolar HTTPS-only网站隧道，Waitress现保持在127.0.0.1:8088运行；真实来源在本机`handoff_local/public_demo/origin.txt`，已通过真实HTTPS交易与门禁检查。三个演示账号、八件商品已初始化核验。
双击`scripts/start_public.bat`复用保存来源启动；运行中无需重复启动。邀请口令仅在本机运行`scripts/show_public_invitation.ps1`查看。随机域名变化时用`-PublicOrigin`重新配置。首次创建和安全控制的完整步骤见公网说明。
公网三独立HTTP客户端短时10秒轮询通过；尚无三台真实设备跨网络结果。下文原“尚未开放”是此前阶段状态，以本段及最新验收增量为准。

基线main `ed9261a`，本地分支 `feature/lan-mobile`，局域网检查点 `d0d9718`。原有94项测试保留，新增公网/同步14项，当前全量108项通过。

- 局域网：双击 `scripts/start_lan.bat` 或运行 `powershell -NoProfile -File scripts/start_lan.ps1`，使用终端显示的当前IP地址；默认4秒自动同步。
- 公网：`powershell -NoProfile -File scripts/start_public.ps1 -PublicOrigin https://实际随机域名 -InitializeDemo`；仅在用户授权并确认cpolar HTTPS-only入口后启用。
- 公网使用Waitress回环监听、DEBUG=False、独立演示库、邀请口令、禁用admin；默认10秒轮询，429退避，隐藏暂停。
- 停止公网：先在cpolar后台停止网站隧道，再Ctrl+C或运行`scripts/stop_public.ps1`。不额外启动第二个cpolar进程。
- 当前没有已验证的真实公网网址；跨网络速度/稳定性、三设备实测仍待隧道开放许可与现场设备。
- 本机已存在seller_demo/buyer_demo/buyer_test/admin_demo及八件演示商品，密码保留；公网独立演示库需用户交互初始化，不能共享原库冒充公网演示数据。

详见[局域网说明](docs/局域网部署与多设备访问说明.md)、[公网部署说明](docs/公网访问与内网穿透部署说明.md)、[同步实现](docs/多设备实时同步实现说明.md)、[移动端验收](docs/移动端验收记录.md)。以下保留先前B模块交付背景；其中旧日期的数据及浏览器限制以本节与最新验收记录为准。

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
