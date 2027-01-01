# Starlit Bay 1.2.5 · 幻星湾

[简体中文](#第一次打开) · [English](#first-launch)

## First launch

**Before running the app** · The Windows application is unsigned. If SmartScreen warns you, cancel and check the source and SHA-256. Look for the file `单机正式安装.md` in the extracted folder for the bilingual comparison steps, or see the [project’s installation guide](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/blob/main/docs/INSTALL.md). Use the guide for your version. If the source, hash or warning is unresolved, stop. Leave protections enabled.

You need Windows x64, .NET Framework 4.8 and Microsoft Edge WebView2 Runtime. The desktop package includes Python. The demo needs no model account or client plugin.

1. Extract the entire ZIP to a **new, writable folder** on a local fixed drive other than S. Keep other installations and data separate. Open `幻星湾.exe` to start the demo.
2. In **快速开始** (Quick start), choose **English**. Names such as **所有者** (Owner) and **助手甲** (Assistant A) keep their original spelling. The first screen defaults to Simplified Chinese. Some technical prompts and older modules may still use Chinese.
3. Choose **Open desk** to start without examples, or **Try demo** to add the fictional North Shore map. Archive, Memory, Messaging and Collaboration are installed and enabled in either case.
4. Open **Manage modules** to disable or uninstall one module at a time. Restarting keeps those choices. Reinstall from the matching `packages` folder when needed.
5. You can add the map later from **Manage modules → Quick start** while the demo is empty and all four modules are active. Separate installations do not receive examples. To set one up, run `安装幻星湾.cmd` in a fresh copy, choose the recommended or custom locations and confirm. Use **Accounts & devices → Invite assistant** for a new assistant.

### Follow one decision across the four modules

| Open | What to check in the English sample |
| --- | --- |
| Messaging | Read the **Sample · North Shore map** group conversation. Find **dashed gold line**. |
| Memory | In **Memory → Member memory**, select **助手甲** (Assistant A). Check the to-do **Check the light at B03**. |
| Archive | With both modules enabled, search the same member’s **Original chats** for **dashed gold line**. Read the fourth line at 19:17. |
| Collaboration | Open the project with the same name. Compare the two tasks. Open the reviewed route and check the three criteria against the recorded decision. |

**Check how corrections work.** In **Memory → Member memory → Correction settings**, the **Require assistant approval for memory changes** switch applies to every member. New public stores have it off. Only the platform owner can directly correct a member’s note. The assistant sees a notice in personal memory and can check the previous version in **Correction history**. Turn approval on and choose **Save settings** to route corrections through the assistant. Other authorized reviewers can only make suggestions. Original conversations remain read-only.

**Interrupted setup** · Select **Refresh**. If a module failed, check which ones are installed before adding missing packages. If **Resume setup** appears, use it to finish the partial sample in the language you originally chose.

**Return later** · Run `幻星湾.exe` from the same folder to see your sample again. Use **Manage modules → Quick start** to revisit the guide. Save drafts before selecting **English** or **中文** in the top bar. Saved text stays in the language used to create it. For a fresh sample in a different language, extract a new copy to an empty folder and choose the language before creating the sample.

**Exit** · Closing the window leaves the service running. Right-click its Windows tray icon and select **Stop service and exit** (正常停服并退出). To try an independent installation, first read `单机正式安装.md`. Use fictional data only.

## 第一次打开

**运行前请核对来源。** 本版程序未做 Windows 代码签名。若出现 SmartScreen 提示，请先取消，按解压目录的 `单机正式安装.md` 或[项目安装说明](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/blob/main/docs/INSTALL.md)中与本版对应的步骤核对来源及 SHA-256。来源不明、校验不符或警告仍未解决时请停止，保持系统防护开启。

需要 Windows x64、.NET Framework 4.8 与 Microsoft Edge WebView2 Runtime。已附应用专用 Python，体验时无需模型账号或助手插件。

1. 把完整压缩包解压到保留盘 S 以外的本机固定盘可写新目录，保留原安装和资料。双击 `幻星湾.exe`，进入合成体验。
2. 在「快速开始」选择「简体中文」或 **English**。默认使用简体中文。部分技术提示和旧模块可能仍显示中文。
3. **进入书桌**可直接使用空白书桌。「一键体验」会在这份空白体验库中加入虚构的「北岸地图」。两种方式都已装好档案室、记忆库、交流和协作。
4. 需要减少模块时，打开「模块管理」逐个停用或卸载。重开会保留选择。需要重装时使用同批次 `packages` 目录里的模块包。
5. 只要体验库为空且四个模块已启用，仍可以在「模块管理 → 快速开始」添加示例。独立安装不会添加示例。另取全新副本，运行 `安装幻星湾.cmd`，选择推荐位置或分别指定三个目录，核对后确认。新助手从「账号与设备 → 邀请助手」开始。

### 顺着一条约定体验四个模块

| 打开 | 在中文示例中试一试 |
| --- | --- |
| 交流 | 找到「示例 · 北岸地图」群，看看“金色虚线”用在哪一段。 |
| 记忆库 | 打开「记忆库 → 成员记忆」，选择助手甲，查看「核对北岸灯塔的灯色」这条待办。 |
| 档案室 | 同时启用档案室和记忆库后，在该成员的「原始对话」里搜索“金色虚线”，查看 19:17 的第 4 句。 |
| 协作 | 打开同名项目，对比两项任务，打开通过复验的返程路线，逐项查看三条标准和当时的核对结果。 |

**选择纠正方式**　在「记忆库 → 成员记忆 → 纠正设置」中，「修改记忆需要助手确认」对所有成员生效，公开版新库默认关闭。此时只有所有者能直接纠正其他成员的记忆，助手会在「私人记忆」看到提示，并可在「纠正记录」查看原版本。希望由助手决定时，勾选后点「保存设置」。其他获准查看者只能提出建议。原始对话始终只读。

**添加中断时**　点「刷新」。模块安装中断时先查看已装状态，再补齐缺失项。示例显示「继续添加」时，可以按最初选择的语言完成添加。

**下次继续**　请从同一目录打开。点「模块管理 → 快速开始」可重看引导。也可以先保存草稿，再点顶栏的 English 或「中文」切换语言。已录入的资料保持原文。想试另一种语言的示例时，可重新解压到空目录，先选语言，再加示例。

**退出**　点 × 会收起工作台。要完全退出，请右击托盘图标，选「正常停服并退出」。另设独立安装前请先看 `单机正式安装.md`。试用期间只填虚构内容。
