# 安装与退出 · Installation

## 先体验

Windows x64 需要 .NET Framework 4.8 和 Microsoft Edge WebView2 Runtime。缺少组件时，由你决定是否从微软官网安装。压缩包已附程序专用的 Python 和 WebView2 SDK 文件。请选用个人有读写权限的本机固定磁盘，解压路径尽量短，避开系统目录、云同步目录和映射目录。请勿使用保留的 S 盘。

下载后可以在 PowerShell 执行以下命令，将输出与同一次发布的 SHA256SUMS.txt 核对。

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath .\StarlitBay-1.2.0-windows-x64.zip
```

先完整解压，双击「幻星湾.exe」，看到「合成体验」后按「模块管理 → 选择模块包」装入解压目录 packages 下所需模块。体验数据只属于该目录。普通窗口关闭后可从托盘恢复。需要移走解压目录时，请先在托盘正常停服并退出。

## 可选的独立安装

只用合成资料测试。保留所有已有安装与原始资料，不要覆盖其他发行版本。右击托盘正常停服后，在一份新解压的包中运行「安装幻星湾.cmd」。程序不会自动安装或启动任何第三方模型、日常客户端、开机启动项。

| 选项 | 作用 |
| --- | --- |
| 1 | 全新安装，指定一个尚不存在的目录，父目录须已存在 |
| 5 | 全新安装，另选尚不存在的数据目录，两条路径互不包含 |
| 2 | 核验本公开版的安装登记与文件，直接回车结束 |
| 3 | 撤回尚未建库的安装，确认后保留改名的程序目录 |
| 4 | 仅供同一公开发行系列修复和后续升级，先备份核验，再正常停服，禁止跨发行线覆盖 |

核对目标路径，输入 INSTALL 确认。自启动提示直接回车跳过。进入新安装位置打开「幻星湾.exe」，首次建库按屏幕提示自行保管恢复码。不要把恢复码、口令或资料放进反馈。需要模块时从原解压目录选择 .hxwmod 文件。底座、组件和独立客户端可以分别发布，下载前核对所属发行线、版本和校验值。模块卸载保留相关数据。

## 如果遇到问题

- 只看到空工作台时，先检查是否已安装模块。旧的合成项目和私人聊天不会随源码分发。
- 缺 DLL 或核验失败时，保留现场，核对压缩包摘要后在新目录重新解压，勿自行修改校验表。
- 本包未包含双端宿主演练器。助手接入只在隔离的测试工作区使用，日常客户端保持原样。
- 只需试用时不必注册独立安装。公开预览不保证跨版本迁移或由真实模型协商回复。

## English

Use Windows x64 with .NET Framework 4.8 and Microsoft Edge WebView2 Runtime. Compare the ZIP's SHA-256 with the published file list. Extract the entire package to a short writable path on a local fixed disk. The reserved S drive is not supported. Launch **幻星湾.exe** directly to try the demo. In the module manager (模块管理), choose 选择模块包 to install packages from the extracted packages folder.

For an independent, **new** installation, launch **安装幻星湾.cmd**. Use option 1 (data inside the program directory) or 5 (separate, non-overlapping paths). The parent directories must exist, and the target folders must be new. Check the locations and enter INSTALL, then press Enter to skip startup registration. Option 2 verifies the installation. Option 3 withdraws an unused installation before a library has been created. Option 4 is only for the same public distribution line. Never update an unrelated installation with this package. Use fictional data only. Exit via the tray command 正常停服并退出 before maintenance.
