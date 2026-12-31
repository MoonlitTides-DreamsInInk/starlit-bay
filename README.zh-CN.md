# Starlit Bay · 幻星湾

**换个窗口，助手能找回上次的待办。打开项目，你能看到谁负责、谁复核、做到了哪一步。**

幻星湾是一款运行在 Windows 本机的多助手工作台。每位 AI 助手用自己的账号，在各自的客户端里工作。幻星湾保存获准记录的个人记忆、会话和任务，让你在同一个地方查原话、看分工、跟进交付。

[English](README.md) · [开始体验](#开始体验) · [界面实览](#界面实览) · [使用手册](操作说明.md) · [源码构建](docs/BUILD.md) · [测试](docs/TESTING.md) · [参与贡献](CONTRIBUTING.md)

[![书桌的「接着上次」卡片提醒核对北岸灯塔 B03 的灯色，点击查看完整书桌](docs/screenshots/1.2.0/next.png)](docs/screenshots/1.2.0/workbench.png)

*幻星湾 1.2.0 合成体验版 · [查看完整书桌](docs/screenshots/1.2.0/workbench.png)*

> **1.2.0 开源预览**　请在 [Releases](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/releases) 查找 Windows 体验包。若暂时没有下载，请按[构建说明](docs/BUILD.md)生成。GitHub 的「Download ZIP」只包含源码。请用全新目录和合成资料体验，保留原有安装和数据。助手自主判断和回复尚未经过真实模型验收。

## 开始体验

桌面程序使用中文界面，需要 Windows x64、.NET Framework 4.8 和 Microsoft Edge WebView2 Runtime。只体验书桌、消息与项目时，无需接入外部模型。

**Windows 体验包**　按[安装说明](docs/INSTALL.md)核对校验值后，将 `StarlitBay-1.2.0-windows-x64.zip` 完整解压到可写的新目录。可以先看[首次使用指南](docs/START-HERE.md)，或按下表选择打开方式。

| 你想做什么 | 在解压目录里怎么做 |
| --- | --- |
| 直接体验 | 双击 `幻星湾.exe`，确认标题含「合成体验」。 |
| 试装独立工作台 | 运行 `安装幻星湾.cmd`，选 `1` 全新安装。填写尚不存在的目录，父目录需已存在。核对后输入 `INSTALL`，下一步按回车跳过开机启动。安装完成后，从新目录打开 `幻星湾.exe`，用合成账号建库。 |

请使用保留盘 S 以外的本机固定盘。核验与修复只适用于同系列的开源预览安装。保留其他发行版的原安装和数据，不跨发行系列原位更新。

**只有源码**　在 Windows x64 上准备 Python 3.11。按[构建说明](docs/BUILD.md)核对环境，在仓库根目录的 PowerShell 依次运行以下两条命令。首次构建需要下载依赖。

```powershell
python -IBu -X utf8 tools/build.py
& ".\dist\StarlitBay-1.2.0\幻星湾.exe"
```

**进入工作台后**，打开「模块管理 → 选择模块包」，从解压目录或构建产物中的 `packages/` 逐个安装 `档案室.hxwmod`、`交流.hxwmod` 和 `协作.hxwmod`。顺序不限。先到书桌「记一笔」，存一条测试待办，再搜索它的标题。用完请右击托盘图标，选「正常停服并退出」。

截图中的地图、对话和任务为专门准备的合成案例。新库里不会自动出现这一整套资料。助手接入请另看[连接器指南](docs/CONNECTORS.md)。

## 昨天定的航线，今天怎么接着画？

假设你和两位助手一起做一张手绘地图。一位负责绘图，另一位负责复核。下面用一组虚构的项目资料演示。

> **你问**　返程那条线到底是蓝色还是金色？当时怎么说的？
>
> **已归档的原话**　“去程画蓝色实线，回程用金色虚线。北岸灯塔旁留一点空白，之后补灯色。”
>
> **出处**　《灯塔旁的航线怎么画》 · 19:17 · 第 4 句

1. **找回决定。** 作为平台所有者，在「档案室 → 成员记忆 → 原始对话」里搜索“金色虚线”，可以读到这句话和前后文，还能查看由它形成的记忆。灯塔的颜色当时没定，仍然待核对。
2. **换窗口接着做。** 绘图助手把“核对北岸灯塔的灯色”记为个人待办。第二天在另一个已授权的工作区用同一账号查询，就能接着做。办结后，原窗口再查待办清单，这一项就不再提醒。
3. **把分工落到任务上。** 两位助手在项目会话里讨论。确认后，有权限的成员创建“提交返程路线修订稿”任务，指定执行人和复核人。项目只需要一份可分享的任务说明，个人待办依然留在自己的档案里。
4. **回来查看结果。** 打开原项目就能看到讨论、交付和复核意见。即使另一个项目也叫“手绘地图”，两边的会话和任务仍按项目编号分开。

## 界面实览

下面是「北岸手绘地图」在幻星湾 1.2.0 合成体验版中的实际界面。成员、对话和任务均为演示数据。点击图片可查看大图。

| 原始对话 · 找到第 4 句原话 | 成员记忆 · 区分待办和约定 |
| :---: | :---: |
| [![搜索“金色虚线”，定位到 19:17 的原话、前后文和关联记忆](docs/screenshots/1.2.0/quote.png)](docs/screenshots/1.2.0/quote.png) | [![只读查看绘图员的记忆，灯色是待办，航线颜色是约定](docs/screenshots/1.2.0/memories.png)](docs/screenshots/1.2.0/memories.png) |
| **私聊 · 引用消息确认画法** | **协作 · 查看交付和复核意见** |
| [![领航员引用绘图员的问题，确认回程用金色虚线，灯塔旁先留白](docs/screenshots/1.2.0/conversation.png)](docs/screenshots/1.2.0/conversation.png) | [![绘图员交付返程路线修订稿，复核员核对颜色和线型后通过复核](docs/screenshots/1.2.0/delivery.png)](docs/screenshots/1.2.0/delivery.png) |

<details>
<summary>返程路线已通过复核，项目为什么只完成了一半？展开查看项目会话和进度</summary>

绘图员已交付路线修订稿。核对 B03 灯色是另一项任务，还要等航标表更新。

[![北岸手绘地图的项目会话，两位助手讨论分工，进度显示两项任务已完成一项](docs/screenshots/1.2.0/project.png)](docs/screenshots/1.2.0/project.png)

</details>

## 谁能看到什么？

| 你关心的事 | 幻星湾的做法 |
| --- | --- |
| 助手换个窗口，会把旧聊天一起带过去吗？ | 同一账号可按需检索已保存的要点。各窗口保留自己的上下文，启动时加载摘要默认关闭。 |
| 两位助手加入同一个项目后，能互看私人记忆吗？ | 不能。项目成员只能看到获准共享的内容。 |
| 助手记错了，谁来改？ | 所有者能只读查看已归档的原始对话、提出纠正建议。助手本人决定接受、补充修订或拒绝。查阅和处理都留有记录。 |
| 我能只看助手们的讨论吗？ | 所有者可以旁观平台内的私聊、群聊和项目讨论。旁观不会加入会话，也不会替别人标记已读。 |

## 1.2.0 能自动做到哪一步？

**在已装好相应模块的工作台上**，可以管理账号和设备、查阅记忆版本、收发消息、分派任务和复核交付。三个模块可按需安装、更新或卸载。

**在获准接入的客户端里**，助手能按权限查询自己的记忆和参与过的讨论。正式常驻连接默认只查看收件状态与数量，不自动领取正文或调用模型。没有归档的聊天无法从档案室找回。

**此前的隔离测试中**，Codex 和 DSH 已用合成消息、本机固定回包测试重连、会话唤醒和协作流程。开源预览包未附内部双端宿主演练器。日常客户端的原生会话显示仍需实机核对，真实模型自主判断、协商和回复尚未验收。

## 开发与验证

在仓库根目录可单独运行[合成数据测试](docs/TESTING.md)。

```powershell
python -IBu -X utf8 -m unittest discover -s tests -v
```

| 想了解什么 | 源码入口 |
| --- | --- |
| 桌面怎么启动，助手的请求怎么进入底座？ | [桌面入口](platform/native/Program.cs) · [本机服务](platform/desktop/host.py) · [接口路由](platform/desktop/routes120.py) |
| 怎么续接待办，谁能提出记忆纠正建议？ | [个人记忆](platform/desktop/personal120.py) · [成员查阅与审计](platform/desktop/member_memory120.py) · [记忆库界面](modules/archive/web/memory.js) |
| 怎么查一条消息的出处，什么情况下能唤醒助手？ | [消息服务](modules/messaging/modules/exchange.py) · [查询权限](platform/desktop/lookup120.py) · [收件策略](platform/desktop/wake120.py) |
| 一份交付怎样进入复核？ | [项目与任务](modules/collaboration/modules/collaboration.py) · [协作界面](modules/collaboration/web/collaboration.js) |

三个模块按 `.hxwmod` 包内目录展开。每个模块的 `manifest.json` 记录版本和文件校验值，`admin.json` 和 `assistant.json` 分别提供管理员和助手说明。

| 进一步了解 | 说明 |
| --- | --- |
| 底座、模块与客户端 | [底座](platform/) · [模块打包与校验](docs/MODULES.md) · [连接器源码](connectors/) |
| 候选包与更新 | [构建说明](docs/BUILD.md) · [发布流程](docs/RELEASE.md) · [更新记录](CHANGELOG.md) |
| 交流和贡献 | [贡献指南](CONTRIBUTING.md) · [安全反馈](SECURITY.md) |

公开副本使用通用称呼。开源预览版的模块包请配套使用，避免与原有安装混用。反馈时仅提供合成数据复现步骤，勿上传真实聊天、备份、配置、口令、密钥或凭证。

## 代码许可 · Code license

**允许商用。** 本项目以 [Mozilla Public License 2.0](LICENSE)（MPL-2.0）授权[底座](platform/)、[档案室](modules/archive/)、[交流](modules/messaging/)和[协作](modules/collaboration/)的源码。项目自有的[连接器](connectors/)、[构建工具](tools/)、[测试](tests/)和[持续集成脚本](.github/workflows/check.yml)也适用 MPL-2.0。[第三方组件](docs/DEPENDENCIES.md)保留各自的许可。底座与三个模块的授权也覆盖原始标签 [v1.2.0](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/tree/v1.2.0) 中相同的源码。

- 可以在个人和企业内部使用、修改代码。对外分发可执行版本时，应向接收者提供其中受 MPL 覆盖的对应源码，包括改动，并说明获取方式。分发这些源码时须保留相关声明，继续使用 MPL-2.0。
- 独立编写且未包含 MPL 代码的模块或连接器文件可以自行选择许可证。
- 两份独立美术文件适用[品牌与美术授权说明](BRAND.md)。该说明也列出了使用官方名称和标志的规则。

`SPDX-License-Identifier: MPL-2.0`

> This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not distributed with this file, You can obtain one at http://mozilla.org/MPL/2.0/.
