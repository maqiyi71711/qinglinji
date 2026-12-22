# 青邻集

## 本地答辩演示包

全新本地库迁移后，运行`python manage.py import_demo_bundle`导入随仓库分发的29件在售演示商品及照片。首次分别提示为`seller_demo`与`buyer_demo`自设密码（不回显）；现有账号密码和商品均不覆盖。数据库不分发，详情见[本地演示环境使用说明](docs/本地演示环境使用说明.md)。

校园闲置物品交易与面交预约系统。Python 3.13、Django 5.2、SQLite、Django Templates、Pillow；公网采用Waitress和cpolar免费HTTPS隧道。

## 当前交付状态

第三阶段已在基于集成提交`7843723`的`feature/chat-enhancement`完成本地开发：私有聊天图片、缩略图/大图及改价系统通知。完整测试178/178通过（保留集成155项，新增23项），功能和迁移说明见[第三阶段交接](docs/第三阶段_聊天图片与改价通知.md)。集成基线已推送并建立[草稿PR #5](https://github.com/maqiyi71711/qinglinji/pull/5)；第三阶段代码尚未获准推送或上线，当前公网仍为90bf748。

最终集成分支`feature/final-integration`，合入A的`7e4fdfa`和B的`90bf748`。B第二阶段完整继承第一阶段`1c59113`。开发分支推送已获授权；合并main及本次公网更新仍须批准。

现有公网仍运行`90bf748`，原部署分支`deploy/price-chat-20261201`、127.0.0.1:8088及唯一qinglinji HTTPS隧道保持原状。本轮在独立worktree开发，未重启或写入实际公网库。历史阶段文档的数量及“尚未开放”状态以本节和[最终集成记录](docs/最终集成验收与交付.md)为准。

## 功能与分工

- A：注册登录、个人资料、商品发布/编辑/图片上传与预览、首页和列表界面、搜索分类筛选、30件演示目录及30张照片。
- B：预约、确认、取消、完成交易、订单快照与状态联动、安全后台、局域网/公网部署、图片安全服务和自动同步、卖家改价、私有文字聊天。
- 集成：统一公共模板/路由/样式，保留双方功能，独立演示目录标识、保守图片补齐、迁移演练及全量回归。

卖家从“个人中心→我的商品”或自己的商品详情进入“修改价格”。仅无有效预约的在售商品允许改价，完整编辑页同样受限；旧订单金额不变，买家提交旧价需重新确认。

买家查看他人在售商品，点击“联系卖家”；双方通过导航“消息中心”查看会话、未读和历史。文字最多1000字，可使用输入框左侧“▧ 图片”选择一张JPEG/PNG/WebP，预览后主动发送，可单独发图或附文字；失败保留草稿和图片。图片上限5MB、2000万像素、单边8192，重编码为最长边1600/480的大图/缩略图，分别最多300KiB/90KiB，清除EXIF。点击缩略图查看大图，关闭后继续聊天。私图独立存放，只有会话参与者可读取，不走公共media路径。

卖家成功通过改价页或完整编辑页实际改价，会在该商品已有会话写入居中系统卡片，显示当时旧价/新价/商品名与时间，买家增加未读。未变化、失败、回滚、普通图片编辑及seed不发通知。历史通知保持快照，查看商品打开当前详情，通知不会创建订单。公网后台仍禁用。

## 架构与目录

```text
浏览器 → cpolar HTTPS → Waitress(127.0.0.1:8088) → Django → 独立SQLite/持久媒体
accounts/    A用户业务
market/      A商品业务、B安全后台和改价、演示目录身份
orders/      B订单与状态转换服务
chat/        B会话/消息/权限/增量同步
config/      正式/LAN/公网设置、路由、邀请门禁、授权媒体、同步快照
templates/   公共模板、商品、订单、聊天页面
static/      主题、上传预览、订单、聊天和同步脚本
demo_assets/ 30张可分发演示照片、逐项来源许可与SHA256清单
qa_tests/    系统回归、seed_demo、隔离升级演练、Node行为测试
scripts/     LAN与公网启停、交互式公网数据初始化
docs/        A/B交接、操作、验收与更新方案
```

核心表：Django User；Product（所有者、价格、图片、状态）；Order（买家、金额快照、面交安排、状态，有效订单唯一约束）；Conversation（商品/买家唯一，买卖双方）；Message（内容、nonce、时间/已读，幂等唯一约束）；新增DemoProduct（唯一slug、一对一Product）仅用于稳定演示目录识别。

## 本地及局域网启动

在新克隆的独立开发目录执行（不要对正在运行的公网目录直接操作）：

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

本地地址`http://127.0.0.1:8000/`。局域网双击`scripts/start_lan.bat`或运行`powershell -NoProfile -File scripts/start_lan.ps1`，使用终端显示的当前IP；多网卡按提示选择，可传`-Address`和`-Port`。Ctrl+C停止。默认使用本地db.sqlite3/media，4秒同步，不复制数据库给其他设备。

本地后台`/admin/`，通过`manage.py createsuperuser`自行建立管理员；普通演示账号没有管理员权限。订单与聊天审查只读，商品可安全下架。公网没有admin路由。

## 演示目录与图片

在本地开发数据库完成迁移后：

```powershell
.\.venv\Scripts\python.exe manage.py shell -c "from qa_tests.seed_demo import seed_demo; seed_demo()"
```

缺少的普通演示账号由用户交互自设密码，已有账号不重置。全新库可生成30件目标目录、30张880×660照片；旧库严格匹配原八件演示记录并保存稳定slug，一旦绑定后改名仍不重复创建。歧义跳过报告。保留旧价格、状态、订单、聊天和已有图片，只给缺图项写入照片，重复运行不增加文件。不复制A数据库，不要求数据库总商品数或在售数等于30。

公网数据初始化仅在获得批准、备份迁移后由`scripts/init_public_demo.ps1`执行，保留独立库与MEDIA_ROOT路径保护。新密码只能用户在本地终端输入。

照片总计2375443字节，单张25648～244884字节，来自A提供的开放许可来源。逐项来源/作者/许可见[照片来源](static/market/demo-photo-credits.html)和[资源清单](demo_assets/manifest.json)。图片许可各自保留，代码交付不改变照片的CC BY/CC BY-SA/CC0/公有领域条件；页面说明它们是同类物品示意，型号不作实物保证。部分Flickr来源无法独立重验，详见交付记录。

上传商品图片支持JPEG/PNG/WebP，最多5MB、2000万像素，后端验证真实内容。公网重新编码清除元数据，480缩略/1280图片、ETag及私有短期缓存；只提供被可见商品引用的图片，路径穿越拒绝。

## 公网启停与安全

已运行服务无需重复启动。获得部署批准且准备完成后，在实际部署根目录运行：

```powershell
powershell -NoProfile -File scripts/start_public.ps1
# 随机域名变化时明确传入新来源：
powershell -NoProfile -File scripts/start_public.ps1 -PublicOrigin https://实际HTTPS域名
```

停止：`powershell -NoProfile -File scripts/stop_public.ps1`，需要完全停止公网入口时再在cpolar本地后台停止唯一qinglinji网站隧道。保持cpolar服务本身及其它已停用的默认隧道状态。启动脚本不创建隧道；不新增进程或购买套餐。

实际库/媒体/静态分别在`handoff_local/public_demo/db.sqlite3`、`media/`、`static/`。配置由同目录runtime.json（Windows当前用户DPAPI保护）及origin.txt加载；不要复制另一worktree的空库。邀请口令仅用户本地运行`scripts/show_public_invitation.ps1`查看，勿发到聊天、日志或Git。公网强制DEBUG=False、精确主机/CSRF来源、Secure Cookie、邀请门禁和禁用后台。

`start_public.ps1 -CheckOnly`仍会迁移和collectstatic，不是只读检查；不要在未批准更新时运行。已有公网数据绝不使用InitializeDemo重新初始化账号密码。

## 同步、限制及故障

公网10秒、局域网4秒轮询；聊天增量按ID，首页/商品/订单/我的发布/消息中心快照复用，未读数合并请求。隐藏暂停、可见立即恢复，单定时器与在途请求互斥；429遵从Retry-After、断网指数退避，保留草稿、nonce、筛选及历史阅读位置。没有变化时小响应。大量积压按50条批次补齐，不是毫秒级实时通讯。

免费套餐40新连接/分钟、1Mbps等限制以用户现有套餐为准；浏览器/Waitress维持持久连接，HTTP请求数不是新连接数。不要大量标签页或连续大图上传；429时等待退避，不能擅自升级。长期容量和手机跨网表现须实际设备测量。

常见故障：端口占用先确认原服务，勿重复启动；随机域名变化更新PublicOrigin；CSRF错误检查确切HTTPS来源；图片丢失核对持久MEDIA_ROOT和文件；样式旧核对collectstatic和哈希资源；SQLite忙保留输入后重试；校园网络隔离使用可信同网热点或既有公网地址。首次启动没有runtime.json时只在本地交互配置，勿提交私有文件。

## 验证及正式更新

```powershell
.\.venv\Scripts\python.exe manage.py test -v 1
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
node qa_tests/test_live_sync.cjs
node qa_tests/test_chat_polling.cjs
node qa_tests/test_image_preview.cjs
git diff --check
```

集成基线155项通过、0失败、0跳过；A94和B141去重后145个原测试均保留，另加10项集成回归。第三阶段在此基础上完整178项通过，另有三组Node行为检查。不要简单相加双方测试数。完整测试、三会话/四屏宽验收及变更清单见[最终集成验收与交付](docs/最终集成验收与交付.md)和[第三阶段交接](docs/第三阶段_聊天图片与改价通知.md)。

一致备份、增量迁移、30目录补齐、静态收集和回退顺序见[最终公网更新申请与操作方案](docs/最终公网更新申请与操作方案.md)。正式停止写入后用SQLite backup API，配套备份媒体和DPAPI配置，校验完整性和SHA256。优先回退代码，保留新增数据，不能用旧备份覆盖上线后订单及消息。该方案尚待批准。

真实双电脑/手机流程：卖家发布59元商品，买家联系卖家并议价49，卖家改价，买家旧页须重确认，预约→确认→完成；另测取消后重新预约、第三方访问拒绝、上传替换图片，手机流量观察10秒更新及软键盘。真实设备与长期免费额度测试待用户和A同学执行，浏览器尺寸模拟不能代替。

## 2.0 交易与用户主页

消息中心汇总咨询、聊天和预约提醒。交易完成后双方可分别提交评分或留言。公开主页展示经用户选择的资料、在售商品与信誉。可通过顶部的找同学入口搜索昵称或用户名。部署迁移及验证见 [2.0 部署交接](docs/青邻集2.0_部署交接说明.md)。
