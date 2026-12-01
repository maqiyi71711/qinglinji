# 青邻集 A 模块开发与交接

## 本地启动

本机使用仓库内的 `.venv/Scripts/python.exe`，Python 版本为 3.13.7。以下命令在 `D:\qinglinji` 下执行。

```powershell
.\.venv\Scripts\python.exe manage.py migrate --settings=accounts.local_settings
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8001 --settings=accounts.local_settings
```

打开 [本地青邻集](http://127.0.0.1:8001/)。若 8000 空闲，也可把命令中的 8001 改为 8000。临时本地设置继承项目数据库、静态文件及开发媒体配置，并挂载账户路由，启用简体中文和上海时区。团队集成后可使用普通 `manage.py runserver`。

## 页面和操作

| 路径 | 用途 |
| --- | --- |
| `/` | 首页、最新在售商品、快捷分类、校区及关键词搜索 |
| `/products/` | 浏览、搜索、分类、校区、排序和分页 |
| `/products/textbooks/` | 教材专区 |
| `/products/<id>/` | 商品详情、公开状态和预约入口 |
| `/accounts/register/` | 注册，成功后自动登录并进入个人中心 |
| `/accounts/login/` | 登录并返回原访问页，默认回首页 |
| `/accounts/logout/` | 从导航退出，仅 POST |
| `/accounts/profile/` | 个人中心、商品管理和账户设置 |
| `/accounts/profile/edit/` | 编辑显示姓名和邮箱 |
| `/accounts/password/change/` | 验证原密码并修改密码，继续保留当前会话 |
| `/products/new/` | 登录后发布商品，支持图片预览 |
| `/products/mine/` | 查看自己的商品和所有状态 |
| `/products/<id>/edit/` | 编辑自己在售或下架的商品 |
| `/products/<id>/off-shelf/` | 下架自己的在售商品，仅 POST |
| `/products/<id>/relist/` | 重新上架自己已下架的商品，仅 POST |

商品图片可选，允许扩展名与实际格式相符的 JPEG、PNG、WebP，单张最多 5 MB、2000 万像素。校区沿用现有自由文本字段，公开筛选选项来自数据库。商品发布时由服务端设置卖家和在售状态。下架商品仅卖家可查看详情，已售商品保留只读详情，预订中商品可在列表浏览。已预订或已售出时拒绝卖家编辑和状态变更。替换或清除商品图片后，旧文件会保留在媒体目录，以兼容历史文件引用。

## 演示数据

```powershell
.\.venv\Scripts\python.exe manage.py shell --settings=accounts.local_settings -c "from qa_tests.seed_demo import seed_demo; seed_demo()"
```

已有同名用户、密码、商品和状态会被保留。首次创建演示用户时，根据终端提示设置密码。脚本提供 `seller_demo`、`buyer_demo`、`buyer_test` 和 8 件演示商品。图片上传可通过卖家发布页面演示。

## B 模块集成

在 `config/urls.py` 已有的 `urlpatterns` 添加账户路由，并在实现订单 URLConf 后添加订单路由。该文件已经导入 `include`。现有 `market.urls_catalog` 已包含浏览与卖家管理路径。

```python
path("accounts/", include("accounts.urls")),
path("orders/", include("orders.urls")),
```

建议在公共设置中指定统一的登录路径、中文和上海时区。A 模块本地设置已采用这些值。

```python
LOGIN_URL = "accounts:login"
LANGUAGE_CODE = "zh-hans"
TIME_ZONE = "Asia/Shanghai"
```

订单路由建议使用 `app_name = "orders"`。详情页优先反查 `orders:create`，并传入商品 ID。公共导航和个人中心优先反查 `orders:list`。采用其他名称时，只要约定地址可解析，入口也会启用。

| 订单接口 | 地址 |
| --- | --- |
| 创建或显示预约表单 | `/orders/create/<product_id>/` |
| 订单中心 | `/orders/` |
| 订单详情 | `/orders/<id>/` |

订单流程负责 `ON_SALE → RESERVED → SOLD`，以及合法取消后的 `RESERVED → ON_SALE`。创建订单时应重新核验当前商品状态和买卖双方身份，并在同一事务中处理订单与商品状态。A 模块的卖家更新按数据库当前状态执行。订单页面可继承 `base.html` 并使用 `title`、`content`、`extra_css`、`extra_js`。当前订单路由尚未挂载，预约页显示暂未开放。

## 文件及职责

| 文件 | 用途 |
| --- | --- |
| `accounts/forms.py`、`accounts/views.py`、`accounts/urls.py` | Django 认证、中文表单、资料修改、密码修改和账户路由 |
| `accounts/local_settings.py`、`accounts/local_urls.py` | 本地预览和独立账户路由 |
| `accounts/tests.py` | 账户、会话、跳转、CSRF 和密码测试 |
| `market/forms.py`、`market/views_manage.py` | 商品表单、图片和价格校验、卖家权限及状态转换 |
| `market/urls_catalog.py`、`market/views_catalog.py` | 接入商品管理路由和首页校区选项，保留现有公开查询 |
| `market/templatetags/__init__.py`、`market/templatetags/market_links.py` | 注册模板标签，解析可用的订单链接 |
| `market/tests_manage.py` | 发布上传、所有权、状态、CSRF 及订单入口测试 |
| `templates/base.html`、`templates/home.html` | 公共导航、页脚和首页 |
| `templates/accounts/_fields.html`、`login.html`、`register.html`、`form.html`、`profile.html` | 表单字段、登录注册、账户设置和个人中心 |
| `templates/market/list.html`、`detail.html`、`_product_card.html`、`_product_image.html`、`_pagination.html` | 浏览、详情、商品卡片、图片占位和分页 |
| `templates/market/manage/form.html`、`mine.html`、`conflict.html` | 发布及编辑、我的商品、状态冲突 |
| `static/style.css`、`static/market/image-preview.js` | 响应式公共样式及发布前图片预览 |
| `docs/A模块开发与交接说明.md` | 本文 |

## 验证和提交

- 原有 34 项测试与新增 22 项测试全部通过。新增测试使用测试数据库和临时媒体目录。
- Django 系统检查及迁移检查通过。浏览器验证了首页在 1440、768、390、320 像素视口下的横向布局，以及手机端商品列表、教材专区、注册页面、搜索提交和匿名发布跳转。认证后的页面和图片上传由 Django 测试覆盖，实际浏览器图片预览和交易链路尚待联调。
- 基线为从 `origin/main` 快进得到的 `b521129`，本地开发分支为 `feature/user-market`。使用 `git log -1 --oneline` 查看交付提交。

```powershell
.\.venv\Scripts\python.exe manage.py check --settings=accounts.local_settings
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py test
git status --short --branch
git diff --check
```

得到推送批准后，先确认工作区及远端差异，再推送功能分支。在 GitHub 上选择 `main` 为 base，`feature/user-market` 为 compare，创建 Pull Request 供两位同学审阅。

```powershell
git fetch origin
git log --oneline --left-right origin/feature/user-market...HEAD
git diff --stat origin/main...HEAD
git push -u origin feature/user-market
```
