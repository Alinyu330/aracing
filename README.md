# ARacing

> 赛车游戏视觉自动驾驶 · 实时识别赛道与蓝色导航线、弯前制动、完成比赛

**版本：v0.8.0** · **平台：Windows 10/11 x64** · **仓库：https://github.com/Alinyu330/aracing**

**官网：https://aracing.formatforge.asia**（Cloudflare R2 直连下载，国内可访问）

ARacing 通过屏幕视觉 + 游戏遥测控制赛车：实时分割路面、识别蓝色导航线、拟合参考线、
按曲率规划车速，在弯前提前制动，并通过虚拟 Xbox 360 / DualShock 4 手柄或键盘把控制量
发送给游戏。可视化控制台负责启停、设备诊断和更新检查。当前首个目标是
**Forza Horizon 5**（FH4 同格式兼容；FH6 使用相同 324 字节遥测格式，未实机验证）。

> 默认只使用屏幕视觉 + Forza Data Out 遥测。可选内存读取默认关闭；
> 在线模式使用自动化或内存读取可能违反游戏规则或触发反作弊，风险自负；
> 本项目不包含任何反作弊规避。

---

## 下载

| 平台 | 文件 | GitHub | 国内加速（gh-proxy） |
|---|---|---|---|
| Windows 安装包 | `ARacing-0.8.0-win64-setup.exe` | [下载](https://github.com/Alinyu330/aracing/releases/download/v0.8.0/ARacing-0.8.0-win64-setup.exe) | [加速下载](https://gh-proxy.com/https://github.com/Alinyu330/aracing/releases/download/v0.8.0/ARacing-0.8.0-win64-setup.exe) |
| Windows 便携版 | `ARacing-0.8.0-win64-portable.zip` | [下载](https://github.com/Alinyu330/aracing/releases/download/v0.8.0/ARacing-0.8.0-win64-portable.zip) | [加速下载](https://gh-proxy.com/https://github.com/Alinyu330/aracing/releases/download/v0.8.0/ARacing-0.8.0-win64-portable.zip) |
| Android 伴侣 App | `ARacing-Companion-0.8.0.apk` | [下载](https://github.com/Alinyu330/aracing/releases/download/v0.8.0/ARacing-Companion-0.8.0.apk) | [加速下载](https://gh-proxy.com/https://github.com/Alinyu330/aracing/releases/download/v0.8.0/ARacing-Companion-0.8.0.apk) |
| 校验文件 | `SHA256SUMS.txt` | [下载](https://github.com/Alinyu330/aracing/releases/download/v0.8.0/SHA256SUMS.txt) | [加速下载](https://gh-proxy.com/https://github.com/Alinyu330/aracing/releases/download/v0.8.0/SHA256SUMS.txt) |

**官网直连（推荐）**：打开 **https://aracing.formatforge.asia/#download**，
安装包由 Cloudflare R2 提供，支持断点续传与浏览器长缓存，国内可直接访问。

**国内加速说明**

- 上面链接使用 `gh-proxy.com` 公共加速（已验证可访问）；如果失效，可改用
  `https://ghproxy.net/` 或 `https://ghfast.top/`。
- 仍无法下载时，打开 [Releases](https://github.com/Alinyu330/aracing/releases) 页面手动选择资产。
- 加速域名属于社区服务，稳定性不由本项目保证。

**Android 端说明**

`ARacing-Companion-0.8.0.apk` 是只读状态面板：手机与 PC 连同一 Wi-Fi 后，可以查看
速度、目标速度、FPS、路面状态、地图进度和弯前限速。它**不包含安卓端自动驾驶**。
安卓端若要直接控制游戏，需要全新的 MediaProjection + Accessibility 架构，
且很可能被 QQ飞车等游戏的反作弊限制，本版本不做承诺。

---

## v0.8.0 功能

- **软件内更新**：更新页新增“下载并安装”，软件内下载官网安装包、校验 SHA256 并启动安装程序。
- **导航线接管**：`route.require_route` 默认开启，未在地图选点时保持空挡，不抢占驾驶；
  检测到蓝色导航线或小地图路线后才接管。
- **导航线检测增强**：扩大搜索区域、提高亮蓝色阈值区分度、缩小车身排除区，减少漏检。
- **布局修复**：设置页左右栏加宽、复选框与按钮不再截断，历史版本按钮改为两行网格。
- **配置迁移**：旧版用户设置里的导航线参数若未被修改，启动时自动升级为 v0.8.0
  的识别参数，避免旧值覆盖默认值继续漏检；手动改过的值保持不变。
- **内存读取（实验性）**：开启后自动查找 Forza 进程，以 Data Out 速度为参考动态扫描内存，
  锁定速度字段后与遥测融合，降低延迟。设置页开关，默认关闭；在线使用有反作弊风险。
- **控车增强**：加速度前馈预测、横向 G 反馈限速、RPM 红线保护；侧滑补偿可配置
  （默认关闭，需实机校准符号）。
- **遥测动态量**：加速度、yaw rate、横向 G、侧滑角实时计算，仪表盘新增
  “内存数据”“侧滑 / 横向 G”卡片。

- **桌面悬浮窗**：屏幕边缘小条，鼠标靠近自动展开为监控面板；内置自动驾驶开始/停止、
  暂停/恢复，实时显示速度、目标速度、FPS、导航线与遥测；鼠标离开 3 秒后收起并吸附到
  最近的屏幕边缘，可拖动改变位置。设置页开关默认关闭。
- **控制台界面优化**：卡片强调色条与单位标签、顶部状态圆点、按状态变色、按钮分组配色、
  选项栏卡片化与日志区重排。
- **设置持久化**：用户设置保存在 `%USERPROFILE%\.aracing\config.yaml`，更新、回退、
  卸载重装都不会删除；启动时按天备份，设置页保存时再备份一次。
- **配置分层**：`config.default.yaml` 是当前版本基线，用户设置是覆盖层；新版本新增
  字段自动生效，旧版本不认识的字段会被裁剪，避免回退后启动失败。
- **设置页**：可视化修改输入后端、虚拟手柄类型、遥测端口、最高/最低速度、导航线开关、
  融合权重等；支持恢复默认、立即备份、打开用户配置。
- **历史版本安装**：设置页列出历史版本，下载便携包并校验 SHA256，旁路安装到
  `%USERPROFILE%\.aracing\versions\vX.Y.Z`，自动带入该版本支持的当前设置。
- **历史归档**：[history/README.md](history/README.md) 记录各版本功能、修复与已知问题；
  `history/versions.json` 提供安装包直链与校验值，源代码可用 Git tag 回退。
- **安装包迁移**：升级时自动备份旧 `config.yaml` 并复制到用户设置目录。
- **蓝色导航线跟随**：识别游戏目的地产生的蓝色箭头/连线（HSV 分割 + 分带聚类 + 线条拟合），
  路面与导航线同时有效时按 `route.blend` 融合；只看得到导航线时以 `only_speed_kmh`
  继续行驶，不会直接刹停。
- **小地图兜底**：地面导航线和路面都丢失时，用左下角小地图的蓝色路线做弱左右提示，
  低速通过；重新回到路面/导航线后自动恢复。
- **全宽下半屏抓屏**：默认抓取整屏宽度 + 屏幕下方 65%，完整保留前方道路和左下角小地图。
- **路面参考色抗干扰**：新增前方中央采样块，并拒绝色度过高的草地/菜单/天空参考色。
- **可视化控制台**：仪表盘、启动/暂停/停止/重新采样、运行日志、设备诊断、设置、更新、关于。
- **自动检查更新**：启动时检查 `update.json` 与 GitHub Releases；发现新版本后可在更新页
  “下载并安装”（软件内下载、校验 SHA256、启动安装程序），也可打开下载页或国内镜像；
  不会静默自动安装。
- **输入设备增强**：虚拟 Xbox 360 / DualShock 4；物理手柄/方向盘 SDL 枚举与轴测试；
  虚拟手柄不可用时自动回退键盘。
- **DXGI 高速抓屏**：bettercam 优先，mss 回退；本机 2560×1040 区域约 58 fps。
- **路面感知与弯前制动**：Lab 颜色分割、多带扫描、二次曲线拟合；有赛道地图时按速度剖面
  提前减速。
- **赛道建图**：从遥测 CSV 自动去重、分圈、闭合检测、重采样、曲率与速度剖面。
- **Forza 遥测**：支持 FH4/FH5/FH6 的 324 字节包和 311 字节旧包。
- **安全机制**：窗口锁定、F8 暂停、F9 退出、F10 调试覆盖层、失焦/暂停立即空挡。
- **Android 伴侣**：PC 端只读 HTTP 状态服务，手机端实时查看。

---

## 快速开始（安装包）

1. 下载并运行 `ARacing-0.8.0-win64-setup.exe`，默认安装到当前用户目录，无需管理员权限。
2. 建议先运行开始菜单里的 **ARacing 设备自检**，确认抓屏、遥测端口和手柄。
3. 虚拟手柄（Xbox 360 / DualShock 4）需要 [ViGEmBus](https://github.com/nefarius/ViGEmBus/releases)；
   没有驱动时可在 `config.yaml` 中把 `input.backend` 改为 `keyboard`，或保持
   `fallback_to_keyboard: true` 自动回退。
4. 启动游戏并进入赛道，再运行 **ARacing 控制台**。
5. `F8` 暂停/恢复，`F9` 退出，`F10` 显示/关闭调试覆盖层。

### FH5 设置

- 使用第三人称追车视角，窗口模式或无边框窗口；独占全屏可能导致抓屏黑屏。
- 转向辅助调到最低/仿真，避免游戏与算法抢方向；ABS/TCS 可保留。
- **设置 → HUD 与游戏玩法 → 数据输出 (Data Out)**：开启，
  IP 填 `127.0.0.1`，端口 `5300`。若 localhost 不通，填本机局域网 IP
  （监听绑定 `0.0.0.0`，两种都支持）。
- **在游戏地图上设置目的地**：路面出现蓝色导航箭头/连线后，程序会优先沿导航线行驶。
- 在赛道中央启动，不要在菜单或草地启动；程序会自动等待 `is_race_on=1`。
- 建议先跑 Rivals / 计时赛：当前版本没有前车避让。

### 可视化控制台

安装包会创建“ARacing 控制台”快捷方式，也可以运行 `ARacing.exe gui`。

- 仪表盘：速度 / 目标速度 / FPS / 遥测 / 路面 / 导航线 / 小地图 / 地图，以及启动、
  暂停、重新采样、停止按钮。启动时会把 FH5 窗口自动切到前台。
- 设备与输入：物理手柄/方向盘枚举、轴数据、键盘映射、按键测试、虚拟手柄测试。
- 设置：常用驾驶/输入/遥测/导航线参数、桌面悬浮窗开关、设置备份、历史版本安装与启动。
- 桌面悬浮窗（默认关闭）：在“设置”页开启后，屏幕边缘出现小条；鼠标靠近自动展开，
  显示自动驾驶开关、速度/目标速度、FPS、导航线与遥测状态；鼠标离开 3 秒后收起并吸附到
  最近的屏幕边缘，也可以拖动标题栏改变位置。
- 更新：检查新版本、查看发布说明、打开下载页或国内镜像。
- 关于：热键、数据目录、免责声明。
- 勾选“仅记录（dry-run）”时只写日志和显示建议，不发送输入，适合采集参考圈。
- 控制台通过本机 HTTP 控制接口启停子进程；暂停/停止/重新采样接口仅允许本机访问。

### 设置持久化与历史版本

用户设置不再依赖安装目录：

| 内容 | 路径 |
|---|---|
| 用户设置（优先） | `%USERPROFILE%\.aracing\config.yaml` |
| 设置自动备份 | `%USERPROFILE%\.aracing\backups\` |
| 历史版本 | `%USERPROFILE%\.aracing\versions\` |
| 历史安装包 | `%USERPROFILE%\.aracing\downloads\` |

- 启动时自动按天备份用户设置；在“设置”页保存时再备份一次，默认保留最近 20 份。
- 更新或回退版本不会删除用户设置；安装包升级时会先把旧 `config.yaml` 复制到用户目录。
- 历史版本以便携包旁路安装，不覆盖当前版本；启动前按目标版本的配置结构合并当前设置。
- 各版本功能、修复、已知问题与安装包校验值见 [history/README.md](history/README.md)。
- 命令行也可以管理历史版本：

```powershell
py -3.13 -m aracing history list
py -3.13 -m aracing history install 0.3.0 --launch
py -3.13 -m aracing history download --all
```

### 自动检查更新

控制台启动后会自动检查一次，也可以在“更新”页手动检查。更新来源为仓库 `update.json`
与 GitHub Releases；只提示，不自动下载或安装。发现新版本时会显示横幅，由你选择
“打开下载页”“国内镜像”或忽略。CLI 也可以检查：

```powershell
py -3.13 -m aracing update
```

### 手柄 / 方向盘 / 键盘兼容

- 虚拟输出支持 **Xbox 360** 与 **DualShock 4**，在 `config.yaml` 设置 `input.gamepad_type`。
- 物理手柄/方向盘通过 SDL 枚举，设备页会显示名称、轴数、按键数和实时轴数据；
  非 Xbox 手柄（PS、Switch、第三方手柄）通常也会显示为 Joystick。
- 方向盘（G29/G920/T300/Fanatec/Moza 等）通常识别为多轴 Joystick，可用于手动驾驶与设备测试；
  **当前自动驾驶输出仍是虚拟手柄/键盘，不直接读取方向盘转角**。
- 没有 ViGEmBus 或虚拟手柄创建失败时，`fallback_to_keyboard: true` 会自动回退键盘，
  软件仍可运行；也可以把 `input.backend` 改为 `keyboard`。
- 如果设备未被 Windows/SDL 暴露，软件无法凭空识别；设备页会明确显示未检测到。

---

## 从源码运行

需要 Python 3.13（本机命令为 `py -3.13`）。

```powershell
py -3.13 -m pip install -r requirements.txt
py -3.13 -m aracing devices
py -3.13 -m aracing gui
py -3.13 -m aracing run --debug
```

常用命令：

```powershell
py -3.13 -m aracing gui                      # 可视化控制台
py -3.13 -m aracing update                   # 检查新版本
py -3.13 -m aracing simulate                  # 合成路况自检
py -3.13 -m aracing calibrate                 # 保存抓屏区域/参考色标定图
py -3.13 -m aracing run --dry-run --debug     # 手动驾驶，只看建议，不发输入
py -3.13 -m aracing run --debug               # 正式自动驾驶
py -3.13 -m aracing telemetry                 # 只监听遥测
py -3.13 -m aracing track build --log logs/session_xxx.csv
py -3.13 -m aracing track info --map tracks/session_xxx.json
```

---

## 蓝色导航线跟随

FH5 设置目的地后，路面会显示蓝色导航箭头/连线，左下角小地图也会显示蓝色路线。
v0.4.0 会同时使用这两类信息：

1. **地面导航线**：在抓屏画面中做 HSV 蓝色分割，按水平带聚类，连续性和拟合残差共同
   计算置信度，得到前方路线的横向偏差与走向。
2. **融合转向**：路面与导航线同时有效时，按 `route.blend`（默认 `0.85`）偏向导航线；
   如果路面掩码覆盖了超过 65% 的画面（通常说明把草地/景物也算进去了），则只信导航线。
3. **仅导航线**：路面丢失但导航线可见时，以 `route.only_speed_kmh`（默认 60）继续行驶，
   不会直接刹停；导航线置信度越低速度越保守。
4. **小地图兜底**：两者都丢失时，用左下角小地图的蓝色路线给一个弱左右提示，以
   `route.minimap_speed_kmh`（默认 30）低速通过，回到路面/导航线后自动恢复。

调试时按 `F10`：蓝色半透明区域是导航线掩码，蓝线是拟合结果，HUD 的
`ROUTE OK 置信度 / OFF 偏移` 和 `MINI` 表示识别状态。看不到导航线时依次检查：

- 游戏里是否已设置目的地、蓝色箭头是否真的出现在画面中；
- 是否使用第三人称追车视角、窗口/无边框模式；
- 显示器比例或 HUD 缩放变化后，用 `route.ground_crop`、`route.minimap_crop` 调整区域；
- HDR/滤镜导致颜色偏移时，调整 `route.blue_h_min`、`blue_h_max`、`blue_s_min`、`blue_v_min`。

`config.yaml` 示例：

```yaml
route:
  enabled: true
  blue_h_min: 85
  blue_h_max: 135
  blue_s_min: 80
  blue_v_min: 100
  ground_crop: [0.03, 0.01, 0.97, 0.58]
  minimap_crop: [0.0, 0.58, 0.24, 1.0]
  blend: 0.85
  only_speed_kmh: 60
  minimap_speed_kmh: 30
```

---

## 赛道地图与弯前制动

没有地图时，程序只根据当前可见路面控制车速；有地图后，会按参考线上的速度剖面
提前制动，减少入弯过晚或刹车过猛。

1. 用 `run --dry-run --debug` 手动驾驶一圈（建议两圈），程序会写
   `logs/session_*.csv`。
2. 建图：

   ```powershell
   py -3.13 -m aracing track build --log logs/session_xxx.csv
   ```

   默认输出 `tracks/session_xxx.json` 和同名 PNG（红色慢、绿色快）。
3. 编辑 `config.yaml`：

   ```yaml
   track:
     enabled: true
     map: tracks/session_xxx.json
   ```

4. 正常 `run`。覆盖层会显示 `MAP 进度 / 限速 / 定位误差`。

**注意事项**

- 地图与赛道方向绑定；按比赛正常方向采集和行驶。
- 参考圈要完整、避免回放/传送/暂停；程序会自动选最长完整的一圈。
- 参考线来自你的驾驶轨迹，不是最优赛车线；本版本主要收益是弯前制动的一致性。
- 想更激进：建图时调 `--max-lateral-g`、`--accel`、`--brake`、`--max-speed`；
  运行时调 `track.brake_accel_mps2`。

---

## Android 伴侣 App

1. PC 端保持 `companion.enabled: true`（默认开启），端口 `8765`。
2. 手机与 PC 连同一 Wi-Fi；在 PC 上执行 `ipconfig` 查看局域网 IPv4。
3. 安装 APK（允许未知来源），填写 PC IP 和端口，点击连接。
4. 页面显示速度、目标速度、FPS、遥测、路面、模式、地图进度和弯前限速。

状态服务是只读的，不接收控制指令；如果 Windows 防火墙拦截，请允许 Python/ARacing
在专用网络的 8765 端口入站。

---

## 国内下载

GitHub Release 在部分网络下较慢。推荐顺序：

1. README 顶部的 **gh-proxy.com** 加速链接（已验证可访问）。
2. `https://ghproxy.net/` + 原始 GitHub 链接。
3. `https://ghfast.top/` + 原始 GitHub 链接（部分地区可能超时）。
4. 打开 Releases 页面手动下载。

如果所有加速都不可用，可以先把 GitHub 链接复制到浏览器，或使用你已有的下载工具。

---

## 常见问题

**收不到遥测**
确认 FH5 已开启 Data Out、IP/端口正确、已进入比赛/自由驾驶；运行
`py -3.13 -m aracing telemetry` 检查是否收到包。

**虚拟手柄不可用**
安装 ViGEmBus 后重启；或在 `config.yaml` 把 `input.gamepad_type` 改为 `dualshock4`；
`fallback_to_keyboard: true` 会自动回退键盘。如果同时连接了物理手柄，
请断开物理手柄，确保虚拟手柄是 1 号控制器。

**非 Xbox 手柄 / 方向盘识别不到**
在“设备与输入”页点击“刷新设备”；软件通过 SDL 枚举物理设备，方向盘通常显示为多轴 Joystick。
如果设备未被 Windows/SDL 暴露，软件无法识别；键盘与虚拟手柄输出仍可用。

**检查更新失败**
GitHub API 或加速域名在当前网络不可达。可稍后重试，或手动打开
[Releases](https://github.com/Alinyu330/aracing/releases) 下载。

**抓屏全黑**
游戏改成无边框窗口；确认 `capture.monitor` 和 `capture.region` 正确；
运行 `calibrate` 查看抓屏区域。

**路面经常丢失**
确认使用第三人称追车视角；运行 `calibrate` 查看参考块颜色，必要时把参考块 Lab
填入 `perception.road_lab` 或调整 `color_tolerance`。草地/菜单等彩色区域现在会被
参考色色度检查拒绝；雨夜/雪地/强逆光场景效果仍会下降。

**识别不到蓝色导航线**
确认游戏里已经设置目的地；按 `F10` 看 HUD 的 `ROUTE` 与蓝色掩码。若画面里导航线明显
但 `ROUTE` 不是 `OK`，依次调整 `route.blue_*` 阈值和 `route.ground_crop`。分辨率/HUD
缩放变化后，小地图位置变化需要同步调整 `route.minimap_crop`。

**沿导航线方向跑偏**
先确认 `route.blend` 是否过高而路面本身可靠；再到“设备与输入”页确认虚拟手柄方向轴正常。
需要时降低 `route.blend` 或 `route.route_gain`，或点击“重新采样路面”。

**更新/回退后设置丢失**
v0.8.0 起请使用“设置”页保存，设置会写入 `%USERPROFILE%\.aracing\config.yaml`；
更新/回退不会删除。若仍丢失，检查该文件是否存在，以及
`%USERPROFILE%\.aracing\backups\` 中最新的备份。安装旧版本前，应用会把当前设置
合并成该版本兼容的配置。

**历史版本安装失败**
历史版本安装需要网络；程序会依次尝试 GitHub 与 gh-proxy 镜像。若全部失败，
可在“设置 → 历史版本”点击“打开 Releases”手动下载便携包。下载失败或 SHA256
不一致的文件会被自动删除，不会执行。安装目录位于
`%USERPROFILE%\.aracing\versions\`。

**如何回退到旧版本**
在“设置 → 历史版本”选择版本并点击“安装并启动”即可旁路回退；当前版本不受影响。
源代码回退使用 `git checkout v0.3.0`。完整说明见
[history/README.md](history/README.md)。

**地图不生效**
确认 `track.enabled=true`、JSON 路径正确、赛道和方向一致；看覆盖层 `ERR` 是否
超过 `track.max_localization_error_m`。

**手机连不上**
确认同一 Wi-Fi、PC IP 正确、防火墙放行 8765；浏览器打开
`http://<PC-IP>:8765/status` 自测。

**会撞前车吗**
当前没有前车避让，建议 Rivals、计时赛或单车环境。遇到前车请随时 F8 接管。

---

## 版本信息

### v0.8.0

- 软件内更新：下载并安装、SHA256 校验、启动安装程序
- 导航线接管：未选点保持空挡，不抢占控制；检测到导航线后才接管
- 导航线检测增强：扩大搜索区域、亮蓝色阈值、缩小车身排除区
- 设置页布局修复：左右栏加宽、控件完整显示、历史按钮两行
- 旧版导航线配置自动迁移，手动改过的值保留
- 85 个单元/集成测试与合成路况闭环自检

### v0.7.0

- 实验性内存读取：自动查找 Forza 进程，动态扫描并锁定速度字段，与遥测融合
- 控车增强：加速度前馈预测、横向 G 反馈限速、RPM 红线保护
- 侧滑角、yaw rate、横向 G 实时计算；侧滑补偿可配置（默认关闭）
- 仪表盘新增“内存数据”“侧滑 / 横向 G”卡片
- 设置页新增“内存读取（实验性）”开关，默认关闭
- 79 个单元/集成测试与合成路况闭环自检

### v0.6.0

- 桌面悬浮窗：边缘小条，鼠标靠近展开，离开 3 秒吸附最近屏幕边缘
- 悬浮窗内置自动驾驶开始/停止、暂停/恢复，以及速度、目标速度、FPS、导航线、遥测监控
- 设置页新增“桌面悬浮窗”开关，默认关闭，开启后立即生效
- 控制台界面优化：卡片强调色条与单位、状态圆点、按状态变色、按钮分组配色
- 继承 v0.5.0 的设置持久化、配置分层与历史版本回退
- 70 个单元/集成测试与合成路况闭环自检

### v0.5.0

- 设置持久化：用户设置独立存放，更新/回退/重装不丢失，自动备份
- 配置分层与字段裁剪，兼容新旧版本配置
- 设置页：常用参数修改、恢复默认、立即备份
- 历史版本旁路安装：下载、SHA256 校验、兼容配置合并、一键启动
- 仓库新增 `history/` 历史归档与版本清单
- 安装包升级自动迁移旧配置
- 70 个单元/集成测试与合成路况闭环自检

### v0.4.0

- 蓝色导航线跟随：地面蓝色箭头/连线识别与融合转向
- 小地图蓝色路线兜底；仅导航线时低速继续行驶，不刹停
- 抓屏改为全宽 + 屏幕下方 65%，完整保留导航线与小地图
- 路面参考色新增前方中央采样块，拒绝草地/菜单/天空等高色度参考
- 调试覆盖层显示 ROUTE / MINI / REF；控制台新增导航线卡片与“重新采样路面”
- 启动时自动把 FH5 窗口切到前台；无遥测醒目提示
- CSV 新增导航线与小地图字段
- 59 个单元/集成测试与合成路况闭环自检

### v0.3.0

- 可视化控制台（仪表盘、设备、更新、关于）
- 自动检查更新，用户选择是否下载，不自动安装
- 物理手柄/方向盘枚举与轴测试
- DualShock 4 虚拟手柄、ViGEmBus 不可用时回退键盘
- GUI 通过本机控制接口启停/暂停/退出自动驾驶
- 48 个单元/集成测试与合成路况闭环自检

### v0.2.0（首个公开版本）

- 视觉感知 + 预瞄转向 + 曲率限速
- Forza FH4/FH5/FH6 遥测（324B / 311B / Sled）
- 赛道建图、速度剖面、弯前制动
- 虚拟手柄 / 键盘输入
- Windows 安装包、便携版、Android 伴侣 App
- 36 个单元/集成测试与合成路况闭环自检

---

## 项目结构

```text
aracing/
  capture.py        DXGI/mss 抓屏
  telemetry.py      Forza UDP 遥测解析
  perception/       路面分割、蓝色导航线/小地图检测与参考线拟合
  control/          预瞄转向、导航线融合、速度规划、油门刹车
  track.py          赛道建图、定位、弯前制动
  settings_store.py 配置分层、用户设置持久化与备份
  history.py        历史版本下载、校验与旁路安装
  input/            虚拟手柄 / 键盘 / mock
  gui.py            可视化控制台
  floating.py       桌面悬浮窗（悬停展开、边缘吸附）
  game_memory.py    实验性游戏内存读取（自动定位速度字段）
  devices.py        物理手柄/方向盘枚举
  updater.py        更新检查
  status_server.py  只读状态 + 本机控制
  app.py            主循环、安全机制、日志
  sim.py            合成路况验证
history/            历史版本说明、入口配置与校验值
android/            Android 伴侣 App（纯框架 Java，无 Gradle 依赖）
packaging/          PyInstaller/Inno Setup/图标/版本信息
update.json         更新检查清单
tests/              单元与集成测试
```

构建命令：

```powershell
py -3.13 -m unittest discover -s tests
py -3.13 -m PyInstaller --noconfirm --clean aracing.spec
Copy-Item config.yaml,config.default.yaml,README.md -Destination dist\ARacing -Force
Copy-Item packaging\start_autodrive.cmd,packaging\device_check.cmd -Destination dist\ARacing -Force
Copy-Item history -Destination dist\ARacing -Recurse -Force
# 需要 Android SDK build-tools 34 与 platform 35：
powershell -ExecutionPolicy Bypass -File android\build_apk.ps1 -RepoSlug Alinyu330/aracing -Version 0.8.0
ISCC.exe packaging\aracing.iss
```

---

## 免责声明

本项目仅供学习、研究与单人/离线游戏使用。自动驾驶可能导致碰撞、失控或比赛失败；
在线模式使用自动化或内存读取可能违反游戏服务条款或触发反作弊，风险由使用者自行承担。
本项目不提供任何反作弊绕过或规避手段。使用前请先备份存档，并随时准备按 `F8` 接管。

仓库暂未指定开源许可证；如需转载、二次分发或商用，请先联系仓库作者。
