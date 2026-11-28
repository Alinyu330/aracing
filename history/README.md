# ARacing 历史版本归档

本目录用于长期保留 ARacing 的历史版本信息，便于随时回退和排查问题。
`versions.json` 只收录**当前版本之前**的版本；当前版本的功能见仓库 README 与
对应 Release 说明。

## 回退方式

### 1. 应用内回退（推荐，不需要 Git）

打开 **ARacing 控制台 → 设置 → 历史版本**：

1. 在列表中选择目标版本；
2. 点击“安装并启动所选版本”；
3. 程序会下载对应版本的便携包，校验 SHA256，解压到
   `%USERPROFILE%\.aracing\versions\vX.Y.Z\`；
4. 按该版本的配置结构合并当前设置，生成兼容的 `config.yaml`；
5. 启动该版本，当前安装版本不受影响。

历史版本采用旁路安装，不会覆盖当前版本；回退后想再切回新版本，直接启动原来的
ARacing 即可。v0.2.0 没有 GUI，安装后会以 `run --debug` 命令行方式启动。

### 2. 源代码回退

```powershell
git fetch --tags
git checkout v0.3.0        # 切到任意历史版本
py -3.13 -m aracing gui
```

查看所有版本：

```powershell
git tag --list --sort=version:refname
```

### 3. 手动安装历史包

在 [Releases](https://github.com/Alinyu330/aracing/releases) 下载对应版本的
便携版 ZIP，解压后运行 `ARacing.exe gui`。若要保留当前设置，把
`%USERPROFILE%\.aracing\config.yaml` 中该版本支持的字段复制到解压目录的
`config.yaml`，或直接使用应用内回退功能自动生成。

## 安装包归档说明

历史安装包体积较大（单个 53–93 MB），直接写入 Git 会让每次克隆都下载数百 MB。
因此安装包作为 **GitHub Release 资产**随仓库长期保留；本目录用
`versions.json` 与 `checksums/` 记录每个版本的下载直链、大小和 SHA256，
应用内历史版本安装会逐项校验，避免下载被篡改或用错版本。

如需离线备份，可执行：

```powershell
py -3.13 -m aracing history download --all
```

安装包会下载到 `%USERPROFILE%\.aracing\downloads\`。

## 版本历史

### v0.5.0（当前版本）

**新增**

- 设置持久化：用户设置保存在 `%USERPROFILE%\.aracing\config.yaml`，更新、回退、
  卸载重装都不会删除；启动时自动按天备份，设置页保存时再备份一次。
- 配置分层：`config.default.yaml` 作为版本基线，用户设置作为覆盖层；新版本新增字段
  自动生效，旧版本不认识的字段会被忽略。
- 控制台新增“设置”页：常用驾驶/输入/遥测/导航线参数可视化修改、立即备份、恢复默认。
- 历史版本安装：在设置页选择版本后自动下载便携包、校验 SHA256、旁路安装到
  `%USERPROFILE%\.aracing\versions\vX.Y.Z`，并按该版本配置结构合并当前设置。
- 历史版本说明、直链与校验值归档在 `history/`，源代码回退使用 Git tag。
- 安装包升级时自动备份旧 `config.yaml` 并迁移到用户设置目录。
- 新增 11 项设置分层/历史版本测试，全部 70 个测试通过。

**修复**

- 修复更新/回退版本后用户设置被安装包覆盖的问题。
- 修复旧版本无法读取新版本配置字段（现在会裁剪到目标版本结构）。

### v0.4.0（2026-11-28）

**新增**

- 蓝色导航线跟随：地面蓝色箭头/连线识别 + 小地图蓝色路线兜底。
- 路面与导航线融合转向；只有导航线时 60 km/h 继续行驶，不刹停。
- 抓屏改为全宽 + 屏幕下方 65%，完整保留导航线与左下角小地图。
- 调试覆盖层新增 `ROUTE` / `MINI` / `REF`；CSV 新增导航线字段。
- 控制台新增导航线/小地图卡片、“重新采样路面”、启动时自动聚焦 FH5。

**修复**

- 修复设置目的地后无法识别导航线、无法沿路线行驶。
- 修复路面参考色采到草地/绿色菜单，导致拟合跟着绿色景物走。
- 修复抓屏区域漏掉左下角小地图。

**已知限制**

- 设置仍随安装包覆盖，更新后可能丢失手动修改。
- 暂不支持在界面内回退到历史版本。

### v0.3.0（2026-11-28）

**新增**

- 可视化控制台：仪表盘、启动/暂停/停止、日志、设备、更新、关于。
- 启动时自动检查更新，只提示，由用户选择是否打开下载页。
- 虚拟 Xbox 360 / DualShock 4；物理手柄/方向盘 SDL 枚举与轴测试。
- 虚拟手柄创建失败时自动回退键盘。
- GUI 通过 localhost HTTP 控制暂停/恢复/退出。

**已知限制**

- 仍未识别蓝色导航线；默认抓屏区域不包含小地图。

### v0.2.0（2026-11-28，首个公开版本）

**新增**

- 路面视觉识别、预瞄转向、曲率限速。
- Forza FH4/FH5/FH6 遥测（324B / 311B）。
- 赛道建图、速度剖面、弯前制动。
- 虚拟手柄 / 键盘输入。
- Windows 安装包、便携版、Android 伴侣 App。

**已知限制**

- 无 GUI，只能命令行运行。
- 默认只抓屏幕下方中央区域，不支持蓝色导航线跟随。

## 设置数据位置

从 v0.5.0 起，用户设置与历史版本数据保存在用户目录，更新或回退版本都不会删除：

| 内容 | 路径 |
|---|---|
| 用户设置（优先） | `%USERPROFILE%\.aracing\config.yaml` |
| 设置自动备份 | `%USERPROFILE%\.aracing\backups\` |
| 历史版本 | `%USERPROFILE%\.aracing\versions\` |
| 历史安装包下载 | `%USERPROFILE%\.aracing\downloads\` |
| GUI 偏好 | `%USERPROFILE%\.aracing\gui_settings.json` |

升级安装时，安装程序会把旧版 `config.yaml` 复制到用户设置目录；新版启动后以
`config.default.yaml` 为基线、用户设置为覆盖，自动补齐新增字段。

## 校验文件

每个版本的 SHA256 位于 `checksums/vX.Y.Z.txt`，机器可读的下载信息位于
`versions.json`。校验示例：

```powershell
Get-FileHash .\ARacing-0.4.0-win64-portable.zip -Algorithm SHA256
```
