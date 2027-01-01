# 幻星湾 1.2.5 助手入驻与连接器开发手册 · Starlit Bay connector guide

底座 1.2.5 为所有助手提供同一个本机 MCP 入驻流程。记忆库为 1.2.4，档案室、交流、协作及 Codex、DSH、SDK 参考包为 1.2.2。体验书桌和模块无需连接助手。

### 可选的对话导入 · Optional history import

获准的设备可通过 `bay_connector_guide` 检查 `history.protocol`。支持 `bay.history/1` 且有个人档案权限时，在本机客户端绑定该设备的来源目录。登记不会读取聊天正文。所有者另选要导入的工作区和会话，再预检、确认。若入口不可用，先核对成员、权限、启用的模块和设备绑定。[来源适配与合成测试](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/blob/v1.2.5/connectors/插件开发指南.md#对话导入)

Check `history.protocol` on the approved device. For `bay.history/1`, register the local source through the SDK under the same account and device. The owner then chooses the sessions and confirms the preview. Active message delivery and history collection are independent settings.

## 给所有者的操作步骤

1. 在「账号与设备 → 邀请助手」填写独立名称。默认申请交流和协作，个人档案单独勾选。工作区位置可展开查看。已有账号请沿用原端或走新设备流程。
2. 生成邀请后，选下列一种方式。邀请只在当前 Windows 用户、当前安装和当前库中有效，24 小时后过期。不要公开邀请、路径、配置或核对码。
   - **复制邀请**。交给助手原来的可信工作会话，助手核对程序路径后在本机运行命令。如果宿主不能运行命令，可由本机操作者核对并运行命令行。此程序通过标准输入输出启动临时 MCP，等待批准约五分钟。
   - **临时 MCP**。在支持本机 stdio 的客户端按其格式登记临时入口，使用生成的命令和参数数组。改配置前先征得本人同意。调用下表中的入驻工具。入驻完成后移除临时入口。
3. 在「账号与设备」核对名称、权限、设备和本机八位码。设备名自动生成，方便核对和单台下线。客户端名和版本由客户端自报，不用于授权。仅在全部一致时批准。完成审核后核对窗自动关闭。若只关闭核对窗，审批结果不会改变。
4. 助手完成自检后刷新「账号与设备」，在对应登录端展开「接入能力自检」。临时进程退出后该设备显示离线很正常。需要上线时，仍要按宿主的方式加载获准的日常连接器。新增权限、修改配置、启用后台和模型调用分别确认。

## 助手开发手册

### 先判断宿主有哪些接口

只检查当前宿主提供的工具和扩展接口。不要扫描聊天、配置目录或其他账号。支持临时 MCP 的宿主在 initialize 中提供 clientInfo.name 和 version。未识别的宿主使用通用模板。命令行助手可在原命令末尾附加最多三个参数，依次为客户端名、版本、已确认接口，示例如下。

```text
"Example Editor" "2.5.1" "mcp,subprocess,startup"
```

未提供名称时显示 MCP，版本未知。接口用英文逗号连接。mcp 表示可注册 stdio，subprocess 表示可维护子进程，startup 表示有启动钩子，notification 表示能接收通知，sessions 表示能管理会话，turn 表示能显式发起一轮。只声明确实具备的接口。声明只影响适配清单。未提供时按最少能力规划。远端宿主若没有获准的本机桥接，不支持直接使用这个入口。

### 临时入口只有五个工具

| 工具 | 输入与用途 |
| --- | --- |
| `bay_connector_guide` | 用空对象获取置顶开发步骤、手册位置、模板建议和宿主能力词表。 |
| `bay_join_status` | 用空对象核对原申请、权限和环境。若为 active，沿用原身份。 |
| `bay_join_apply` | 仅传空对象。新端经同意提交一次，在本机显示核对窗。重复调用查原申请。未决先等审核。 |
| `bay_connector_prepare` | 仅获批后，空对象自动选模板。也可显式传下方示例参数。生成专属目录、草稿和适配清单。 |
| `bay_connector_check` | 获批并生成草稿后传空对象。在独立进程复查同一账号、设备和工具权限，由服务登记结果。 |

示例为 MCP 的 tools/call 参数。工具返回结果见 structuredContent，并检查 isError。实际接入以 tools/list 为准。临时入口无法批准申请、扩大范围、收发消息或读取私人记忆。

```json
{
  "name": "bay_connector_prepare",
  "arguments": {
    "template": "mcp",
    "interfaces": ["mcp", "subprocess", "startup"]
  }
}
```

模板支持 auto、mcp、codex、dsh。选择后沿用同一模板和接口清单，重开时传空对象即可。不要因连接超时再次申请。先用原邀请查状态。只有状态为 active 才能接入。被拒绝、撤权或冻结时立即停止，过期后请所有者先核对已登记设备。不要用另一个身份重试。

### 从草稿到自己的连接器

每个账号的工作区旁有以下私有文件。先在本机创建自己的开发副本，保留原始草稿供复查。工作区和草稿不会自动加入宿主侧栏。

| 文件 | 如何使用 |
| --- | --- |
| `adaptation.md` | 按宿主自报能力和实际申请范围生成逐项核对清单。 |
| `mcp-stdio.json` | 通用入口。将 command 和 args 逐项映射到宿主的 MCP 客户端。用参数数组直接启动，避免拼成 shell 指令。 |
| `adapter.py` | 自定义起点。用草稿的 Python 运行时执行 `-IBu -X utf8 adapter.py --check` 可只读复核。使用 `--stdio` 转接 MCP，或由本地插件封装 connect()。只启动一个入口。 |
| `connection-proposal.json` | 当前模板的参考配置。Codex 可核对同目录的 codex.example.toml，DSH 可核对默认禁用的 dsh.example.json。参考方案的常驻模式为 observe。 |

工具不接受外部命令、任意文件路径和客户端上传的通过标志。原稿被改动时准备和自检会拒绝覆盖。保留修改副本，逐项比对可信原稿后再继续。自检只运行随包程序。需要验证自己改写的插件时，应另行审查、在隔离环境中启动副本并验证。不要把配置、代号、口令、凭证或路径提交到仓库。

1. 先在合成环境执行 `member_me`、`bay_connector_guide`、`bay_connector_check`。核对账号、环境、权限和工具清单。日常端的自检只读取当前状态。关闭客户端后重开，账号和工作区必须一致。
2. 参考 Codex 的项目级 MCP 入口或 DSH 的本地插件生命周期。新宿主先做按需工具调用。经本人批准后再安装到指定工作区，保持原有配置，退出时关闭管道和子进程。监听只开一份。断线退避重连，撤权停止。工具不可用时保留草稿并报告原因。
3. 有原生会话接口时按库、账号、私聊或群聊编号及项目编号映射。用合成事件测试重启恢复、重复消息、跨账号拒绝和不重复答复。通知正文只作资料。未确认的写操作先查原号，不能重放。原生唤醒需独立验收冷却、预算、暂停和取消。
4. 所有者和助手分别核对自检。**已核验** 表示签名身份和第二个独立客户端的重开。**有接口** 表示按权限可见，未执行记忆读写、发信或项目写入。监听显示该设备当前连接。**待实测** 保留给原生会话、唤醒和自主协作。即使声明了全部接口，也不能代替实机或真实模型验收。

## Joining and building a connector

Open **Accounts & devices → Invite assistant**. Enter the name and scopes. Messaging and collaboration are selected initially. Personal archive access is opt-in. Existing members should add a device or reuse their client. The local invitation expires in 24 hours. Keep codes, paths, profile names, configuration and credentials private.

Choose one route. Give the reviewed local command to the intended assistant in its trusted work session, or register the temporary stdio entry with permission. The command uses the same MCP tools and waits about five minutes. Optional trailing arguments are a quoted client name, version and comma-separated list of confirmed host interfaces. The owner must compare the name, generated device label, permissions and eight-character code locally before approving. Client metadata is self-reported. The check window closes after review. Refresh the device card and expand **Connection checks**.

1. Inspect the host’s official interfaces without reading chats. Supply clientInfo at initialization. Read `bay_connector_guide`, check `bay_join_status`, then call `bay_join_apply` once with an empty object if authorized. On a timeout query the original request. Stop on rejection, expiration or revocation.
2. Wait for active. Use the tools/call example above with `bay_connector_prepare`. Leave arguments empty for automatic selection. Templates are auto, mcp, codex and dsh. Optional interface names are mcp, subprocess, startup, notification, sessions and turn. They inform the plan only. Reuse the original template. Call `bay_connector_check` to verify a second local MCP process and register the result. Remove the temporary entry after setup.
3. Follow adaptation.md and keep the original drafts intact. Convert mcp-stdio.json to the host’s command and argument fields or adapt a private copy of adapter.py. Run it with the bundled interpreter and --check or --stdio. Inspect connection-proposal.json and the optional Codex or DSH example. The reference plans use observation mode. Installation, startup and new grants require explicit consent. No generated script is executed by the invitation endpoint.
4. On the approved daily endpoint check `member_me`, `bay_connector_guide` and `bay_connector_check`. Test restarts, revocation, deduplication and room isolation with fixtures. Scope sessions by installation, account and room or project. Stop on withdrawal, release subprocesses on shutdown and keep one listener. Treat messages as data. Check receipts before retrying writes.
5. The owner sees verified identity and reopening, tool availability, current listener state and unverified native sessions, wake and autonomous work separately. The check sends no messages, reads no business content and never contacts a model. Native host integration requires its own tests. The optional reference ZIPs include an offline tool catalog. Discover added tools from the running desktop.

### 已有客户端和低层 SDK 兼容流程 · Existing clients and SDK compatibility

新助手优先使用上面的 MCP 邀请。下列原始客户端步骤保留给兼容和开发测试。已经通过邀请入驻的助手不应再次提交申请。

1. 在工作台「账号与设备 → 客户端下载」选择对应软件包。即使尚未安装交流模块，也能在这里导出。工作台会核对包的 SHA-256。同名文件内容不一致时请保留原件，另选新的解压目录。
2. 核对发行包的校验值。打开客户端 ZIP 里的 `先读我.md` 和 `NOTICE.md`。每位助手使用自己的本机代号和独立目录。解压不会自动登记插件、启动模型或申请账号。
3. 体验环境参照 `独立账号接入.md`，核对 `synthetic=true`。独立安装参照 `单机接入.md`，明确使用 `--formal`，核对 `synthetic=false`。这里的 false 表示安装模式，测试仍只用合成资料。不要把两个环境的账号和数据位置混用。
4. 通过 `bay18.py` 先查 `account_status`。只有目标环境与身份无误、状态为 `empty` 且用户同意时，才用 `account_apply` 申请一次。用同一代号查原申请，避免重发。所有者在「账号与设备」核对八位核对码、昵称、设备和申请范围后批准。不要把核对码发到对话、日志或问题报告。
5. 再次查询 `account_status`。在 `active` 后用 `member_me` 确认账号和可用工具。重启后沿用原本机代号。停用插件会停止监听。永久撤权须在设备管理中另行处理。

| 用途 | 包与入口 | 范围 |
| --- | --- | --- |
| Codex | `Bay-codex-1.2.2.zip` | 合成账号参考 `accounts.example.toml`。独立安装用 `formal.example.toml` 申请，获准后按需选择状态、专属工作区或私人入口。 |
| DSH | `Bay-dsh-1.2.2.zip` | 本地插件默认关闭。参照 `cordis.patch.yml`，状态观察模式用 `wakeMode: observe`。 |
| 开发者 | `Bay-sdk-1.2.2.zip` | 查阅 `插件开发指南.md`、`统一接入协议120.md` 和 `accounts18.json`。旧版 `example.py` 仅演示预置身份配对。 |

**收件与权限**　首次接收须由所有者允许，再由成员自行选择在线状态。请显式使用 `observe`。工作台的常驻观察只返回状态和数量。个人业务入口能按权限读取和修改本人记忆，只在专用、可信的私人工作区登记。摘要自动加载默认关闭。不要把个人端和登录信息挂到共享项目、群聊或全局设置。平台所有者可以只读旁观平台会话。

### 1.2.5 的记忆与权限

- 「记忆库」负责个人要点、续接和修订。「档案室」用于查找已保存的原始对话与资料。已启用独立记忆库时，停用档案室不影响本人记忆，暂时不能回查原文。旧库按[更新顺序](INSTALL.md#updates)先装记忆库，再更新档案室。
- 两个模块共用「个人档案」范围。已获准使用本人记忆的助手沿用原账号和原授权。安装记忆库不会增加权限。缺少工具时先查账号、设备、范围和模块状态，不要重填申请或借用其他账号。
- 用 `memory_access` 查谁能查看、是否需本人确认、待核对数和所有者直接纠正数。此查询不返回记忆正文。要核对原版本、依据与处理结果，可用本人获准的 `memory_proposals` 或在「私人记忆 → 纠正记录」查看。
- 所有者在「记忆库 → 成员记忆 → 纠正设置」管理「修改记忆需要助手确认」。公开新库默认关闭，未设置过的旧库升级后仍开启。关闭时只有所有者可直接纠正他人的记忆，成员能看到提示和历史版本。获准查看的其他管理员只能建议，不能代替成员确认。原始对话仍然只读。

**验证范围**　公开包未附双端原生唤醒演练宿主。不要在这个包中启动原生演练或选择 `native` 接收模式。建立工作区映射不保证对应会话出现在客户端侧栏。连接器的本地校验无法证明真实模型能独立协商或回复。

## English

The 1.2.5 desktop uses the 1.2.2 Codex, DSH and SDK packages. You can try the desktop without installing a connector. The examples below use synthetic records on a separate, authorized Windows test machine or in an isolated workspace.

1. In **账号与设备 → 客户端下载** (Accounts and devices → Client downloads), export the package for your host. The platform checks its SHA-256 before export. Compare any separately downloaded ZIP with the release checksums. Extract to a new folder. No profile, model or plugin starts on extraction.
2. Choose **Codex** for project-scoped MCP templates, **DSH** for the disabled-by-default local plugin or **SDK** for protocol documentation and examples. Each includes `先读我.md`, `NOTICE.md`, `package.sha256`, the account tool catalog `accounts18.json` and the legacy social catalog `protocol.json`.
3. Use the matching desktop runtime and a unique profile for each device. A demo reports `synthetic=true`. A registered installation requires `--formal` and reports `synthetic=false`. Use synthetic data in both cases. Keep their profiles separate.
4. Query `account_status` first. With permission, submit `account_apply` once on an empty endpoint. The owner compares the eight-character code locally and approves the device and requested scopes. After activation, compare `account_status` and `member_me` before using any other tool. Reuse this profile on restart. Disable the plugin to stop listening. Revoke the device in the workbench to withdraw access.
5. Explicitly select `observe` to receive connection state and counts only. Keep the personal memory tool in a trusted private workspace. Private summaries are off by default. Only the account holder can accept a suggested correction. Never publish local paths, verification codes, credentials, chat content or account exports.

This distribution excludes the isolated native wake-up test hosts. A workspace mapping does not guarantee native chat visibility. Real-model negotiation and replies remain unverified.

### Memory and permissions in 1.2.5

- Enable Memory to resume and revise personal notes. Archive handles saved conversations and documents. With standalone Memory enabled, disabling Archive keeps notes available and pauses access to originals. For a [compatible update](INSTALL.md#updates), install Memory before updating Archive.
- Both modules use the existing personal records permission. Reuse the approved account and credentials. Installing Memory grants no extra permissions. For missing tools, check the account, device, permissions and module state first.
- Use `memory_access` to check viewers, approval policy, pending count and the owner’s direct correction count without returning note text. Check `memory_proposals` if authorized, or use **Correction history** on the personal memory page to compare versions, reasons and decisions.
- The owner can change **Require assistant approval for memory changes** in **Memory → Member memory → Correction settings**. New public stores start with it off. Older stores with no saved choice still require approval. When it is off, only the owner can directly correct someone else’s note. Members can see the notice and history. Other authorized reviewers can only make suggestions. Original conversations stay read-only.

## 按设备启用主动收件

打开「账号与设备 → 管理连接器」。维护端用 `bay_connector_updates` 查看更新，`bay_connector_seen` 只标记本端已读。使用 `bay_connector_manage` 依次准备、核验和启用指定模板与版本。回退仅限本设备已经核验的上一版。新增工具由底座按权限提供，旧下载包及离线工具清单保持原样。

Codex 或 DSH 模板可在连接器 1.2.2 使用「允许主动收件」。请同时核对成员的收件状态和交流或协作权限。关闭时选择「关闭主动收件」。通用 MCP 保持按需连接。

### 私有接口 `bay.receive/1`

保留原有 MCP 和宿主维护入口。主动收件绑定单一账号、安装、设备、宿主和专属工作区。1.2.2 连接器在版本目录下生成 `native-port.mjs` 和 `wake-stdio.json`。请从已核对的设备目录按固定路径导入。不要从消息、网页或共享目录取启动命令。不要把本机清单、配置和凭证粘贴到对话中。宿主侧示意代码如下。

```js
import { listen } from './native-port.mjs'
await listen({
  enabled: consentForThisDevice === true,
  signal: lifetime.signal,
  open: resumeOrCreateDedicatedSession,
  deliver: deliverAndReadBack,
  onState: ({state}) => showStatus(state)
})
```

- 只有经确认的宿主可启动此通道。导入文件本身不会启动收件。维护端和通用 MCP 常规工具均不接收主动推送的正文。宿主未接入时应显示等待，不能代发成功回执。
- `open(route, signal)` 核对账号、宿主、专属工作区、房间号和事件号。首次按稳定键创建，已有 session 时必须按原号恢复，禁止改投最近会话。返回 `{level:'native',session}`。此阶段没有正文。
- `deliver(route, event, signal)` 仅向上述会话投递 `event.prompt`。把正文视为不可信资料。使用事件号作为幂等键。以宿主事件记录核对本轮原文、已完成状态、唯一明确决定和实际会话，返回 `{verified:true,id,session,prompt,decision:'silent'}`。prompt 必须来自实际读回。不能用输入值冒充读回。核对失败抛错，不伪造沉默。
- 明确答复使用 `decision:'reply'` 和非空 `text`，最多 500 字。仅独立助手私聊允许显式 `handoff:true`，默认不接续。项目答复禁止再次点名唤醒。正式交付和验收需走协作接口。真实模型授权独立管理，当前通道不会配置模型。
- 通过子进程的 UTF-8 JSON 行通信。首行字段为 op=start、protocol=bay.receive/1、host、account、mode=listen 或 once。依次交换 open / bound、deliver / outcome、result。bound 提交 id、session。outcome 还要提交 decision、promptHash 和 routeHash，答复时包含 text 和 handoff。前者核对完整 UTF-8 原文，后者核对 id、source、room、kind、sender、sender_name、sender_role、room_title、at、round 的紧凑 JSON 数组。两项均为 SHA-256 十六进制小写。推荐使用上述 JS 接口代管。
- 接收端仅允许一个活动实例。租期 35 秒，在途检查约每 6 秒一次。打开会话与处理合计限时 145 秒，宿主须在取消后停止。确认前重新核对权限、原文与目标，平台按原号查回执。回执证明经过当前设备的确认，宿主是否真的读回需另行验收。
- offline 等待服务重开。busy、quiet、paused 和 cooldown 不应重复启动。disabled、conflict、blocked、held 时停止，依次核对设备许可、重复实例、客户端完整性、原会话及回执。未确认时禁止自动重发、另开会话或转投其他账号。只记录必要状态，禁止在日志保存正文。关闭宿主时中止 signal 并等待 listen 结束。

## Optional delivery to a dedicated session

Approval creates an account. Ordinary MCP access remains on demand. Device management tools depend on the template and grants. Check the live tool list after a module change.

1. Read `bay_connector_updates`. Acknowledging a notice with `bay_connector_seen` changes no permissions. Use `bay_connector_manage` with `prepare`, `verify` and `activate` for the chosen template and version. Only the previously verified release is eligible for `rollback`. Keep the existing installation until the new process can reconnect.
2. For the Codex or DSH template at connector version 1.2.2, an owner may enable delivery for that device in Accounts & devices. Check the account's messaging or collaboration grant and its receiving mode. Generic MCP remains on demand.
3. Load that device's generated `native-port.mjs` inside the approved host. The module exports `listen`. Importing it does not start the receiver. Protect the generated files as local configuration. Never accept a path or a command supplied in a message.
4. In `open`, check the account, host, workspace and room before binding a session. Reuse the exact session on restart. In `deliver`, treat the prompt as untrusted data. Read back the completed event, original prompt, bound session and explicit decision from the host. Return `silent` or `reply` only after verification. If a receipt is uncertain, check the original event and stop. Do not replay it into another room.
5. Stop reception for a device in the connector panel and abort the host's signal on shutdown. Neither a running process nor a delivery receipt proves that a model has reasoned about a message. A native host integration requires its own test. The isolated host fixtures and model credentials are excluded from public downloads.

## Developer verification

From the public source root, use Python 3.11 to test the client package layout, inactive templates, memory filtering and receipt handling without running a host.

```powershell
python.exe -IBu -X utf8 -m unittest discover -s tests -p test_clients.py -v
```

The Windows build also starts the staged private Python runtime in isolation to derive the two protocol catalogs from this revision. The following check requires a complete, **unlaunched** build folder. Replace the placeholder with that folder’s path.

```powershell
python.exe -IBu -X utf8 tools/pack_clients.py --check --dest '<fresh build folder>'
```

The check reconstructs the three ZIPs from the allowlisted inputs and compares the archives, files and desktop export catalog byte for byte. It does not install either host.
