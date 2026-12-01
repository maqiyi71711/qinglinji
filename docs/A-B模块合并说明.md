# A/B 模块合并说明

A 模块分支为 feature/user-market。本次保留了 main 上已集成的用户、商品、订单和管理员功能。功能分支增加了 30 件演示商品与配图、图片上传组件、幂等初始化和对应测试。

## 部署分支发布后核对

- templates/base.html、templates/home.html、templates/market/、static/style.css 可能同时涉及公共导航、移动布局和数据刷新。合并时保留 B 的适配与刷新，以及 A 的图片组件、模板块、图片尺寸规则和页脚照片署名入口。
- 保留市场页面对 config.settings 正式路由的依赖。合并 config/settings.py 和 config/urls.py 时保留 B 的部署配置、订单路由及静态媒体设置。仓库中的正式配置来自 main。
- qa_tests/seed_demo.py 与 qa_tests/demo_products.py 提供 30 件课程演示商品。保留既有密码、订单、商品状态和用户图片；保持重复执行的行为。demo_assets/products/ 随源码分发，实际媒体由 Django 存储生成。
- 公网源站需要可写、可持久化且可备份的 MEDIA_ROOT，并提供 MEDIA_URL 对应的路径。环境值、数据库和上传目录由部署方维护。参见 [素材和部署说明](../demo_assets/README.md)。

## 集成验证

合并到用于联调的分支后，运行 python manage.py check、python manage.py makemigrations --check --dry-run 和 python manage.py test。再用桌面与移动端核对商品列表、选图和拖拽、发布与替换图片、预约及订单状态刷新，以及公网照片路径和署名页。
