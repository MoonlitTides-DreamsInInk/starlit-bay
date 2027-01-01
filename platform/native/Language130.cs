// SPDX-License-Identifier: MPL-2.0
using System;
using System.Collections.Generic;
using System.IO;
using System.Text;

namespace LdcDesktop {
    // Local presentation only. Never use this preference for identity, permissions
    // or edition selection. The loopback page reads the same tiny cache file.
    internal static class UiLanguage {
        internal static bool English {get;private set;}
        internal static event Action Changed;
        internal static string Cache {
            get { return Program.FileAt(Program.Formal?"桌面缓存":@"体验数据\桌面缓存"); }
        }
        static string Preference(bool create) {
            string cache=Cache;
            DirectoryInfo dir=Directory.GetParent(cache);
            for(;dir!=null;dir=dir.Parent) {
                if(!dir.Exists || (dir.Attributes&FileAttributes.ReparsePoint)!=0)
                    throw new IOException();
            }
            if(create && !Directory.Exists(cache)) Directory.CreateDirectory(cache);
            if((File.GetAttributes(cache)&FileAttributes.ReparsePoint)!=0) throw new IOException();
            string path=Path.Combine(cache,"ui-language.txt");
            try {
                if((File.GetAttributes(path)&(FileAttributes.Directory|FileAttributes.ReparsePoint))!=0)
                    throw new IOException();
            } catch(FileNotFoundException) {
                if(!create)throw;
            }
            return path;
        }

        internal static void Load() {
            English=false;
            try {
                using(var file=new FileStream(Preference(false),FileMode.Open,FileAccess.Read,FileShare.Read|FileShare.Delete)) {
                    English=file.Length==2 && file.ReadByte()=='e' && file.ReadByte()=='n';
                }
            } catch(IOException) {} catch(UnauthorizedAccessException) {} catch(System.Security.SecurityException) {}
        }

        internal static bool Save(string language) {
            if(language!="en" && language!="zh-CN")return false;
            string owned=null;
            try {
                string path=Preference(true);
                string temp=Path.Combine(Cache, "ui-"+Guid.NewGuid().ToString("N")+".tmp");
                using(var stream=new FileStream(temp,FileMode.CreateNew,FileAccess.Write,FileShare.None)) {
                    owned=temp;
                    var bytes=Encoding.ASCII.GetBytes(language);
                    stream.Write(bytes,0,bytes.Length);
                    stream.Flush(true);
                }
                // Replace only the preference entry. Never truncate a linked file.
                if(File.Exists(path)) File.Replace(temp,path,null);
                else File.Move(temp,path);
                owned=null;
            } catch(IOException) {return false;}
              catch(UnauthorizedAccessException) {return false;}
              catch(System.Security.SecurityException) {return false;}
            finally {
                if(owned!=null)try{ File.Delete(owned); }
                catch(IOException){} catch(UnauthorizedAccessException){} catch(System.Security.SecurityException){}
            }
            bool next=language=="en";
            if(next!=English) {
                English=next;
                var changed=Changed;
                if(changed!=null)changed();
            }
            return true;
        }

        internal static string T(string source) {
            if(!English || String.IsNullOrEmpty(source))return source;
            string result;
            return Words.TryGetValue(source,out result)?result:source;
        }

        // These two fixed service messages end in a filename. Never translate
        // the filename, the contents of any input, or the text of a record.
        internal static string Message(string source) {
            if(!English || String.IsNullOrEmpty(source))return source;
            const string existing="已核验本机和跨机备份。跨机文件为 ";
            const string created="本机备份已核验。跨机文件已保存并读回。";
            if(source.StartsWith(existing,StringComparison.Ordinal))
                return "Local and portable backups verified. "+source.Substring(existing.Length);
            if(source.StartsWith(created,StringComparison.Ordinal))
                return "Local backup verified. Portable file saved and read back. "+source.Substring(created.Length);
            return T(source);
        }

        static readonly Dictionary<string,string> Words=new Dictionary<string,string>(StringComparer.Ordinal) {
            {"幻星湾", "Starlit Bay"},
            {"返回", "Back"},
            {"操作未完成，请检查输入和本机状态。", "Check your input and the local service, then try again."},
            {"本次服务已暂停。可核验备份，或返回登录。", "The service is paused. Verify a backup or return to sign in."},
            {"备份已生成。请继续核验这份副本。", "Backup created. Verify this copy before relying on it."},
            {"核验完成。", "Verification complete."},
            {"允许幻星湾启动后在工作台锁定时保持助手常驻", "Keep authorized assistants connected when the desk is locked"},
            {"建立本机库", "Create a local library"},
            {"首次启用会创建独立的本机库。体验版的数据不会带入，聊天采集保持关闭。", "Create an independent library on this computer. Demo data stays separate and chat collection stays off."},
            {"只需离线保管一条 16 位恢复码。已有 .hxwbak 文件时，可用它和恢复码在新电脑上恢复。", "Keep the 16-character recovery code offline. Already have a .hxwbak file? Use it with the code to restore your data on a new PC."},
            {"只创建我的所有者账号，助手以后自行申请", "Create only my owner account. Assistants will apply later."},
            {"助手首次入驻由你批准。每个账号的个人档案独立保存。", "You approve each new assistant. Every account has its own private archive."},
            {"从备份恢复", "Restore a backup"},
            {"准备恢复码", "Get recovery code"},
            {"正在准备恢复码…", "Preparing your recovery code…"},
            {"本机库暂时无法打开", "Library unavailable"},
            {"已有数据或登记需要核对。本次不会新建或覆盖原库。", "Check the existing data and registration. Your library will stay intact."},
            {"如有独立备份，可先核验备份和本机登记。只有符合条件时才会出现恢复入口。", "Verify your backup and local registration first. A restore option appears only when your backup is eligible."},
            {"核验备份", "Verify backup"},
            {"继续首次登记", "Finish first-time setup"},
            {"工作台已锁定", "Desk locked"},
            {"打开本机工作台", "Sign in to Starlit Bay"},
            {"上次建库中断，请使用原口令继续。工作台会先核对已经完成的步骤。", "Setup was interrupted. Enter your original password to review progress and resume."},
            {"本机已记住密码。可直接进入，也可以手动输入登录口令。", "Your password is saved on this PC. Sign in now or enter a password manually."},
            {"为保护已锁定或上次中断的工作台，请手动输入一次登录口令。", "Enter your password once to reopen a locked or interrupted session."},
            {"使用本人的登录口令。请只在自己的 Windows 账户上记住密码。", "Enter your password. Only save it on your own Windows account."},
            {"登录口令", "Password"},
            {"记住密码", "Save password"},
            {"自动登录", "Auto sign-in"},
            {"●●●●●●●●    已保存", "●●●●●●●●    Saved"},
            {"常驻仅供已授权的助手使用，和本人登录、开机启动分开设置。", "Manage assistant access, sign-in and Windows startup separately."},
            {"暂停服务", "Pause service"},
            {"正在正常停服并核对本机库…", "Stopping and checking the local library…"},
            {"收起到托盘", "Hide in tray"},
            {"备份与恢复", "Backup & restore"},
            {"点 × 收起书桌，保持登录。右键托盘图标可锁定或正常停服。", "Close with × to stay signed in. Right-click the tray icon to lock or exit."},
            {"助手服务正在运行。需要备份与恢复时，请先暂停服务。", "Assistants are connected. Pause the service before managing backups."},
            {"保存的登录信息不可用，请输入口令重新登录。", "Saved sign-in is unavailable. Please enter your password."},
            {"正在清除本机保存的密码…", "Removing the saved password…"},
            {"清除保存的密码", "Forget password"},
            {"仅限本机当前 Windows 账户。正常停服后生效。", "Applies to this Windows account after a clean shutdown."},
            {"正常打开时将自动进入书桌。请勿在共用账户上启用。", "The desk will open automatically. Avoid this option on shared accounts."},
            {"正在关闭自动登录…", "Turning off auto sign-in…"},
            {"下次需要点击登录。", "You'll need to click Sign in next time."},
            {"继续登记", "Resume setup"},
            {"解锁工作台", "Unlock desk"},
            {"进入工作台", "Sign in"},
            {"请输入登录口令。", "Enter your password."},
            {"正在核对本人身份…", "Verifying your identity…"},
            {"正在核对身份并启动本机服务…", "Verifying your identity and starting the service…"},
            {"取消本次登录", "Cancel sign-in"},
            {"已取消本次自动登录。", "Auto sign-in canceled for this session."},
            {"本机库", "Local library"},
            {"保管 16 位恢复码", "Save your recovery code"},
            {"请把下面 4 组字符抄在纸上，和备份分开保管。请勿截图、发给助手或写进文件名。", "Write all four groups on paper. Store it separately from backups. Keep the code out of screenshots, chats and filenames."},
            {"重装或换电脑时，用这条码和一份 .hxwbak 文件恢复。丢失恢复码将无法打开该备份。", "You need this code and a .hxwbak file to restore after a reinstall or on another PC. A lost code cannot be recovered."},
            {"建库后无法查看原码。现在返回首页会作废本次新码。", "You cannot view this code again after setup. Going back now invalidates it."},
            {"已抄好，去核对", "I saved it. Continue"},
            {"核对恢复码", "Check recovery code"},
            {"请按顺序输入刚才抄下的 16 位字符。可省略分组空格，字母大小写均可。", "Enter the 16 characters in order. Spaces are optional. Letter case does not matter."},
            {"恢复码", "Recovery code"},
            {"日常登录时使用单独设置的口令。", "Set a separate password for everyday sign-in."},
            {"重新查看", "Show again"},
            {"确认恢复码", "Confirm code"},
            {"恢复码未能匹配，请重新核对。", "The recovery code does not match. Check your paper copy."},
            {"设置新库身份", "Set up your new library"},
            {"创建本人身份", "Create your owner account"},
            {"请设置你的显示名。登录口令为 15 至 128 个字符，不能全为空白。", "Choose a display name and a password of 15–128 characters. Include at least one non-space character."},
            {"显示名", "Display name"},
            {"确认口令", "Confirm"},
            {"原设备均需重新授权，本次不会开启常驻。", "Reauthorize devices later. Assistant connections stay off."},
            {"常驻仅供本机已授权的助手接入。Windows 登录时启动需另行开启。", "Only approved assistants can connect. Set Windows startup separately."},
            {"恢复到新库", "Restore"},
            {"建库并进入", "Create & sign in"},
            {"请填写本人的显示名，去掉首尾空格及尖括号。", "Enter your name without angle brackets or extra spaces at either end."},
            {"登录口令至少需要 15 个字符，不能全为空白。", "Use at least 15 characters, including at least one non-space character."},
            {"两次输入的口令不一致。", "The passwords do not match."},
            {"正在重新核对迁移包并建立新库，请勿中断…", "Checking the transfer file and creating a new library. Please wait…"},
            {"正在创建空白本机库和你的账号，请稍候…", "Creating your empty library and owner account…"},
            {"此时工作台已停服。备份请选择安装目录以外的独立文件夹，核验时请直接选择 HXW-20- 开头的备份子目录。", "Service stopped. Back up outside the install folder. To verify, select the backup subfolder starting with HXW-20-."},
            {"文件夹", "Folder"},
            {"选择…", "Browse…"},
            {"选择备份父目录或要核验的备份目录", "Select a backup destination or a backup folder to verify"},
            {"新建或自动备份会同时保存 .hxwbak 文件。换电脑请保留该文件和 16 位恢复码。", "Each backup includes a .hxwbak file. Keep it and your 16-character code to restore on another PC."},
            {"本机备份用于原安装补缺。换电脑前，请另做加密迁移包。", "A local backup repairs this installation. Export an encrypted file to move to another PC."},
            {"自动备份", "Auto backup"},
            {"备份历史", "History"},
            {"导出跨机备份", "Export backup"},
            {"导出迁移包", "Export transfer"},
            {"核验跨机备份", "Check .hxwbak"},
            {"核验迁移包", "Check transfer"},
            {"仅支持在原电脑、原 Windows 账户和本机登记下恢复。", "Restore on the original PC with the same Windows account and local registration."},
            {"请先选择文件夹。", "Select a folder first."},
            {"正在创建独立备份…", "Creating an independent backup…"},
            {"正在核验备份和本机状态…", "Checking the backup and local library…"},
            {"新建备份", "Back up"},
            {"准备恢复", "Restore…"},
            {"恢复本机库", "Restore local library"},
            {"请核对本机备份目录，填入 16 位恢复码。恢复后需要重新绑定助手。", "Check the local backup folder and enter your 16-character code. Reconnect assistants after restoring."},
            {"恢复只用于补回缺失或中断的数据。恢复后需重新绑定助手。请核对下方目录并填入两份恢复码。", "Restore only missing or interrupted data. Check the folder, enter both codes and reconnect assistants afterward."},
            {"备份目录", "Backup folder"},
            {"恢复码 A", "Code A"},
            {"恢复码 B", "Code B"},
            {"我已核对备份目录，同意在原位置恢复", "I checked the folder and agree to restore in place"},
            {"确认恢复", "Restore now"},
            {"请填入 16 位恢复码。", "Enter your 16-character recovery code."},
            {"请按 A、B 顺序填入两份 64 位恢复码。", "Enter both 64-character recovery codes, A first, then B."},
            {"正在恢复并核验本机数据，请勿中断…", "Restoring and checking local data. Please wait…"},
            {"账号 {0}　消息 {1}　任务 {2}\r\n记忆 {3}　档案 {4}　附件 {5}", "Accounts {0}    Messages {1}    Tasks {2}\r\nMemories {3}    Records {4}    Attachments {5}"},
            {"迁移完成", "Transfer complete"},
            {"跨机备份已导出", "Portable backup exported"},
            {"迁移包已导出", "Transfer file exported"},
            {"跨机备份核验完成", "Portable backup verified"},
            {"迁移包核验完成", "Transfer file verified"},
            {"请用新口令登录，核对成员与资料。请为新库做独立备份。", "Sign in with your new password, check the members and data, then make a separate backup of the new library."},
            {"请将恢复码或旧密钥与文件分开保存。换电脑时，从新安装的首次建库页选择「从备份恢复」。", "Store the code or legacy key apart from the file. On a new PC, choose Restore a backup during setup."},
            {"新库目录", "New library"},
            {"备份文件", "Backup file"},
            {"设备和登录凭证没有带入。请重新核准助手。", "Devices and sign-in details stay behind. Approve assistants again."},
            {"此文件只包含备份时的资料。请及时备份后续更改。", "This file reflects one point in time. Back up later changes regularly."},
            {"去登录", "Sign in"},
            {"返回备份与恢复", "Back to backups"},
            {"正在核对备份历史…", "Checking backup history…"},
            {"正在打开自动备份设置…", "Opening automatic backup settings…"},
            {"选一个独立的本机文件夹。启用时先备份一次，以后正常停服时自动核验，有变化才新建。锁定或收进托盘不会停服。", "Use a separate folder. Back up now, then on clean exit if data changed. Locking or hiding keeps the service running."},
            {"备份位置", "Destination"},
            {"选择已存在的独立备份文件夹", "Select an existing, separate backup folder"},
            {"已启用 · 正常停服时检查", "On · Checks on clean shutdown"},
            {"未启用", "Off"},
            {"同时保存本机修复目录和 .hxwbak 跨机文件。备份后请用 16 位码核验跨机文件。旧文件会保留。", "Each backup includes local repair data and a portable .hxwbak file. Check the file with your 16-character code. Older files are retained."},
            {"推荐选择另一块本地硬盘。只记录最近 16 个备份点，不自动删除旧文件。历史备份不可直接回滚。", "Prefer a separate drive. History lists the last 16 backups. Old files are retained but cannot roll back the library."},
            {"停用", "Turn off"},
            {"应用并核验", "Apply & verify"},
            {"启用并备份", "Enable & back up"},
            {"请先选择备份文件夹。", "Select a backup destination."},
            {"正在核对本机库并生成独立备份…", "Checking the library and creating an independent backup…"},
            {"显示本版最近 16 个本机备份点。选中一份即可核验。更早的目录仍保留，可以手动选择。", "Select one of the 16 most recent local backups to verify. For older backups, select the folder manually."},
            {"暂无备份记录", "No backups yet"},
            {"手动", "Manual"},
            {"自动", "Automatic"},
            {"核验所选备份", "Verify selected"},
            {"正在核验所选备份…", "Checking the selected backup…"},
            {"保管迁移密钥", "Save your transfer key"},
            {"请在另一处离线保管这把密钥。它用于打开迁移包，与本机的 A、B 恢复码分开使用。请勿截图或发给助手。", "Store this key offline, apart from codes A and B. It opens your transfer file. Never capture or send it to an assistant."},
            {"下一页请按顺序输入这两行。幻星湾不会在本机保管密钥。", "Enter both lines in order on the next page. This PC will not retain the key."},
            {"丢失密钥后无法打开这份迁移包。", "If you lose the key, you cannot open this file."},
            {"已保管，去核对", "I saved the key. Continue"},
            {"幻星湾备份 (*.hxwbak)|*.hxwbak", "Starlit Bay backup (*.hxwbak)|*.hxwbak"},
            {"选择新备份文件的位置", "Choose a new backup file"},
            {"选择已有的跨机备份或旧迁移包", "Select a portable backup or legacy transfer file"},
            {"导出加密迁移包", "Export encrypted transfer file"},
            {"选择一个新文件名，输入本库的 16 位恢复码和当前登录口令。", "Choose a new filename. Enter the 16-character recovery code and current password for this library."},
            {"选择未使用的文件名，输入本人口令和单独保管的迁移密钥。第一次使用可在下方生成密钥。", "Choose a new filename. Enter your password and separate transfer key. You can create a key below."},
            {"选择 .hxwbak 文件并输入 16 位恢复码。旧版迁移包请使用原迁移密钥。通过核验后可重设口令。", "Choose a .hxwbak file and enter your code, or the original key for a legacy file. Set a new password after verification."},
            {"输入文件和恢复码，旧版迁移包请用原密钥。只核对资料与数量，不写入本机库。", "Choose a backup and enter its code or legacy key. This checks the contents and counts without changing the library."},
            {"恢复码或密钥", "Code or key"},
            {"迁移密钥", "Transfer key"},
            {"生成迁移密钥", "Generate key"},
            {"正在生成独立密钥…", "Generating a separate key…"},
            {"输入建库时抄下的恢复码，保留原有分组也可以。", "Enter the code you saved at setup. You can keep the grouping."},
            {"请回填刚才保管的密钥。允许省略分组空格。", "Enter the key you saved. Spaces between groups are optional."},
            {"新库位置　", "New library    "},
            {"请保管好文件和对应的恢复码或密钥。", "Keep the file and its recovery code or key safe."},
            {"导出并核验", "Export & verify"},
            {"核验并继续", "Verify & continue"},
            {"请填写文件位置、恢复码或密钥以及所需口令。", "Provide the file path, code or key, and password if required."},
            {"迁移密钥未能匹配，请核对离线记录。", "The transfer key does not match. Check your offline copy."},
            {"正在核对本人身份并生成加密文件…", "Checking your identity and creating the encrypted file…"},
            {"正在解密并检查备份文件…", "Decrypting and checking the backup…"},
            {"核对迁移内容", "Review the transfer"},
            {"备份文件已核验。请核对资料数量和目标目录。尚未写入新库，返回即可取消。", "Backup verified. Check the counts and destination. Nothing has been written yet. Go back to cancel."},
            {"沿用这条 16 位码，登录口令请重新设置，设备需重新授权。", "Keep the 16-character code, set a new password, then reauthorize devices."},
            {"旧包导入后改用一条新恢复码，设备需重新授权。", "Legacy files require a new recovery code. Reauthorize devices afterward."},
            {"继续设置新库", "Continue setup"},
            {"还有内容未保存", "Unsaved changes"},
            {"返回工作台", "Go back"},
            {"导入 Codex 历史对话…","Import Codex history…"},
            {"将正常停服并打开本机导入向导。助手会暂时断开。进入向导不会读取对话，继续吗？","Stop services and open the local import wizard? Assistants will disconnect temporarily. Opening the wizard does not read conversations."},
            {"幻星湾 · 托盘菜单", "Starlit Bay · Tray menu"},
            {"幻星湾 · 双端隔离验证 1.2.5", "Starlit Bay · Isolated test 1.2.5"},
            {"幻星湾 · 单机正式版 1.2.5", "Starlit Bay · Standalone 1.2.5"},
            {"幻星湾 · 合成体验 1.2.5", "Starlit Bay · Demo 1.2.5"},
            {"上次程序更新未完成，请用原更新包继续。", "The last update was interrupted. Resume with the original update package."},
            {"请从登记的单机安装打开幻星湾。正式库和体验数据不能混用。", "Open the registered Starlit Bay installation. Keep installed libraries and demo data separate."},
            {"桌面窗口出现异常，请等待正常停服后重开。", "The desk encountered a problem. Wait for a clean shutdown before reopening."},
            {"无法启动工作台。请确认本机目录可用，保留原安装和数据。", "Cannot start Starlit Bay. Keep the installation and data. Check that the local folder is accessible."},
            {"正在准备工作台…", "Getting your desk ready…"},
            {"最小化", "Minimize"},
            {"关闭", "Close"},
            {"各有星光，共有归处。", "Every star has a home."},
            {"双端隔离验证  1.2.5", "Isolated test  1.2.5"},
            {"单机正式版  1.2.5", "Standalone  1.2.5"},
            {"桌面体验版  1.2.5", "Desktop demo  1.2.5"},
            {"采集已关闭", "Collection off"},
            {"合成体验  ·  采集已关闭", "Demo  ·  Collection off"},
            {"请使用本次本机工作台入口。", "Open the current local workspace."},
            {"本次工作台入口无效。", "This workspace link is invalid."},
            {" · 书桌", " · Desk"},
            {"幻星湾工作台", "Starlit Bay workspace"},
            {"无法初始化桌面窗口。请确认 WebView2 运行环境可用后再试。", "Cannot open the desktop window. Check the WebView2 Runtime."},
            {"未能加载本机工作台，请检查本机服务是否正常。", "Cannot load the workspace. Check the local service."},
            {"桌面窗口的显示进程已退出，请重新打开工作台。", "The display process stopped. Reopen the workspace."},
            {"另存副本", "Save a copy"},
            {"本地副本 (*", "Local copy (*"},
            {"正在自动备份并核对本机资料…", "Backing up and verifying local data…"},
            {"本机服务已正常停止，但自动备份没有通过核验。请保留原件，检查备份位置并重做。", "Service stopped. Auto backup could not be verified. Keep your originals, check the backup location and try again."},
            {"正在检查本机运行环境…", "Checking this computer…"},
            {"正在打开体验空间…", "Opening the demo…"},
            {"正在连接隔离的 Codex 与 DSH…", "Connecting isolated Codex and DSH clients…"},
            {"首次启动，正在创建体验空间…", "Preparing your first demo workspace…"},
            {"正在创建合成成员的私人空间…", "Creating private spaces for demo members…"},
            {"正在核对体验成员…", "Checking demo members…"},
            {"正在连接工作台模块…", "Connecting workspace modules…"},
            {"正在准备书桌资料…", "Preparing your desk…"},
            {"正在打开工作台…", "Opening your desk…"},
            {"未收到正常停服确认，请保留本目录，先不要重复启动。", "Clean shutdown was not confirmed. Keep this folder and wait before restarting."},
            {"没有找到可用的 Microsoft Edge WebView2 运行时。请检查本机环境后重试。", "Microsoft Edge WebView2 Runtime is unavailable. Check your installation and try again."},
            {"无法打开内嵌窗口，请确认 WebView2 运行时和本目录的写入权限。", "Cannot open the app window. Check the WebView2 Runtime and write access to this folder."},
            {"程序文件不完整。请核对安装目录及随包运行环境。", "Some program files are missing. Check the installation and bundled runtime."},
            {"与本机服务的连接中断，请保留当前目录。", "The local service disconnected. Keep this folder."},
            {"双端验证只允许从 X 盘本版原目录运行。请检查程序完整性，普通体验可选择幻星湾.exe。", "Run isolated verification only from its original directory. For the demo, open 幻星湾.exe."},
            {"隔离客户端未能启动。请核对本机 Codex、Node.js 和 DSH 是否可用。未改用日常会话。", "Isolated clients could not start. Check Codex, Node.js and DSH. No personal sessions were used."},
            {"安装核验未通过。请保留原目录，核对安装登记和程序文件。", "Installation check failed. Keep the original folder and verify registration and program files."},
            {"未能打开本机库。请保留原目录，核对上次停服状态和本机账户。", "Cannot open the local library. Keep the original folder. Check the last shutdown and Windows account."},
            {"本机模块启动失败，请保留原目录并核对程序文件。", "A local module failed to start. Keep the original folder and check the program files."},
            {"停服后未能完成核验，请保留本机数据。", "Verification after shutdown failed. Keep your local data."},
            {"本机服务异常退出，请保留原安装和数据。", "The service stopped unexpectedly. Keep the installation and data."},
            {"底座文件核验未通过。请将完整体验包解压到新目录。", "Base files failed verification. Extract the entire preview to a fresh folder."},
            {"没有打开合成体验库。请确认原路径和 Windows 账户未改变，目录可写，且上一次已正常停服。", "Cannot open the demo. Check the path, Windows account, write access and previous shutdown."},
            {"未能启动桌面服务，请确认本机文件完整。", "Cannot start the desktop service. Check the local files."},
            {"停服核验未通过，请保留当前体验目录。", "Shutdown verification failed. Keep this demo folder."},
            {"工作台服务异常退出，请先保留当前体验目录。", "The service stopped unexpectedly. Keep this demo folder."},
            {"本机入口已断开，请保留原安装并重新打开。", "The local connection was lost. Keep the installation and reopen it."},
            {"本机入口已关闭，请保留原安装并重新打开。", "The local service closed. Keep the installation and reopen it."},
            {"已锁定", "Locked"},
            {"未锁定", "Unlocked"},
            {"待登录", "Signed out"},
            {"幻星湾   ·   ", "Starlit Bay   ·   "},
            {"显示书桌", "Show desk"},
            {"打开本机入口", "Open sign-in"},
            {"锁定工作台", "Lock desk"},
            {"正常停服并退出", "Stop service and exit"},
            {"退出", "Exit"},
            {" · 单击解锁", " · Click to unlock"},
            {" · 单击恢复", " · Click to restore"},
            {" · 单击打开", " · Click to open"},
            {"交流", "Messages"},
            {"协作", "Projects"},
            {"档案室", "Archive"},
            {"书桌", "Desk"},
            {"工作台", "Workspace"},
            {"工作台窗口启动失败，请核对运行环境。", "Cannot open the workspace. Check the runtime."},
            {"关闭窗口", "Close window"},
            {" · 正在锁定", " · Locking"},
            {"锁定未确认，已请求停服。", "Lock unconfirmed. A service shutdown has been requested."},
            {"正在正常停服并核对合成库…", "Stopping and checking demo data…"},
            {"正在关闭本机入口…", "Closing local sign-in…"},
            {"{0} 秒后自动登录，可按 Esc 取消。", "Auto sign-in after {0}s. Esc cancels."},
            {"未能保存语言设置。请检查工作台缓存目录是否可写。", "Cannot save the language. Check write access to the desktop cache."},
            {"放弃并锁定工作台", "Discard and lock"},
            {"放弃并正常停服并退出", "Discard and exit"},
            {"放弃并关闭窗口", "Discard and close"},
            {"锁定工作台会丢失未保存的内容。如果正在保存，请等保存完成后再试。", "Locking will discard unsaved work. If saving is in progress, wait for it to finish."},
            {"正常停服并退出会丢失未保存的内容。如果正在保存，请等保存完成后再试。", "Exiting will discard unsaved work. If saving is in progress, wait for it to finish."},
            {"关闭窗口会丢失未保存的内容。如果正在保存，请等保存完成后再试。", "Closing this window will discard unsaved work. Wait for any save to finish."},
            {"请使用 15 至 128 个字符的口令，不能全为空白或含控制符。", "Choose a 15–128 character password with no control characters and at least one non-space character."},
            {"请填写 1 至 24 字的显示名，去掉首尾空格和特殊控制符。", "Use 1–24 characters for your name. Avoid control characters and spaces at the ends."},
            {"请重新输入登录口令。", "Please enter your password again."},
            {"未能保存登录设置。请核对本机目录，或取消记住后重试。", "Cannot save sign-in settings. Check the local folder or turn off Save password."},
            {"未能清除保存的登录信息，请核对本机目录。", "Cannot clear the saved sign-in. Check the local folder."},
            {"自动登录需要先记住密码。", "Save your password to enable auto sign-in."},
            {"已清除本机保存的密码，自动登录已关闭。", "Saved password removed. Auto sign-in is off."},
            {"已关闭自动登录，仍可使用保存的密码。", "Auto sign-in is off. You can still use the saved password."},
            {"本轮服务已暂停，可备份或核验。下次启动仍按原常驻设置运行。", "Service paused. You can back up or verify now. Your connection settings will apply at next launch."},
            {"工作台已锁定，本机服务已暂停。", "Desk locked. Local service paused."},
            {"本次操作未完成，请核对输入和本机登记。", "Check your input and local registration, then try again."},
            {"未能恢复常驻，请核对本机状态并登录。", "Could not reconnect assistants. Check local status and sign in."},
            {"当前状态不支持此操作，请核对本机入口。", "This action is unavailable. Check the local sign-in screen."},
            {"已核对上次中断时的最新确认记录。请检查收件与任务进度，正常停服后核验备份。", "Previous operations checked. Review your inbox and tasks. Verify backups after stopping the service."},
            {"未能核对本机库或模块文件。请保留原目录，先核验最近一次完整备份。", "Library or modules unverified. Keep the folder and verify the latest full backup first."},
            {"请选择本机备份目录。", "Select a local backup folder."},
            {"请使用独立的本机绝对路径。", "Use the full path to a separate local folder."},
            {"独立备份已生成并读回。可再次核验，请继续保管原件。", "Independent backup created and read back. Keep the originals."},
            {"请输入本库的 16 位恢复码。", "Enter this library's 16-character recovery code."},
            {"已恢复并核对。请用原口令登录，常驻与助手连接需重新核准。", "Restored and verified. Sign in with the previous password and reapprove assistants."},
            {"备份可读，但无法确认上次中断前的主库登记与最新变更。请保留原库和备份，勿覆盖。", "Backup readable. Registration and recent changes remain unverified. Keep both originals intact."},
            {"备份可读，但数据、授权或恢复点已变化，或上次停服状态未确认。请保留原件，先核对本机资料。", "Backup readable. Data, permissions or restore point changed, or shutdown is unconfirmed. Keep all originals."},
            {"备份有效，本机有缺失或待继续的恢复。请按本库提示核对恢复码。", "Valid backup. To repair missing data or resume recovery, confirm your recovery code."},
            {"备份已核验，当前资料完整，无需恢复。", "Backup verified. Local data is complete. No restore needed."},
            {"本机已停服，但自动备份未能确认。请保留原件，检查备份位置并重做。", "Service stopped. Auto backup unconfirmed. Keep the originals, check the folder and try again."},
            {"请核对备份文件位置和对应的恢复码或密钥。", "Check the backup path and its code or key."},
            {"请使用本机绝对路径。", "Use a full local file path."},
            {"未开启自动备份。", "Auto backup is off."},
            {"自动备份记录无法核验。请保留原库，手动核对最近的独立备份。", "Cannot verify backup history. Keep your library and check the latest independent backup."},
            {"请保留原库，检查备份盘和目录是否仍在原处。更换目录后需要重新选择。", "Keep your library. Check the backup drive and folder. Choose the folder again if it moved."},
            {"自动备份未通过核验。请保留原库，检查可用空间和目录权限，停服后手动备份。", "Auto backup unverified. Keep your library. Check disk space and permissions, then back up manually."},
            {"上次自动备份未确认完成。请保留原库，先核验备份。", "Last backup unconfirmed. Keep your library and verify the backup first."},
            {"请选择已存在、可写的本机独立目录，避开 S 盘、程序目录、已有备份和链接。", "Choose a separate local writable folder outside S, the app and backups. Avoid links."},
            {"已启用自动备份。正常停服时会核验备份，有变化再新建。", "Enabled. Each clean shutdown verifies the backup and saves changes."},
            {"已关闭自动备份，保留原有备份和记录。", "Auto backup disabled. Files and history retained."},
            {"手动备份已生成并核验。", "Manual backup created and verified."},
            {"手动备份已完成，历史记录未更新。请保留本次备份位置。", "Backup completed. History was not updated. Keep a note of the location."},
            {"本机资料缺失或有变化，自动备份已暂停。请保留原库，先核验最近的备份。", "Local data changed or is missing. Backup paused. Keep the library and check the latest backup."},
            {"上次停服已核验，资料没有变化，沿用原备份。", "Last shutdown verified. No changes. Previous backup retained."},
            {"恢复尚未完成。请保留原库，先用原备份继续恢复。", "Restore incomplete. Keep the original library and resume with the same backup."},
            {"原备份未能读回，已另建并核验新备份，原目录保留。", "Old backup unreadable. Created and verified a new copy. Original folder retained."},
            {"上次停服已新建并核验独立备份。", "Last shutdown created and verified an independent backup."},
            {"备份目录不可用，请核对原备份盘。", "Backup folder unavailable. Check the original drive."},
            {"历史记录，不可回滚。", "Older backup. Cannot roll back."},
            {"本次未能核验，请保留原件并手动检查。", "Check failed. Keep the originals and verify manually."},
            {"无法核实上次中断后的登记。请保留原库和全部备份。", "Registration unconfirmed. Keep your library and all backups."},
            {"匹配本库，可补缺或续办。", "Matches this library. Repair or resume available."},
            {"匹配本库，目前无需恢复。", "Matches this library. No restore needed."},
            {"请核对这份备份的 16 位恢复码和文件完整性。原文件没有改动。", "Check the 16-character code and backup integrity. Original unchanged."},
            {"恢复设置无法核对。请保留本机库和之前的跨机备份，不要重建原库。", "Cannot verify recovery settings. Keep the library and older portable backups. Do not rebuild the library."},
            {"本机备份已保存，跨机文件未能核验。请保留旧文件，检查空间和设置后重试。", "Local backup saved. Portable file unverified. Keep old copies and check disk space and settings."},
            {"业务内容超过单包 512 MiB，未更新跨机备份。请保留原库。", "Portable backup exceeds 512 MiB. No update made. Keep your library."},
            {"跨机备份已解密，业务资料已核对。请保管好原文件和 16 位码。", "Portable backup decrypted and checked. Keep the original file and code safe."},
            {"跨机备份已导出并用本库恢复码解密核验。", "Portable backup exported and verified with this library's recovery code."},
            {"备份发布登记与现有记录不符，请保留原库及备份，勿覆盖或移除。", "Backup registration mismatch. Keep the original library and backups intact."},
            {"备份不完整、已变化或与原安装及 Windows 账户不符，请保留原件。", "Backup incomplete, changed or from another installation or account. Keep the originals."},
            {"请使用本库最近一次有效备份。禁止覆盖已有内容或把后续写入、撤权倒退。", "Use the latest valid backup. You cannot undo later edits or permission changes."},
            {"上次恢复尚未完成，请选择同一份完整备份继续恢复。", "Select the same full backup to finish restoring."},
            {"请选择已存在的独立本机备份目录，避开程序、数据目录和链接。", "Choose an existing independent folder outside the app and data directories. Avoid links."},
            {"业务内容不完整、版本不支持或本机状态无法核对。请保留原库和备份。", "Data incomplete, version unsupported or state unverified. Keep the original library and backup."},
            {"仅可恢复到从未建库的新安装。已有目录、身份和数据不会被覆盖。", "Restore requires a fresh installation. Existing folders, identities and data stay intact."},
            {"请先核对原库并正常停服，完成待处理的本机恢复后再导出。", "Check the library, stop the service and finish any pending restore before exporting."},
            {"迁移包的业务内容超过 512 MiB，未生成迁移包。", "Transfer exceeds 512 MiB. No file created."},
            {"迁移未完成，新库未开放。请保留原库和迁移包，在新的独立安装重试。", "Transfer incomplete. Keep your original library and transfer file. Retry in a new installation."},
            {"加密迁移包已生成并解密读回。请将迁移密钥与文件分开保管。", "Transfer encrypted and read back. Store the key separately from the file."},
            {"迁移包已解密并核对业务记录。仅可恢复到未建库的新安装，设备需重新申请。", "Transfer verified. Restore to a fresh installation and reauthorize devices."},
            {"新库已恢复并逐项读回。请用新口令登录，重新核准设备。待归档内容需本人确认。", "Library restored and checked. Use the new password, approve devices and confirm pending archives."},
            {"仅支持本版单机库。", "Use a local library for this version."},
            {"上次迁移未完成，保留原件并从新的独立安装重试。", "Transfer unfinished. Keep the originals. Retry in a new installation."},
            {"恢复完成，请保管好 16 位码并重新核准设备和备份位置。", "Restored. Store your 16-character code safely. Check devices and backup location again."},
            {"接入请求不完整。", "Incomplete connection request."},
            {"请使用本机入口。", "Connect through the local app."},
            {"请先暂停常驻服务，再进行离线维护。", "Pause background services before offline maintenance."},
            {"请先核对本机库。", "Check the local library first."},
            {"请先核验本机库和备份。", "Verify the local library and backup first."},
            {"请先确认本机身份并重新核对恢复码。", "Confirm your local identity and recheck the recovery code first."},
            {"请先验证要恢复的迁移包。", "Verify the transfer file before restoring."},
            {"请在正常停服后管理自动备份。", "Stop the service before managing automatic backups."},
            {"请核对本人口令。", "Check your password."},
            {"请核对迁移密钥、口令、文件完整性和独立路径。原文件不会被覆盖。", "Check the transfer key, password, file integrity and location. Original files stay intact."},
            {"请选择独立备份目录。", "Choose a separate backup folder."},
            {"请重新准备恢复码或核验备份。", "Prepare the recovery code or verify the backup again."},
            {"请重新核对本机常驻设置。", "Recheck local background service settings."},
            {"请重新登录。", "Please sign in again."},
            {"请重新选择要创建的库。", "Select the library to create again."},
            {"迁移未完成，已阻止打开半成品。请保留原库和迁移包，在新的独立安装中重试。", "Incomplete transfers cannot open. Keep the original library and transfer file. Retry in a new installation."},
            {"单机工作台已退出，请重新登录。", "The desktop app closed. Sign in again."},
            {"单机登记与这份主库不匹配，请保留原目录。", "Local registration does not match this library. Keep the original folder."},
            {"没有待完成的首次登记。", "No registration pending."},
            {"目录已经存在，请勿重新初始化。", "Folder already exists. Do not initialize it again."},
            {"请使用这份工作台的单机目录。", "Use the local folder for this installation."},
            {"请先核实这份单机库已认领并正常停服。", "Check that the local library has an owner and the service stopped normally."},
            {"请按顺序核对两份恢复材料。", "Check both recovery codes in order."},
            {"首次登记尚未完成，请保留现场。不能覆盖已有成员或重新建库。", "Registration unfinished. Keep existing files. You cannot overwrite members or recreate the library."},
            {"无法核对恢复码或本机登记。也可在新安装中用 .hxwbak 文件恢复。", "Code or registration check failed. You can restore a .hxwbak file in a fresh installation."},
            {"请选择一个未使用的跨机备份文件名。", "Choose a new file name for your portable backup."},
            {"跨机备份未确认。请核对 16 位码、所有者口令、未使用的文件名和独立位置。", "Backup unverified. Check the code and owner password. Use a new file name in a separate folder."},
            {"仅支持本版单机数据目录。", "Use the local data folder for this release."},
            {"停服后模块文件缺失或变化，请先核验最近的完整备份。", "Module files changed or missing since shutdown. Verify the latest full backup first."},
            {"单机工作台或维护操作正在运行，请先正常停服并退出。", "Desktop or maintenance active. Stop the service and exit first."},
            {"模块文件缺失或变化，请先核验最近的完整备份。", "Module files missing or changed. Verify the latest full backup first."},
            {"请先完成本版首次登记。", "Complete registration first."},
            {"常驻授权已失效，请重新登录。", "Background permission expired. Sign in again."},
            {"常驻设置已失效。", "Background settings expired."},
            {"底座接口版本不符。", "Platform API version mismatch."},
            {"未能核对常驻设置。", "Could not verify background settings."},
            {"请先核对本次登录。", "Check this sign-in first."},
            {"请先登录管理界面。", "Sign in as an administrator first."},
            {"请核对常驻设置。", "Check background settings."},
            {"管理员显示名与已有成员重复，请另选显示名。", "That name is already in use. Choose another administrator name."},
            {"请先核验迁移包。", "Verify the transfer file first."},
            {"请将迁移包保存在独立目录。", "Save the transfer file in a separate folder."},
            {"请按顺序核对新库的两份恢复码。", "Check both new library recovery codes in order."},
        };
    }
}
