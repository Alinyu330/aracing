# ARacing 官网（Cloudflare Worker + 静态资源 + R2）

线上地址：**https://aracing.formatforge.asia**

一个单 Worker 部署：静态页面由 Workers Static Assets 提供，安装包从 R2 流式下载，
支持 `Range` 断点续传、长缓存和 SHA256 校验。

`*.workers.dev` 在中国大陆被 DNS 污染且连接超时，因此线上使用自有域名的自定义域
（`aracing.formatforge.asia`），页面与下载均走该域名。

## 结构

```text
web/
  wrangler.jsonc       Worker 配置（自定义域 + 静态资源 + R2 绑定）
  worker.js            /download/* 下载处理、Range、缓存头；/admin/upload 发布上传
  public/              页面、样式、脚本、截图、robots.txt、sitemap.xml
  test/                Worker 单元测试（node --test）
  deploy.ps1           部署 Worker、上传安装包
```

## 本地预览

```powershell
# 静态页面（/download 会 404，页面会自动回退到 GitHub 链接）
py -3.13 -m http.server 8765 -d web/public

# Worker 单元测试
cd web
npm test

# Worker 本地开发（需要 R2 本地数据；未上传时会返回 404）
npx wrangler dev
```

## 部署

```powershell
# 一次性：登录 Cloudflare
npx wrangler login

# 一次性：设置发布上传口令（生成随机串存到用户目录，不要提交到仓库）
# 把内容同时写进 %USERPROFILE%\.aracing\upload-token.txt 和 Worker Secret UPLOAD_TOKEN
npx wrangler secret put UPLOAD_TOKEN --config web\wrangler.jsonc

# 每次发版
powershell -ExecutionPolicy Bypass -File web\deploy.ps1 -Version 0.6.0
```

脚本会：

1. 创建 `aracing-releases` R2 桶（已存在则跳过）；
2. 部署 Worker 与 `public/` 静态页面到 `aracing.formatforge.asia`；
3. 通过 `PUT /admin/upload?key=...` 把安装包直接流式写入 R2。

> 直接 `wrangler r2 object put` 上传 60 MB+ 文件在这些网络下只有约 60 KB/s；
> 改走 Worker 上传可达到约 2 MB/s。`/admin/upload` 需要
> `Authorization: Bearer <UPLOAD_TOKEN>`，未配置该 Secret 时始终返回 401。

## 验证

```powershell
curl.exe -I https://aracing.formatforge.asia/download/setup
curl.exe -I -H "Range: bytes=0-1023" https://aracing.formatforge.asia/download/setup
curl.exe https://aracing.formatforge.asia/health
```

应分别返回 `200`、`206`（带 `Content-Range` 与 `Accept-Ranges: bytes`）和
`{"ok":true,...}`。

## 下载链接

- `/download/setup` → 当前版本 Windows 安装包
- `/download/portable` → 便携版 ZIP
- `/download/apk` → Android 伴侣 APK
- `/download/SHA256SUMS.txt` → 校验值
- `/download/<完整文件名>` 也可以直接访问

## 国内访问与速度

- 页面：自定义域解析到 Cloudflare 边缘，国内实测首屏 1–2s 可打开。
- 下载：R2 经 Worker 流式输出，按 ISP 路由到香港/洛杉矶等边缘节点，速度随线路波动；
  支持断点续传，浏览器中断后再次点击会续传。
- 页面同时保留 `gh-proxy.com`、`ghproxy.net` 与 GitHub Releases 备用链接，
  `/download/*` 不可用时会自动回退。
- 需要更稳的大陆速度，可在 Cloudflare 绑定已备案域名并接入中国大陆网络（需 Enterprise），
  或把安装包同步到国内对象存储做镜像。

## 版本更新

发布新版本后，需要同步：

1. `worker.js` 顶部的 `VERSION`；
2. `public/index.html` 中的下载文案、版本号、文件大小与 SHA256；
3. `public/assets/` 截图（可选）；
4. 重新执行 `deploy.ps1 -Version <新版本>`。
