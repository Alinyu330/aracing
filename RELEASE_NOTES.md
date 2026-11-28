# ARacing v0.5.0

设置持久化、历史版本回退与归档。

官网：**https://aracing.formatforge.asia**（Cloudflare R2 直连下载，国内可访问）

## 下载

| 平台 | 文件 |
|---|---|
| Windows 安装包 | `ARacing-0.5.0-win64-setup.exe` |
| Windows 便携版 | `ARacing-0.5.0-win64-portable.zip` |
| Android 伴侣 App | `ARacing-Companion-0.5.0.apk` |
| 校验 | `SHA256SUMS.txt` |

国内加速：README 顶部已提供 `gh-proxy.com` 现成链接（已验证可访问），也可改用
`https://ghproxy.net/` 或 `https://ghfast.top/`。

## 新增

- **设置持久化**：用户设置保存到 `%USERPROFILE%\.aracing\config.yaml`，
  更新、回退、卸载重装都不会删除；启动时按天备份，保存设置时再备份一次。
- **配置分层**：`config.default.yaml` 是版本基线，用户设置是覆盖层。
  新版本新增字段自动生效，旧版本不认识的字段会被裁剪，回退后不会因未知字段启动失败。
- **控制台“设置”页**：可视化修改输入后端、虚拟手柄类型、遥测端口、最高/最低速度、
  导航线开关、融合权重、仅导航线速度；支持恢复默认、立即备份、打开用户配置。
- **历史版本安装**：设置页列出 v0.2.0 / v0.3.0 / v0.4.0，下载便携包、校验 SHA256、
  解压到 `%USERPROFILE%\.aracing\versions\vX.Y.Z`，并按目标版本配置结构合并当前设置。
  历史版本旁路运行，不覆盖当前安装。
- **历史归档**：新增 `history/` 目录，记录各版本功能、修复、已知问题、安装包直链与
  SHA256；源代码可用 Git tag 回退。
- **安装包迁移**：升级时自动备份旧 `config.yaml`，并在用户设置不存在时复制过去。
- **命令行历史管理**：`history list / install / launch / download / remove`。

## 修复

- 修复更新或回退版本后用户设置被安装包覆盖的问题。
- 修复旧版本读取新版本配置时因未知字段报错的问题（现在按目标版本结构裁剪）。

## 保留的 v0.4.0 修复

- 蓝色导航线跟随（地面箭头/连线 + 小地图兜底）。
- 全宽 + 屏幕下方 65% 抓屏，保留导航线与左下角小地图。
- 路面参考色抗干扰，避免跟随绿色草地/菜单。
- 控制台导航线卡片、重新采样、启动时自动聚焦 FH5。

## 升级说明

- 直接运行安装包覆盖安装即可；旧版 `config.yaml` 会自动迁移到用户设置目录。
- 用户设置路径：`%USERPROFILE%\.aracing\config.yaml`
- 自动备份：`%USERPROFILE%\.aracing\backups\`（保留最近 20 份）
- 历史版本：`%USERPROFILE%\.aracing\versions\`
- 历史安装包缓存：`%USERPROFILE%\.aracing\downloads\`

## 测试

- 70 个单元/集成测试全部通过。
- 使用真实的 v0.3.0 便携包验证了下载缓存、SHA256、解压、兼容配置生成和启动。
- 安装包静默安装/卸载、便携版与 APK 版本均完成核对。

## 已知限制

- 历史版本安装需要网络；下载失败可打开 Releases 手动下载。
- v0.2.0 没有 GUI，旁路启动后是命令行模式。
- 历史版本中手动修改的配置不会自动同步回当前版本。
- 蓝色导航线必须真实出现在画面中；颜色被 HDR 大幅改变时需调整阈值。
- 安装包未做商业代码签名，Windows SmartScreen 可能提示；APK 为自签名。

## 校验

```powershell
Get-FileHash .\ARacing-0.5.0-win64-setup.exe -Algorithm SHA256
```

完整说明见仓库 README 与 `history/README.md`。
