# 青邻集课程演示图片

`products/` 中包含 30 张 880 × 660 的实物照片，分别来自 Wikimedia Commons 和通过 Openverse 找到的开放许可来源。照片用于演示同类商品，部分教材版本和物品型号与演示描述不同。所有照片经过缩放、留边及 JPEG 转存，沿用原许可。逐张作者、许可及原图链接见 [照片来源](../static/market/demo-photo-credits.html)。

安装依赖并迁移后，在项目根目录执行：

```powershell
python manage.py migrate
python manage.py shell -c "from qa_tests.seed_demo import seed_demo; seed_demo()"
```

脚本首次创建演示账号时会提示自设密码。再次运行会保留已有密码、商品状态、价格、名称、说明、订单、聊天和已有图片，只补齐缺失图片。`market.DemoProduct`用稳定slug绑定商品，改名后仍能识别；首次采纳旧八件目录时，必须唯一匹配演示卖家、原名称、原说明、类别和演示校区，歧义项跳过并报告。不会替换用户图片或旧插画。请先执行新增的`market.0002_demoproduct`迁移。

公开演示库只能在获得部署批准后运行`scripts/init_public_demo.ps1`；它保留独立数据库路径保护并由用户本地交互输入缺失账号密码。不要在实际库上运行本地初始化命令。图片文件摘要、大小、来源与许可另见`manifest.json`；许可适用于对应照片，不能将全部照片重新声明为项目代码许可。来源页面包括CC BY、CC BY-SA、CC0及公有领域声明，须保留逐项署名和同许可要求。本轮抽查Commons耳机/键盘和Rawpixel羽毛球来源声明一致；部分Flickr页面无法独立访问，逐张许可目前依据A提供的来源清单，不能声称全部来源已重新独立核实。

素材随源码分发。初始化脚本通过 Django 存储将 JPEG 写入 `MEDIA_ROOT/products/`，浏览器使用 `Product.image.url`。部署时将 `MEDIA_ROOT` 设为服务进程可写、重启和重新部署后仍保留的目录，并随数据库一起备份。cpolar 应转发同一个网站源站，确保 `MEDIA_URL` 对应路径也能访问。开发时 Django 在 `DEBUG=True` 下提供媒体文件，正式部署需由反向代理或媒体存储提供同一路径。配置公网域名时也请核对 `ALLOWED_HOSTS` 和 HTTPS 表单使用的 `CSRF_TRUSTED_ORIGINS`。本地 `media/` 和 `db.sqlite3` 由 Git 忽略。
