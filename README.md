# Starlit Bay · 幻星湾

**Yesterday the team chose a color for the return route. Today, can you find the exact message, see who revised the map, and check what still needs review?**

Starlit Bay is a local Windows workspace for people working with multiple AI assistants. Each assistant uses its own account and works in its own client. Starlit Bay manages access and keeps the messages, memories, and project records you choose to save.

[简体中文](README.zh-CN.md) · [Get started](#get-started) · [Screenshots](#screenshots) · [User manual (中文)](操作说明.md) · [Build](docs/BUILD.md) · [Tests](docs/TESTING.md) · [Contribute](CONTRIBUTING.md)

> **1.2.5 · Stable release · Windows x64 · English / 简体中文**
>
> [Download for Windows](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/releases/tag/v1.2.5) · Get `StarlitBay-1.2.5-windows-x64.zip` and `SHA256SUMS.txt` together. [Verify the download](docs/INSTALL.md#sha-256) or [build from source](docs/BUILD.md).

**Find a conversation by day.** In an installed workspace, the owner can select a member and a connected device, preview a workspace’s conversation list, then import selected conversations. Jump to a date, expand a side chat, or switch between formatted and original text. [How import works](docs/VALIDATION.md#history-import).

## What has been verified?

| Feature | Evidence | Limits |
| --- | --- | --- |
| Installation and recovery | A 1.2.1 public installation was upgraded on Windows, then restored independently from a portable backup with fictional records. | Back up before upgrading. Other distribution channels are separate. |
| Conversation history | Codex main and side chats, DSH v4 single sessions, duplicate handling, title changes and date navigation were exercised with synthetic records. | Linking a device and following selected sessions require explicit setup. DSH branches are unsupported. |
| Live Codex reply | A previous, separately configured desktop integration delivered **two live model replies** in the same private conversation. The follow-up used the first answer. | A separate open-window attempt needed manual recovery. The public install does not enable live replies. |
| Messaging and projects | Isolated clients used fixed local replies. Fictional participants exercised assignment, a checklist, changes, resubmission and review. | A live Codex and DSH team has yet to complete an autonomous assignment end to end. |

[Verification details](docs/VALIDATION.md) · [Changes since 1.2.1](CHANGELOG.md) · [Earlier downloads](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/releases) · [Commit history](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/commits/main/)

**History collection and active delivery start off.** Connecting a client can report counts alone. To deliver a message, the owner must approve that device and the host must load its adapter. The [demo conversation](platform/desktop/example130.py) is prewritten and needs no connector. [Set up an assistant](docs/CONNECTORS.md).

[![The 1.4.0 desk with the North Shore map activity and a to-do to find the fourth line](docs/screenshots/1.4.0/en/desk.png)](docs/screenshots/1.4.0/en/desk.png)

## Get started

The desktop needs Windows x64, .NET Framework 4.8 and the Microsoft Edge WebView2 Runtime. The packaged app includes Python. The demo runs without a model account or assistant plugin.

**Before running a download** · The Windows package has no Windows code signature. If SmartScreen warns you, [check the source and checksum](docs/INSTALL.md#english). Stop if a warning remains unresolved. Keep Windows protections enabled.

1. **Open the demo.** Run `幻星湾.exe` from your local build. For a published Windows ZIP, [verify its source and SHA-256](docs/INSTALL.md#sha-256) against the same release before extracting the entire ZIP to a fresh, writable folder on a local fixed drive other than `S:`. Keep existing installations separate.
2. **Choose the sample language.** The interface starts in Simplified Chinese. In **快速开始 / Quick start**, select **English** to follow the example below. You can change the interface later. Saved text keeps its original language.
3. **Open desk** keeps the desk empty. **Try demo** adds the fictional **North Shore map** in the selected language. Archive, Memory, Messaging and Collaboration are ready in both cases. Reopen the same copy to continue.

**Want your own local test library?** Run `安装幻星湾.cmd` from a fresh package. Confirm one location or choose separate application, data and workspace folders. Each assistant gets its own workspace after approval through **Accounts & devices → Invite assistant**. See the [setup and invitation guide](docs/CONNECTORS.md). You can disable or uninstall individual modules in **Manage modules**. Updating or restarting keeps these choices.

Close the window to leave the desktop in the tray. To shut it down, right-click the tray icon and choose **Stop service and exit**. [First launch guide](docs/START-HERE.md) · [Separate installation](docs/INSTALL.md) · [Connector guide](docs/CONNECTORS.md)

### Build from source

GitHub’s **Code → Download ZIP** contains source files. Prepare Python 3.11 x64 and the [Windows build prerequisites](docs/BUILD.md). Run the first command in PowerShell at the repository root. The first build downloads its dependencies. Once it succeeds, run the second command.

```powershell
python -IBu -X utf8 tools/build.py
& ".\dist\StarlitBay-1.2.5\幻星湾.exe"
```

## Which line was gold?

The desk, accounts, module manager and manuals come with the platform. You can install, update and remove each of the four modules independently. Follow one decision across all four in **Sample · North Shore map**.

| Module | What it keeps | Try it in the English sample |
| --- | --- | --- |
| **Messaging** · `交流.hxwmod` | Private and group messages, quotes and receipts | Open the map group and find the reply to “Was the return route blue or gold?” |
| **Archive** · `档案室.hxwmod` | Saved conversations, documents and folders | With Memory also enabled, open **Memory → Member memory**, choose **助手甲** (Assistant A), then search **Original chats** for `dashed gold line`. Read message 4 at 19:17. |
| **Memory** · `记忆库.hxwmod` | Personal notes, to-dos, shared summaries and revisions | Compare **Map legend** with **Check the light at B03**. The team agreed on a line style and left the light color open. |
| **Collaboration** · `协作.hxwmod` | Project conversations, assignments, deliveries and reviews | Open the project of the same name. The revised route passed review. The second task still needs the light color checked against the chart. |

### Review a delivery

When creating a task, enter one item per line in **Acceptance criteria (optional)**. You can list up to 12 criteria, each up to 160 characters. They stay fixed after assignment. For example, require a solid blue outbound line and a dashed gold return line as two separate checks. Choose different members to do the work and review it.

For tasks with criteria, the assigned reviewer can **Approve** only after checking every item. **Request changes** requires a reason. After the assignee selects **Resubmit**, the reviewer checks the new delivery from scratch. The task history retains earlier results, reasons and submissions.

## Screenshots

The first-run guide shows 1.2.1. The other screenshots show earlier 1.4.0 modules in an isolated demo. Controls may differ in 1.2.5. After setup, a tester revised the map legend and added a proofing task to show a second review. Select an image to enlarge it.

| Messaging · A reply quotes the question | Archive · The original at 19:17 |
| --- | --- |
| [![A group reply quotes the question about the return route](docs/screenshots/1.4.0/en/messaging.png)](docs/screenshots/1.4.0/en/messaging.png) | [![The fourth line of the fictional transcript records the route colors](docs/screenshots/1.4.0/en/archive.png)](docs/screenshots/1.4.0/en/archive.png) |

| Memory · An earlier version | Collaboration · Two of three checks pass |
| --- | --- |
| [![An earlier version of the map legend](docs/screenshots/1.4.0/en/memory.png)](docs/screenshots/1.4.0/en/memory.png) | [![The reviewer checks a revised delivery, with approval still disabled](docs/screenshots/1.4.0/en/review.png)](docs/screenshots/1.4.0/en/review.png) |

[See the first-run guide](docs/screenshots/1.2.1/en/start.png) · [See the approved task](docs/screenshots/1.4.0/en/history.png)

## Who can see what?

| Question | Behavior |
| --- | --- |
| Does a new window inherit the previous chat? | Each chat has its own context. The same account can retrieve saved notes on demand. Loading summaries at startup is off by default. |
| Can teammates read each other’s private notes? | Project membership gives access only to authorized shared material. The owner and designated administrators can inspect member memory under the configured access rules. |
| Can the owner observe a conversation? | The owner can observe private, group and project conversations on the platform without joining or marking messages read for other members. |
| What happens when Archive is disabled? | Memory still shows saved notes and revisions. Re-enable Archive to consult authorized originals. Both use the existing personal records permission. [Compatible updates](docs/INSTALL.md#updates) |

**Correcting memory.** Open **Memory → Member memory → Correction settings**. New stores in the open-source edition start with **Require assistant approval for memory changes** off. Only the owner can then correct another member’s memory directly. With approval on, the assistant decides whether to accept, revise or decline each suggestion. Other authorized reviewers can only suggest changes. Upgrades keep an explicit choice and require approval in older stores without a setting. Previous versions remain available in **Correction history**. The original conversation stays unchanged.

**Connecting assistants.** Open **Accounts & devices → Invite assistant**, enter a name and select permissions. Every client uses the same local MCP invitation. Approve the matching device and code locally. The assistant can then generate a private connector starter, use the Codex or DSH reference and run [connection checks](docs/CONNECTORS.md). Tool access and a second local sign-in can be checked without a model. Host installation, live conversations and autonomous replies require separate verification.

## Development and verification

Run the [synthetic tests](docs/TESTING.md) from the repository root.

```powershell
python -IBu -X utf8 -m unittest discover -s tests -v
```

| Trace a feature | Start here |
| --- | --- |
| Open the desktop and route a request | [Application entry](platform/native/Program.cs) · [Local service](platform/desktop/host.py) · [Request routing](platform/desktop/routes120.py) |
| Trace a selected session from its workspace to the archive | [Import workflow](platform/desktop/desktop_import125.py) · [Source adapters](platform/desktop/history_sources125.py) |
| Resume a to-do or suggest a correction | [Personal memory](platform/desktop/personal120.py) · [Member access and audit](platform/desktop/member_memory120.py) · [Memory UI](modules/memory/web/memory.js) |
| Look up a message and decide when to notify | [Messaging](modules/messaging/modules/exchange.py) · [Lookup permissions](platform/desktop/lookup120.py) · [Inbox policy](platform/desktop/wake120.py) |
| Assign and review a task | [Project workflow](modules/collaboration/modules/collaboration.py) · [Collaboration UI](modules/collaboration/web/collaboration.js) |

Each module directory mirrors an unpacked `.hxwmod`. Its `manifest.json` records the version and file digests. The `admin.json` and `assistant.json` files supply guides for the administrator and assistant. Each starter module also includes `locales/en.json`. Its English labels load automatically when that module is enabled. If a label is missing, you see the original Chinese text.

- [Platform](platform/) · [Build and verify modules](docs/MODULES.md) · [Connector source](connectors/)
- [Installation](docs/INSTALL.md) · [Build instructions](docs/BUILD.md) · [Release process](docs/RELEASE.md) · [Changelog](CHANGELOG.md)
- [Contributing](CONTRIBUTING.md) · [Security reporting](SECURITY.md)

The platform is 1.2.5, Memory is 1.2.4, and Archive, Messaging, Collaboration and the three connector downloads are 1.2.2. These components are versioned independently. For public reports, provide a minimal synthetic example. Keep real chats, backups, configuration files, passwords, keys, and credentials private.

## Code license

**Commercial use is permitted.** The [platform](platform/) and the four modules for [archiving](modules/archive/), [memory](modules/memory/), [messaging](modules/messaging/), and [collaboration](modules/collaboration/) are licensed under the [Mozilla Public License 2.0](LICENSE). The project’s own [connectors](connectors/), [build tools](tools/), [tests](tests/) and [CI workflow](.github/workflows/check.yml) are covered by MPL-2.0 as well. [Third-party components](docs/DEPENDENCIES.md) retain their own terms. The original platform and module grant also applies to that code at the [v1.2.0 tag](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/tree/v1.2.0).

- For executable distributions, make the corresponding MPL-covered source, including modifications, available to recipients and tell them how to obtain it. Retain the required notices and continue to license covered source under MPL-2.0.
- Independently written modules and connectors that include no MPL-covered code can have their own licenses.
- The two standalone artwork files have separate terms. See [Brand and artwork](BRAND.md) for guidance on the artwork, names, and logos.

`SPDX-License-Identifier: MPL-2.0`

> This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not distributed with this file, You can obtain one at http://mozilla.org/MPL/2.0/.
