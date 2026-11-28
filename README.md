# ARacing

> 赛车游戏视觉自动驾驶 · 实时识别赛道、弯前制动、完成比赛

**版本：v0.3.0** · **平台：Windows 10/11 x64** · **仓库：https://github.com/Alinyu330/aracing**

ARacing 通过屏幕视觉 + 游戏遥测控制赛车：实时分割路面、拟合参考线、按曲率规划车速，
在弯前提前制动，并通过虚拟 Xbox 360 / DualShock 4 手柄或键盘把控制量发送给游戏。
可视化控制台负责启停、设备诊断和更新检查。当前首个目标是
**Forza Horizon 5**（FH4 同格式兼容；FH6 使用相同 324 字节遥测格式，未实机验证）。

> 仅建议用于单人 / 离线模式。在线模式自动化可能违反游戏规则或触发反作弊，风险自负；
> 本项目不包含任何反作弊规避。

---

## 下载

| 平台 | 文件 | GitHub | 国内加速（gh-proxy） |
|---|---|---|---|
| Windows 安装包 | `ARacing-0.3.0-win64-setup.exe` | [下载](https://github.com/Alinyu330/aracing/releases/download/v0.3.0/ARacing-0.3.0-win64-setup.exe) | [加速下载](https://gh-proxy.com/https://github.com/Alinyu330/aracing/releases/download/v0.3.0/ARacing-0.3.0-win64-setup.exe) |
| Windows 便携版 | `ARacing-0.3.0-win64-portable.zip` | [下载](https://github.com/Alinyu330/aracing/releases/download/v0.3.0/ARacing-0.3.0-win64-portable.zip) | [加速下载](https://gh-proxy.com/https://github.com/Alinyu330/aracing/releases/download/v0.3.0/ARacing-0.3.0-win64-portable.zip) |
| Android 伴侣 App | `ARacing-Companion-0.3.0.apk` | [下载](https://github.com/Alinyu330/aracing/releases/download/v0.3.0/ARacing-Companion-0.3.0.apk) | [加速下载](https://gh-proxy.com/https://github.com/Alinyu330/aracing/releases/download/v0.3.0/ARacing-Companion-0.3.0.apk) |
| 校验文件 | `SHA256SUMS.txt` | [下载](https://github.com/Alinyu330/aracing/releases/download/v0.3.0/SHA256SUMS.txt) | [加速下载](https://gh-proxy.com/https://github.com/Alinyu330/aracing/releases/download/v0.3.0/SHA256SUMS.txt) |

**国内加速说明**

- 上面链接使用 `gh-proxy.com` 公共加速（已验证可访问）；如果失效，可改用
  `https://ghproxy.net/` 或 `https://ghfast.top/`。
- 仍无法下载时，打开 [Releases](https://github.com/Alinyu330/aracing/releases) 页面手动选择资产。
- 加速域名属于社区服务，稳定性不由本项目保证。

**Android 端说明**

`ARacing-Companion-0.3.0.apk` 是只读状态面板：手机与 PC 连同一 Wi-Fi 后，可以查看
速度、目标速度、FPS、路面状态、地图进度和弯前限速。它**不包含安卓端自动驾驶**。
安卓端若要直接控制游戏，需要全新的 MediaProjection + Accessibility 架构，
且很可能被 QQ飞车等游戏的反作弊限制，本版本不做承诺。

---

## v0.3.0 功能

- **可视化控制台**：仪表盘、启动/暂停/停止、运行日志、设备诊断、更新页、关于页。
- **自动检查更新**：启动时检查 `update.json` 与 GitHub Releases；发现新版本只提示，
  由你决定是否打开下载页或国内镜像，不自动安装。
- **输入设备增强**：虚拟 Xbox 360 / DualShock 4；物理手柄/方向盘 SDL 枚举与轴测试；
  虚拟手柄不可用时自动回退键盘。
- **DXGI 高速抓屏**：bettercam 优先，mss 回退；本机 2048×880 区域约 58 fps。
- **路面感知**：Lab 颜色分割、车身两侧自动采样参考色、多带扫描、二次曲线拟合，
  输出横向偏差、航向与曲率。
- **预瞄转向**：按车速自动调整预瞄点，避免高速画龙。
- **弯前制动**：可按赛道地图的速度剖面提前减速；没有地图时使用视觉曲率限速。
- **赛道建图**：从遥测 CSV 自动去重、分圈、闭合检测、重采样、曲率与速度剖面，
  输出 JSON 和速度着色赛道图。
- **Forza 遥测**：支持 FH4/FH5/FH6 的 324 字节包和 311 字节旧包，读取速度、位置、
  档位、圈数等。
- **多输入后端**：虚拟 Xbox 360 / DualShock 4（ViGEmBus，模拟量）+ 键盘扫描码；
  虚拟手柄创建失败时自动回退键盘。
- **安全机制**：窗口锁定、F8 暂停、F9 退出、F10 调试覆盖层、失焦/暂停立即空挡、
  退出强制松油门与方向。
- **调试与记录**：覆盖层显示路面掩码、参考线、控制量与地图状态；CSV 记录遥测/视觉/
  控制量，供后续调参与建图。
- **Android 伴侣**：PC 端只读 HTTP 状态服务，手机端实时查看。

---

## 快速开始（安装包）

1. 下载并运行 `ARacing-0.3.0-win64-setup.exe`，默认安装到当前用户目录，无需管理员权限。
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
- 在赛道中央启动，不要在菜单或草地启动；程序会自动等待 `is_race_on=1`。
- 建议先跑 Rivals / 计时赛：当前版本没有前车避让。

### 可视化控制台

安装包会创建“ARacing 控制台”快捷方式，也可以运行 `ARacing.exe gui`。

- 仪表盘：速度 / 目标速度 / FPS / 遥测 / 路面 / 地图，以及启动、暂停、停止按钮。
- 设备与输入：物理手柄/方向盘枚举、轴数据、键盘映射、按键测试、虚拟手柄测试。
- 更新：检查新版本、查看发布说明、打开下载页或国内镜像。
- 关于：热键、数据目录、免责声明。
- 勾选“仅记录（dry-run）”时只写日志和显示建议，不发送输入，适合采集参考圈。
- 控制台通过本机 HTTP 控制接口启停子进程；暂停/停止接口仅允许本机访问。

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
填入 `perception.road_lab` 或调整 `color_tolerance`。雨夜/雪地/强逆光场景效果会下降。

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
  perception/       路面分割与参考线拟合
  control/          预瞄转向、速度规划、油门刹车
  track.py          赛道建图、定位、弯前制动
  input/            虚拟手柄 / 键盘 / mock
  gui.py            可视化控制台
  devices.py        物理手柄/方向盘枚举
  updater.py        更新检查
  status_server.py  只读状态 + 本机控制
  app.py            主循环、安全机制、日志
  sim.py            合成路况验证
android/            Android 伴侣 App（纯框架 Java，无 Gradle 依赖）
packaging/          PyInstaller/Inno Setup/图标/版本信息
update.json         更新检查清单
tests/              单元与集成测试
```

构建命令：

```powershell
py -3.13 -m unittest discover -s tests
py -3.13 -m PyInstaller --noconfirm --clean aracing.spec
# 需要 Android SDK build-tools 34 与 platform 35：
powershell -ExecutionPolicy Bypass -File android\build_apk.ps1 -RepoSlug Alinyu330/aracing
ISCC.exe packaging\aracing.iss
```

---

## 免责声明

本项目仅供学习、研究与单人/离线游戏使用。自动驾驶可能导致碰撞、失控或比赛失败；
在线模式使用自动化可能违反游戏服务条款或触发反作弊，风险由使用者自行承担。
本项目不提供任何反作弊绕过或规避手段。使用前请先备份存档，并随时准备按 `F8` 接管。

仓库暂未指定开源许可证；如需转载、二次分发或商用，请先联系仓库作者。
