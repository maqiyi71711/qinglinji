# 青邻集课程演示图片

`products/` 中包含 30 张 880 × 660 的实物照片，分别来自 Wikimedia Commons 和通过 Openverse 找到的开放许可来源。照片用于演示同类商品，部分教材版本和物品型号与演示描述不同。所有照片经过缩放、留边及 JPEG 转存，沿用原许可。逐张作者、许可及原图链接见 [照片来源](../static/market/demo-photo-credits.html)。

安装依赖并迁移后，在项目根目录执行：

```powershell
python manage.py migrate
python manage.py shell -c "from qa_tests.seed_demo import seed_demo; seed_demo()"
```

脚本首次创建演示账号时会提示自设密码。再次运行会保留已有密码、商品状态、订单和已有图片，并补齐演示商品缺少的图片。只有与之前的配套插画字节完全一致的演示图片才会升级为真实照片。原版演示商品的默认简述会升级为包含成色、使用情况及出售原因的课程演示描述。

素材随源码分发。初始化脚本通过 Django 存储将 JPEG 写入 `MEDIA_ROOT/products/`，浏览器使用 `Product.image.url`。部署时将 `MEDIA_ROOT` 设为服务进程可写、重启和重新部署后仍保留的目录，并随数据库一起备份。cpolar 应转发同一个网站源站，确保 `MEDIA_URL` 对应路径也能访问。开发时 Django 在 `DEBUG=True` 下提供媒体文件，正式部署需由反向代理或媒体存储提供同一路径。配置公网域名时也请核对 `ALLOWED_HOSTS` 和 HTTPS 表单使用的 `CSRF_TRUSTED_ORIGINS`。本地 `media/` 和 `db.sqlite3` 由 Git 忽略。
