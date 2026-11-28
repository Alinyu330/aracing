# ARacing v0.2.0

首个公开版本：赛车游戏视觉自动驾驶。

## 下载

| 平台 | 文件 |
|---|---|
| Windows 安装包 | `ARacing-0.2.0-win64-setup.exe` |
| Windows 便携版 | `ARacing-0.2.0-win64-portable.zip` |
| Android 伴侣 App | `ARacing-Companion-0.2.0.apk` |
| 校验 | `SHA256SUMS.txt` |

国内加速：把 GitHub 资产链接粘贴到 `https://ghfast.top/`、`https://gh-proxy.com/`
或 `https://ghproxy.net/` 前面。README 已提供现成链接。

## 亮点

- DXGI 抓屏 + 路面分割 + 多带曲线拟合，实时估计横向偏差、航向与曲率
- 车速自适应预瞄转向；曲率限速与弯前制动
- 从遥测 CSV 建赛道参考线与速度剖面，输出 JSON 和速度着色图
- 支持 Forza Horizon 4/5/6 的 324B / 311B / Sled 遥测包
- 虚拟 Xbox 手柄、键盘扫描码双输入后端
- 窗口锁定、热键急停、失焦空挡、退出强制 neutral
- Android 伴侣 App 实时查看速度/目标速度/FPS/地图限速（只读）

## 快速开始

1. 运行安装包，建议先执行开始菜单里的「ARacing 设备自检」。
2. 虚拟手柄需安装 ViGEmBus；没有驱动可用 `keyboard` 后端。
3. FH5：第三人称追车视角、无边框窗口、转向辅助最低、开启 Data Out（端口 5300）。
4. 在赛道上启动，`F8` 暂停/恢复，`F9` 退出，`F10` 调试覆盖层。

## 已知限制

- 仅有前视局部路线与参考线速度剖面，没有最优赛车线与前车避让；建议 Rivals/计时赛。
- 未实现漂移、手刹、氮气等技巧；QQ飞车/WRC 适配器尚未接入。
- Android APK 是只读状态面板，不包含安卓端自动驾驶。
- 雨夜/雪地/强逆光下路面分割会下降；可在 `config.yaml` 调整。
- 在线模式自动化可能违反游戏规则或触发反作弊，本项目不做规避，风险自负。

## 校验

下载后建议校验 SHA256：

```powershell
Get-FileHash .\ARacing-0.2.0-win64-setup.exe -Algorithm SHA256
```

完整说明见仓库 README。
