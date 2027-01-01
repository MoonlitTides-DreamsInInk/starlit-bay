# 安装与核验 · Installation and verification

[English](#english) · [核对下载文件 / Verify the ZIP](#sha-256) · [首次使用 / First launch](START-HERE.md)

## 下载前

**1.2.5 公开正式版**　只使用同一个版本的 Windows 程序和校验单。请先用合成数据体验，保留原安装。

本版需要 Windows x64、.NET Framework 4.8 和 [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/)。应用已附专用 Python。只想看书桌、消息和任务，可以直接体验，无需安装助手插件、登录模型账号或设置开机启动。

1. 从[幻星湾官方发布页](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/releases)查找对应的 **1.2.5** 版本，核对地址中的仓库名 `MoonlitTides-DreamsInInk/starlit-bay`。如果还没有该版本，请使用配套源码按[构建说明](BUILD.md)操作，或等待发布。
2. 在同一条发布记录的 **Assets** 中下载 `StarlitBay-1.2.5-windows-x64.zip` 和 `SHA256SUMS.txt`。保留原文件名，放在同一个新目录。GitHub 的 **Source code** 和 **Code → Download ZIP** 提供源码。
3. 在该目录中执行下方的整段[只读核验命令](#sha-256)。只有显示 `SHA-256 OK` 才说明这个 ZIP 与清单中的摘要一致。若文件名、版本、校验结果或下载来源有疑问，请停止，不要解压运行。

### 如果 Windows 显示 SmartScreen 警告

本版的 Windows 程序未做 Authenticode 代码签名。Windows 可能提示无法识别应用或发布者。请先取消，重新核对官方仓库、版本和摘要。即使摘要一致，也只能说明文件与所用清单相符，无法据此确认发布者身份或保证程序安全。来源存疑、系统拦截或设备策略限制时，请停止，向维护者或设备管理员核实，保持安全防护开启。[微软的 SmartScreen 说明](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation)

## English

**1.2.5 public release** · Use the Windows package and checksum list from the same release. Try synthetic data in a fresh directory and keep your existing installation separate.

Use Windows x64 with .NET Framework 4.8 and [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/). The Windows package includes Python. You can try the desk, messaging and project workflow without an assistant plugin, a model account or an installation.

1. Check the exact repository name `MoonlitTides-DreamsInInk/starlit-bay` on the [official Releases page](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/releases). Look for a **1.2.5** release. If it is unavailable, wait for the release or [build from matching source](BUILD.md).
2. From **Assets** on that same release, save `StarlitBay-1.2.5-windows-x64.zip` and `SHA256SUMS.txt` in an empty folder. Keep both filenames unchanged. GitHub's **Source code** links and **Code → Download ZIP** provide source files.
3. Open PowerShell in that folder. Run the entire [read-only check below](#sha-256). Look for `SHA-256 OK`. Stop before extracting or running the program if the source, version or result is uncertain.

### If Windows shows a SmartScreen warning

The Windows executable has no Authenticode signature. Windows may flag an unrecognized app or an unknown publisher. Cancel the prompt and check the repository, release and checksum. Matching hashes establish that the ZIP agrees with the supplied list. They cannot prove publisher identity or guarantee safety. If a warning remains unresolved or device policy blocks the app, stop and consult the maintainer or your administrator. Keep security protections enabled. [Microsoft’s explanation of SmartScreen](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation)

## SHA-256

在下载目录新开 Windows PowerShell 5.1 或 PowerShell 7。以下命令仅核对原始 Windows ZIP，检查清单中是否恰好有一条匹配的记录。它不会运行包内程序。自行构建的 EXE 请按[构建说明](BUILD.md)核验。

Open a new Windows PowerShell 5.1 or PowerShell 7 window in the download folder. This command looks for exactly one checksum for the original Windows ZIP, then checks the archive without running its contents. For a local build, use the [build checks](BUILD.md). See [Microsoft’s Get-FileHash reference](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/get-filehash).

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $zip = 'StarlitBay-1.2.5-windows-x64.zip'
    $lines = @(Get-Content -LiteralPath '.\SHA256SUMS.txt' -ErrorAction Stop |
        Where-Object { $_ -match '^[0-9A-Fa-f]{64}  StarlitBay-1\.2\.5-windows-x64\.zip$' })
    if ($lines.Count -ne 1) { throw 'STOP: expected one matching checksum.' }
    $actual = (Get-FileHash -LiteralPath $zip -Algorithm SHA256 -ErrorAction Stop).Hash
    if ($actual -ne $lines[0].Substring(0, 64)) { throw 'STOP: checksum mismatch.' }
    Write-Output 'SHA-256 OK'
}
```

## 直接体验 · Try the demo

在本机可写的固定盘上用全新目录完整解压，避开保留盘 S、系统目录、云同步目录和映射目录。运行 `幻星湾.exe` 进入合成体验。档案室、记忆库、交流和协作已默认启用。「进入书桌」保持空白，「一键体验」才会添加示例。关闭窗口会收起到托盘，移动文件前先右键选择「正常停服并退出」。

Extract the entire ZIP into a fresh writable local folder outside drive S, system folders and cloud sync. Run `幻星湾.exe` for the demo. All four modules are already enabled. **Open desk** leaves the desk empty. **Try demo** adds optional examples. Choose **Stop service and exit** from the tray before moving files.

## 另设独立安装 · Optional separate installation

先退出体验版，再从新解压的 Windows 包运行 `安装幻星湾.cmd`。可先用虚构资料试装。保留已有安装与数据，切勿覆盖其他发行系列。

Exit the demo. From a fresh extraction, run `安装幻星湾.cmd`. Try fictional data first. Keep the original installation and data. Do not overwrite a different distribution.

**推荐安装**　选择一个根目录，预览 Application、Data 和 Workspaces。**自定义位置** 允许选择三个不同的新目录，可以跨固定盘，不能互相嵌套。浏览时选择上级目录，目标名称可编辑。确认后安装，程序不设置自启动。首次打开安装后的程序时创建测试所有者，恢复码与备份分开保管。库在数据目录下的「单机数据」。建议备份另选磁盘。工作区按账号和客户端类型分开，申请获批后由客户端创建。见[首次入驻](CONNECTORS.md)。

**Recommended** creates Application, Data and Workspaces under one location. **Custom locations** supports three separate new folders, even on different fixed drives. Browse picks a parent. Review the editable destinations before installing. Start the application and create a test owner. The library lives under Data in `单机数据`. Keep the recovery code separate and choose another drive for backups. The installer leaves system startup alone. Each approved assistant client creates an independent workspace. See [Invitations](CONNECTORS.md).

**当前安装与迁移**　选择「更新或修复」时只指定原程序目录。迁移请先核验便携备份，然后在新安装的登录页选择恢复。保留原目录及客户端，核对新库后按需重新绑定设备。便携备份不代替对工作区文件或客户端配置的单独备份。请勿直接移动已登记的目录。

**Updates and relocation** · Select the existing application folder for Update or repair. To relocate a test library, verify a portable backup and restore it into a new installation. Keep the original until verified. Preserve workspace files and client settings separately and reauthorize devices as needed.

### 兼容命令行 · Legacy console

运行 `安装幻星湾.cmd --console` 才会出现以下编号选项。Use `安装幻星湾.cmd --console` for these numbered options.

| 选项 | 作用 | Action |
| --- | --- | --- |
| 1 | 全新安装。指定一个尚不存在的目录，父目录须已存在 | Create a new installation in a new directory under an existing parent. |
| 5 | 全新安装。另选新数据目录，和程序目录互不包含 | Use separate new directories for the program and data. Neither may contain the other. |
| 2 | 核验安装登记与文件 | Verify the registered installation and files. |
| 3 | 撤回未建库的安装，确认后保留改名的程序目录 | Withdraw an unused installation before creating a store. The program folder is renamed and kept. |
| 4 | 仅供同系列安装修复或兼容升级，先备份核验并正常停服 | Repair or update only a compatible installation from the same distribution. Verify your backup and shut down first. |

核对目标路径，输入 `INSTALL` 确认。提示开机启动时直接按回车跳过。进入新安装位置打开 `幻星湾.exe`，用测试账号建库。单独保管恢复码，不要上传恢复码、口令、私人资料或账号配置。模块可从同批次解压目录的 `packages` 中选择。

Check the target paths and enter `INSTALL`. Press Enter at the startup prompt to skip automatic startup. Open `幻星湾.exe` from the new location and create a test account and store. Keep recovery codes separate and private. Reinstall removed modules from the matching `packages` folder.

## Updates

**Test on an isolated copy with fictional data.** Confirm the installer supports the existing version and distribution. Verify a backup, save work and use **Stop service and exit** before a compatible update. Keep the previous packages. A fresh installation is the safer choice when compatibility is unknown.

1. After updating a compatible 1.2.0 or 1.2.1 public installation, sign in as owner. Open **Manage modules** and check the active packages. Platform 1.2.5 ships with Memory 1.2.4, Archive, Messaging and Collaboration 1.2.2 and optional 1.2.2 connectors.
2. Disabled, removed or deliberately rolled-back versions keep their states. If the old combined Archive was disabled or removed, Memory stays off until you choose it. Keep Archive and Memory active to trace original material.
3. Review **Memory → Member memory → Correction settings**. An explicit choice is retained. Older stores with no setting require approval, while new public stores start with it off. Check that existing accounts keep their original permissions. Previously approved assistants can use their existing personal records access. [Connector details](CONNECTORS.md)

**只在隔离副本使用虚构数据验证。** 先核对安装器是否支持原版本与发行系列。确认可升级后，核验备份、保存工作、正常停服退出，保留旧安装包。不能确认兼容性时，另选新目录测试。

1. 从兼容的公开版 1.2.0 或 1.2.1 更新后，以所有者登录，在「模块管理」核对状态。底座 1.2.5 随附记忆库 1.2.4，档案室、交流、协作与可选连接器为 1.2.2。组件独立编号。
2. 已停用、卸载或主动回退的选择会保留。旧版合并的档案室已停用或卸载时，记忆库也不会自动开通。查阅原始出处需要同时启用档案室和记忆库。
3. 核对「记忆库 → 成员记忆 → 纠正设置」。升级保留已有选择，旧库未设置过的仍需助手确认，公开版新库默认关闭。安装模块不会扩大账号权限。已获个人档案授权的助手沿用原授权，详见[连接器说明](CONNECTORS.md)。

## 遇到问题 · Troubleshooting

- 书桌上缺少预期内容时，先打开「模块管理」核对对应模块与启用状态。如果缺少文件或核验失败，请保留原件，核对来源和摘要后换新目录完整解压，勿自行修改校验表。
- If the desk is empty, check the module manager. For missing files or verification failures, keep the original, check the source and digest, then extract the full verified package into a new folder. Leave the checksum list unchanged.
- 客户端在线只代表已连接。真实模型双端自主协作仍待实测。首次使用导入请先备份，在「记忆库 → 成员记忆 → 原始对话」选定成员与已绑定的设备，预检后再确认。自动跟随默认关闭。
- A connected device may be reporting status only. Live, autonomous two-client work remains unverified. Back up first, then open Memory → Member memory → Original conversations to choose a linked device and preview selected history. Automatic collection starts off.
