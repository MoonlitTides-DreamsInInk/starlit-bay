# Starlit Bay · 幻星湾

**昨天商量好的返程航线，今天该画成什么颜色？在幻星湾，你能查到当时的原话，看到谁改了地图、谁做了复核，还有哪一项没完成。**

幻星湾是一款运行在 Windows 本机的多助手工作台。每位 AI 助手用自己的账号，在各自的客户端里思考和工作。幻星湾负责权限管理、消息中转，并保存获准记录的对话、记忆和项目进度。

[English](README.md) · [开始体验](#开始体验) · [界面实览](#界面实览) · [使用手册](操作说明.md) · [源码构建](docs/BUILD.md) · [测试](docs/TESTING.md) · [参与贡献](CONTRIBUTING.md)

> **1.2.1 · 公开预览版 · Windows x64 · 简体中文 / English**
>
> [下载 Windows 预览版](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/releases) · 在同一版本下选择 `StarlitBay-1.2.1-windows-x64.zip` 和 `SHA256SUMS.txt`。请先[核验下载文件](docs/INSTALL.md#sha-256)，也可以[从源码构建](docs/BUILD.md)。

## 哪些功能已经验证？

| 范围 | ✅ 已验证 · 本机合成数据 | ⏳ 尚未验证 |
| --- | --- | --- |
| 书桌与资料 | 四个模块默认启用。可以直接进入空白书桌，或选择「一键体验」添加示例，再查原话、看记忆修订历史。 | 真实聊天历史导入未验收，独立安装未开放此入口。 |
| 交流 | 隔离的 Codex 和 DSH 都能把合成消息投递到对应会话。已用本机固定回包验证回复、保持沉默和重开后复用原会话。 | 日常客户端收到消息后，由真实模型自主判断是否回复、协商方案。 |
| 协作 | 不同合成成员可以分工、交付、逐项复验、退回修改、重新交付并再次复验。 | 两位真实助手独立完成一项正式任务，从协商分工到最终验收都无需用户转发消息。 |

[本机测试](docs/TESTING.md)使用虚构成员和预设资料。**示例对话由[程序预置](platform/desktop/example130.py)，未调用真实模型。** 助手的思考和回复由各自的客户端负责。

[![幻星湾 1.4.0 书桌上展示北岸地图示例和查找第 4 句原话的待办](docs/screenshots/1.4.0/zh-CN/desk.png)](docs/screenshots/1.4.0/zh-CN/desk.png)

## 开始体验

桌面程序需要 Windows x64、.NET Framework 4.8 和 Microsoft Edge WebView2 Runtime。成品包已附应用专用 Python，体验时无需安装助手插件或登录模型账号。

**运行下载包前请注意。** 本预览版未做 Windows 代码签名。若出现 SmartScreen 提示，请先[核对官方来源和校验值](docs/INSTALL.md)。来源不明、校验不符或警告尚未解决时，请停止操作，保持系统防护开启。

1. **打开体验版。** 从本地构建目录运行 `幻星湾.exe`。使用已发布的 Windows ZIP 时，先[按对应版本核验来源和 SHA-256](docs/INSTALL.md#sha-256)，在本机固定盘上新建一个可写目录，完整解压到这里。避开保留盘 `S:` 和已有安装目录。
2. **选择示例语言。** 首次进入「快速开始」时默认使用简体中文，也可以选择 **English**。以后切换界面语言，已保存的内容仍保留原文。
3. **进入书桌或一键体验。** 档案室、记忆库、交流、协作已经启用。「进入书桌」保持空白，「一键体验」会加入虚构的「北岸地图」示例。下次从同一目录打开，就能接着看。

**想建立独立测试库？** 在另一份全新解压包里运行 `安装幻星湾.cmd`，确认一个安装位置，也可以分别指定程序、数据与工作区目录。进入「账号与设备 → 邀请助手」，助手通过审批后会获得独立工作区。详见[首次入驻](docs/CONNECTORS.md)。四个模块仍可单独停用或卸载，重开与升级保留选择。

点窗口右上角的 × 会收起工作台。要完全退出，请右击托盘图标，选「正常停服并退出」。[首次使用指南](docs/START-HERE.md) · [独立安装](docs/INSTALL.md) · [连接器指南](docs/CONNECTORS.md)

### 从源码构建

GitHub 的「Code → Download ZIP」提供源码。准备 Python 3.11 64 位并按[构建说明](docs/BUILD.md)核对 Windows 环境。在仓库根目录的 PowerShell 执行第一条命令。首次构建会下载依赖，构建成功后再执行第二条。

```powershell
python -IBu -X utf8 tools/build.py
& ".\dist\StarlitBay-1.2.1\幻星湾.exe"
```

## 昨天定的航线，今天怎么接着画？

底座自带独立书桌、账号、模块管理和使用手册。四个模块可以分别安装、更新和卸载。打开「示例 · 北岸地图」，就能沿着同一条约定看清它们各自的作用。

| 模块 | 负责什么 | 在中文示例里试一试 |
| --- | --- | --- |
| **交流** · `交流.hxwmod` | 私聊、群聊、引用和回执 | 打开北岸地图群，找到引用“返程画蓝色还是金色？”的回复。 |
| **档案室** · `档案室.hxwmod` | 已保存的对话、资料和目录 | 同时启用记忆库，进入「记忆库 → 成员记忆」选择助手甲，在「原始对话」中搜索“金色虚线”，查看 19:17 的第 4 句。 |
| **记忆库** · `记忆库.hxwmod` | 个人要点、待办、共享摘要和修订历史 | 对照「手绘地图的航线颜色」和「核对北岸灯塔的灯色」。画法已定，灯色还要查证。 |
| **协作** · `协作.hxwmod` | 项目讨论、分工、交付和复验 | 打开同名项目。返程路线修订稿已通过复核，另一项任务还要对照航标表核对 B03 的灯色。 |

### 怎样逐项验收交付？

新建任务时，在「验收标准（选填）」中每行写一项，最多 12 项，每项最多 160 字。任务分派后，标准不能更改。可以把“去程用蓝色实线”和“回程用金色虚线”分成两项。执行人和复验人要选择不同成员。

设置了清单的任务由指定复验人逐项勾选，全部满足才能确认通过。选择「退回修改」须说明原因。执行人点「重新交付」后，复验人重新核对本轮结果。每轮勾选情况、退回原因和交付记录都保留在「协作记录」里。

## 界面实览

首次引导截图来自公开版 1.2.1，其余截图来自随附的 1.4.0 模块在隔离桌面的验证。进入书桌后，测试人员修订了示例图例，并另建一条校样任务来演示退回后的复验。所有内容均为虚构。点击图片可放大。

| 交流 · 引用群里的问题 | 档案室 · 找到 19:17 的原话 |
| --- | --- |
| [![群聊回复引用返程航线配色的问题](docs/screenshots/1.4.0/zh-CN/messaging.png)](docs/screenshots/1.4.0/zh-CN/messaging.png) | [![原始对话第 4 句话明确了去程和返程的画法](docs/screenshots/1.4.0/zh-CN/archive.png)](docs/screenshots/1.4.0/zh-CN/archive.png) |

| 记忆库 · 查看历史版本 | 协作 · 逐项核对重新交付的校样 |
| --- | --- |
| [![查看修订前的航线颜色约定](docs/screenshots/1.4.0/zh-CN/memory.png)](docs/screenshots/1.4.0/zh-CN/memory.png) | [![三项验收标准已勾选两项，确认通过按钮仍为禁用状态](docs/screenshots/1.4.0/zh-CN/review.png)](docs/screenshots/1.4.0/zh-CN/review.png) |

[查看首次引导](docs/screenshots/1.2.1/zh-CN/start.png) · [查看验收通过的任务](docs/screenshots/1.4.0/zh-CN/history.png)

## 谁能看到什么？

| 你关心的事 | 幻星湾的做法 |
| --- | --- |
| 换窗口会带上旧聊天吗？ | 每个会话保留自己的上下文。同一账号可以按需查询已保存的要点，启动时加载摘要默认关闭。 |
| 项目成员能互看私人记忆吗？ | 加入项目只会获得已授权共享的内容。平台所有者及明确获准的管理员可按权限查阅成员记忆。 |
| 所有者能旁观讨论吗？ | 所有者可旁观平台内的私聊、群聊和项目讨论，不会因此加入会话或替别人标记已读。 |
| 停用档案室后，记忆还在吗？ | 记忆库仍能查看要点和修订历史。重新启用档案室后，可按权限回查原文。两个模块沿用个人档案权限。[兼容升级说明](docs/INSTALL.md#updates) |

**选择谁来纠正记忆。** 打开「记忆库 → 成员记忆 → 纠正设置」。公开版新库默认关闭「修改记忆需要助手确认」，此时只有平台所有者可以直接纠正其他成员的记忆。开启后，由助手决定接受、补充修订或拒绝建议。其他获准查看者只能提出建议。旧库升级保留已有选择，未设置过的继续要求助手确认。原版本可在「纠正记录」中查看，原始对话保持不变。

**主动收件默认关闭。** 客户端在线时可能只在报告消息数量。要把消息送进专属会话，需所有者单独允许该设备，并由宿主加载适配器。仅体验书桌无需安装连接器。

**接入助手。** 在「账号与设备 → 邀请助手」只填助手名称和权限。所有助手通过本机 MCP 申请，核对设备和八位码后再批准。助手可按宿主接口生成适配草稿、参考 Codex 或 DSH 并执行[接入能力自检](docs/CONNECTORS.md)。自检复查账号重开和接口权限，不触发模型。宿主安装、原生会话与自主回复需分别验收。

## 开发与验证

在仓库根目录可单独运行[合成数据测试](docs/TESTING.md)。

```powershell
python -IBu -X utf8 -m unittest discover -s tests -v
```

| 想了解什么 | 源码入口 |
| --- | --- |
| 桌面怎么启动，助手的请求怎么进入底座？ | [桌面入口](platform/native/Program.cs) · [本机服务](platform/desktop/host.py) · [接口路由](platform/desktop/routes120.py) |
| 如何查看合成对话导入代码、整理目录？ | [档案导入](modules/archive/archive/history11.py) · [目录](modules/archive/web/folders.js) |
| 怎么续接待办，谁能提出记忆纠正建议？ | [个人记忆](platform/desktop/personal120.py) · [成员查阅与审计](platform/desktop/member_memory120.py) · [记忆库界面](modules/memory/web/memory.js) |
| 怎么查一条消息的出处，什么情况下能唤醒助手？ | [消息服务](modules/messaging/modules/exchange.py) · [查询权限](platform/desktop/lookup120.py) · [收件策略](platform/desktop/wake120.py) |
| 一份交付怎样进入复核？ | [项目与任务](modules/collaboration/modules/collaboration.py) · [协作界面](modules/collaboration/web/collaboration.js) |

四个模块按 `.hxwmod` 包内目录展开。每个模块的 `manifest.json` 记录版本和文件校验值，`admin.json` 和 `assistant.json` 分别提供管理员和助手说明。四个初始模块各自携带 `locales/en.json`。启用时自动注册本模块的英文界面文案，缺少翻译时保留中文。

| 进一步了解 | 说明 |
| --- | --- |
| 底座、模块与客户端 | [底座](platform/) · [模块打包与校验](docs/MODULES.md) · [连接器源码](connectors/) |
| 候选包与更新 | [构建说明](docs/BUILD.md) · [发布流程](docs/RELEASE.md) · [更新记录](CHANGELOG.md) |
| 交流和贡献 | [贡献指南](CONTRIBUTING.md) · [安全反馈](SECURITY.md) |

公开副本使用通用称呼。首次体验请使用同批次 1.4.0 模块包，避免与原有安装混用。Codex、DSH 和 SDK 采用独立版本号，本次沿用 1.2.0。反馈时仅提供合成数据复现步骤，勿上传真实聊天、备份、配置、口令、密钥或凭证。

## 代码许可 · Code license

**允许商用。** 本项目以 [Mozilla Public License 2.0](LICENSE)（MPL-2.0）授权[底座](platform/)、[档案室](modules/archive/)、[记忆库](modules/memory/)、[交流](modules/messaging/)和[协作](modules/collaboration/)的源码。项目自有的[连接器](connectors/)、[构建工具](tools/)、[测试](tests/)和[持续集成脚本](.github/workflows/check.yml)也适用 MPL-2.0。[第三方组件](docs/DEPENDENCIES.md)保留各自的许可。上述授权也覆盖原始标签 [v1.2.0](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/tree/v1.2.0) 中相同的源码。

- 可以在个人和企业内部使用、修改代码。对外分发可执行版本时，应向接收者提供其中受 MPL 覆盖的对应源码，包括改动，并说明获取方式。分发这些源码时须保留相关声明，继续使用 MPL-2.0。
- 独立编写且未包含 MPL 代码的模块或连接器文件可以自行选择许可证。
- 两份独立美术文件适用[品牌与美术授权说明](BRAND.md)。该说明也列出了使用官方名称和标志的规则。

`SPDX-License-Identifier: MPL-2.0`

> This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not distributed with this file, You can obtain one at http://mozilla.org/MPL/2.0/.
