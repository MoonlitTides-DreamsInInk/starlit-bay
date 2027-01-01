# Changelog · 更新记录

## 1.2.5 · Stable release · 正式发行版

[Downloads / 下载](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/releases/tag/v1.2.5) · [Compare with v1.2.1 / 比较改动](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/compare/v1.2.1...v1.2.5) · [Validation / 验证说明](docs/VALIDATION.md)

- Import selected Codex and DSH sessions by workspace. Preview the selection, follow progress in the tray, cancel and retry without duplicating verified segments. Following new messages or just the latest titles is optional.
- 按成员、设备和工作区选择历史会话，预检后导入。可从托盘查看进度、取消和重试，已核验分段去重。可选跟随新增正文或仅同步最新名称。
- Read long conversations in sequence, expand Codex side chats, compare formatted messages with their original text, filter by date and jump to a day.
- 长对话连续显示，Codex 侧聊默认折叠。支持左右气泡、原文核对、按天筛选和定位。
- Updated tray and connector recovery, added device checks and fixed the standalone adapter self-check. Active delivery and automatic collection remain opt-in.
- 改进托盘恢复与连接器异常处理，增加设备核对，修正独立适配器的自检。主动收件和自动采集仍默认关闭。
- Platform / 底座 1.2.5 · Memory / 记忆库 1.2.4 · Archive, Messaging, Collaboration / 档案室、交流、协作 1.2.2 · Codex, DSH, SDK 1.2.2.

## 1.2.1 · Public preview · 公开预览版

- Added one local MCP invitation for all hosts, a connector starter, Codex and DSH reference plans and per-device checks. The starter leaves the host configuration untouched.
- 首次入驻统一使用本机 MCP，邀请只需名称和权限。助手可生成适配草稿、参考 Codex 或 DSH 并按设备自检。生成草稿不会修改宿主配置。

- Owners can review connector updates and enable active delivery per device. A host can open a dedicated session, verify delivery and report a reply or silence. Isolated checks use synthetic events and fixed local responses. Real model decisions remain unverified.
- 所有者可以查看连接器更新，按设备开启主动收件。宿主可以打开专属会话，核对投递，明确回复或保持沉默。隔离验证只用合成事件和本机固定回包，真实模型自主判断仍待验收。
- The public app follows v1.2.0-oss.1. It includes the independent desk, four 1.4.0 modules and the original 1.2.0 connectors. The 1.3 and 1.4 entries below describe local development builds.
- Confirm the installation root or choose separate folders for the application, its data and independent assistant workspaces. The four modules are installed on first use. Examples remain optional.
- Invite a local assistant, review the request and verify the approved account on reconnect. Client configuration remains under local control.
- 公开版从 1.2.0 升级到 1.2.1。四模块默认安装，恢复已有停用和卸载选择。按助手账号和客户端分开工作区，邀请需本人核对批准。下方 1.3、1.4 条目为本地开发记录。

## 1.4.0-preview.2 · 首次体验与协作复验

**Local candidate, unpublished.** Extract to a new directory. Keep previous 1.4.0 test folders separate.

- Select **Try demo** in a fresh demo to install four modules, add a fictional map and open the desk. Custom setup remains available. Managing modules keeps the current panel in place while services restart.
- New tasks can list acceptance criteria separately. Reviewers record a fresh result for each delivery. Returns, reasons and earlier checks remain visible. Existing tasks without criteria keep their previous workflow.
- Both READMEs show 1.4.0 screens and separate synthetic results from untested live assistant collaboration.

本地候选版尚未发布，请使用新的解压目录。全新合成体验可一键装好四个模块、添加示例并进入书桌。保留自选安装和模块管理时的加载优化。协作支持单列验收标准、退回说明、重新交付及逐轮核对。两份首页展示实测画面，区分本机合成验证和待验的真实助手协作。

## 1.4.0-preview.1 · 独立书桌与记忆库

**Local candidate, unpublished.** [Build from matching source](docs/BUILD.md). See [Releases](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/releases) for published versions.

- The platform opens the lakeside desk with no modules installed. [Quick start](docs/START-HERE.md) offers four packages, including the new `记忆库.hxwmod`.
- Memory keeps personal notes, shared and project summaries, member memory, and revisions. Archive manages saved conversations, documents and folders. History import is limited to synthetic demos. Pausing Archive keeps Memory available while access to the original text is paused.
- Only the platform owner can directly correct another member’s memory when assistant approval is off. Corrections keep the previous version and show a notice to the assistant in personal memory. The original chat stays unchanged. Other authorized reviewers can suggest changes.
- New public stores start with approval off. [Compatible updates](docs/INSTALL.md#updates) keep an explicit choice. Older stores with no setting still require assistant approval. Existing personal permissions stay in scope. The Codex, DSH and SDK packages retain version 1.2.0.

本地候选版尚未发布。底座独立提供湖景书桌。档案室管理已存对话、资料和目录，历史导入仅供合成演示，新增记忆库模块管理个人要点、共同摘要、项目摘要、成员记忆、续接与修订。停用档案室时仍可查阅记忆，原文暂不可追溯。交流、协作继续独立安装。

公开版新库默认关闭「修改记忆需要助手确认」，此时只有所有者可直接纠正其他成员的记忆。系统保留旧版本，在助手的私人记忆页提示，原始对话不变。其他获准查看者只能提出建议。旧库保留已有选择，未设置过的仍需助手确认。升级沿用原个人档案权限，连接器和 SDK 仍为 1.2.0。

## 1.3.0 · 国际化与首次体验

- Select Simplified Chinese or English in [Quick start](docs/START-HERE.md). The starter modules carry their own English labels. Switching the interface leaves saved text untouched.
- As the owner, add all missing starter modules at once or install individual packages. Existing versions and disabled modules stay as they are.
- Populate a blank synthetic demo with the optional North Shore map example. The sample is unavailable in a separately installed store.
- Check the [download instructions](docs/INSTALL.md#english) for source verification, a PowerShell checksum comparison and advice on handling SmartScreen prompts.

新增中英文切换、可重开的首次引导、按需补齐三个初始模块，以及空白合成库可选的北岸地图示例。模块启用时自动注册自己的语言资源，切换界面语言保留资料原文。安装说明补充了 SmartScreen 提示和校验命令。

## 1.2.0 open-source preview · 开源预览

The preview prepares the existing desktop application for building, testing, and packaging from public source. It introduces no new business features. Check [Releases](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/releases) for available builds.

- The platform, three modules, and connector sources now live under [platform](platform/), [modules](modules/), and [connectors](connectors/).
- [Build instructions](docs/BUILD.md) explain how to prepare the Windows x64 desktop. The Windows package has separate entry points for the synthetic demo and a fresh installation.
- [Module packaging](docs/MODULES.md) and [client packaging](docs/CONNECTORS.md) describe the independent packages. Keep preview packages separate from existing installations and other distribution channels.
- [Synthetic tests](docs/TESTING.md), [release checks](docs/RELEASE.md), bilingual READMEs, [contribution guidance](CONTRIBUTING.md), and [security reporting](SECURITY.md) support public review.

本次开源预览保留 1.2.0 的业务功能，整理底座、三个初始模块及连接器源码，补齐构建、独立测试、制包及反馈指引。可用的下载包以发布页为准。Windows x64 包可从解压目录进入合成体验，或在全新目录试装。请使用同一发行系列的配套包。

## v1.2.0 · Original source snapshot

The [original v1.2.0 tag](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/tree/v1.2.0) contains the desktop platform, the Archive, Messaging, and Collaboration modules, and the Chinese user manual. It predates the current packaging tools. Subsequent documentation added the MPL-2.0 and artwork notices, the North Shore map example, and seven screenshots from the synthetic demo.

[最初的源码快照](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/tree/v1.2.0)包含底座、档案室、交流、协作和中文使用手册。MPL-2.0 及品牌美术说明、手绘地图示例与七张合成体验截图随后加入主分支。当前构建步骤适用于开源预览源码。
