# ARacing v0.3.0

可视化控制台、自动检查更新、输入设备增强。

## 下载

| 平台 | 文件 |
|---|---|
| Windows 安装包 | `ARacing-0.3.0-win64-setup.exe` |
| Windows 便携版 | `ARacing-0.3.0-win64-portable.zip` |
| Android 伴侣 App | `ARacing-Companion-0.3.0.apk` |
| 校验 | `SHA256SUMS.txt` |

国内加速：README 顶部已提供 `gh-proxy.com` 现成链接（已验证可访问），也可改用
`https://ghproxy.net/` 或 `https://ghfast.top/`。

## 新功能

- **可视化控制台**：仪表盘、启动/暂停/停止、运行日志、设备与输入、更新、关于。
- **自动检查更新**：启动时检查 `update.json` 与 GitHub Releases；发现新版本只提示，
  由用户选择打开下载页或国内镜像，不自动安装。
- **输入设备增强**：虚拟 Xbox 360 / DualShock 4；物理手柄与方向盘 SDL 枚举；
  设备页实时显示轴数据；非 Xbox 手柄通常也能识别。
- **键盘回退**：ViGEmBus 不可用或虚拟手柄创建失败时自动回退键盘，软件仍可运行。
- **本机控制接口**：GUI 通过 localhost HTTP 控制暂停/恢复/退出，公网设备不可控制。
- 保留 v0.2.0 的视觉感知、预瞄转向、赛道建图、弯前制动、Android 伴侣状态页。

## 快速开始

1. 运行安装包，打开开始菜单的 **ARacing 控制台**。
2. 建议先执行 **ARacing 设备自检**，确认抓屏、遥测、虚拟手柄和物理设备。
3. FH5：第三人称追车视角、无边框窗口、转向辅助最低、开启 Data Out（端口 5300）。
4. 在赛道上点击“开始自动驾驶”；F8 暂停/恢复，F9 退出，F10 调试覆盖层。
5. 采集参考圈：勾选“仅记录（dry-run）”后手动驾驶，再用 `track build` 建图。

## 已知限制

- 仅有前视局部路线与参考线速度剖面，没有最优赛车线和前车避让；建议 Rivals/计时赛。
- 自动驾驶输出仍是虚拟手柄/键盘，不直接读取物理方向盘转角；方向盘用于识别/测试/手动驾驶。
- 未实现漂移、手刹、氮气等技巧；QQ飞车/WRC 适配器尚未接入。
- Android APK 是只读状态面板，不包含安卓端自动驾驶。
- 雨夜/雪地/强逆光下路面分割会下降；可在 `config.yaml` 调整。
- 在线模式自动化可能违反游戏规则或触发反作弊，本项目不做规避，风险自负。
- 安装包未做商业代码签名，Windows SmartScreen 可能提示；APK 为自签名，需允许未知来源。

## 校验

```powershell
Get-FileHash .\ARacing-0.3.0-win64-setup.exe -Algorithm SHA256
```

完整说明见仓库 README。
