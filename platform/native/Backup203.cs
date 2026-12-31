using System;
using System.Drawing;
using System.IO;
using System.Windows.Forms;

namespace LdcDesktop {
    // These controls only use the private, offline console. No secret enters the web view.
    internal sealed partial class Access13 {
        sealed class BackupState {
            public bool enabled {get;set;}
            public bool current {get;set;}
            public bool manual {get;set;}
            public long at {get;set;}
            public string message {get;set;}
            public string result {get;set;}
            public string folder {get;set;}
            public string path {get;set;}
        }
        sealed class Totals {
            public int accounts {get;set;}
            public int messages {get;set;}
            public int tasks {get;set;}
            public int memories {get;set;}
            public int archives {get;set;}
            public int attachments {get;set;}
            public string Summary() {
                return String.Format(UiLanguage.T("账号 {0}　消息 {1}　任务 {2}\r\n记忆 {3}　档案 {4}　附件 {5}"),
                    accounts,messages,tasks,memories,archives,attachments);
            }
        }

        bool importing;
        string dataPath="",transferFile="";

        bool BackupReply(string op,Reply reply) {
            bool current=op=="export16"||op=="verify16"||op=="commit16";
            if(op=="export16")op="transfer_export";
            else if(op=="verify16")op="transfer_verify";
            else if(op=="commit16")op="import_commit";
            if(op=="history") {
                History(reply.history??new BackupState[0]);
            } else if(op=="auto_enable"||op=="auto_disable"||op=="auto_status") {
                Automatic(reply.automatic);
            } else if(op=="transfer_key") {
                KeyPage(reply.transferKey);
            } else if(op=="transfer_export"||op=="transfer_verify"||op=="import_commit") {
                bool imported=op=="import_commit";
                Page(imported?"迁移完成":op=="transfer_export"?(current?"跨机备份已导出":"迁移包已导出"):
                     (current&&simple?"跨机备份核验完成":"迁移包核验完成"),
                     imported?"请用新口令登录，核对成员与资料。请为新库做独立备份。":
                     "请将恢复码或旧密钥与文件分开保存。换电脑时，从新安装的首次建库页选择「从备份恢复」。");
                Line(reply.counts.Summary(),122,70).ForeColor=ink;
                var f=Field("destination",imported?"新库目录":"备份文件",209,2048);
                f.ReadOnly=true;
                f.Text=imported?dataPath:transferFile;
                f.SelectionStart=f.Text.Length;
                f.ScrollToCaret();
                Line(imported?"设备和登录凭证没有带入。请重新核准助手。":"此文件只包含备份时的资料。请及时备份后续更改。",254,48);
                Message(reply.message);
                if(imported)ButtonAt("loginAfterImport","去登录",395,147,Home,true);
                else ButtonAt("maintenance","返回备份与恢复",367,175,()=>Maintenance(),true);
            } else return false;
            return true;
        }

        void AutoRequest(string op) {
            Request(op,new{op},op=="history"?"正在核对备份历史…":"正在打开自动备份设置…");
        }
        void ToMaintenance() { ButtonAt("back","返回",28,92,()=>Maintenance()); }

        void Automatic(BackupState last) {
            Page("自动备份", "选一个独立的本机文件夹。启用时先备份一次，以后正常停服时自动核验，有变化才新建。锁定或收进托盘不会停服。");
            var path=Field("automaticFolder","备份位置",121,1024);
            path.Text=last.folder??"";
            path.Width=P(280);
            path.SelectionStart=path.Text.Length;
            path.ScrollToCaret();
            ButtonAt("chooseFolder","选择…",450,92,()=>{
                using(var p=new FolderBrowserDialog{Description=UiLanguage.T("选择已存在的独立备份文件夹")}) {
                    if(p.ShowDialog(this)==DialogResult.OK)path.Text=p.SelectedPath;
                }
            },false,117);
            var tag=Line(last.enabled?"已启用 · 正常停服时检查":"未启用",178,32);
            tag.ForeColor=last.enabled?Color.FromArgb(17,122,100):ink;
            Line(simple?"同时保存本机修复目录和 .hxwbak 跨机文件。备份后请用 16 位码核验跨机文件。旧文件会保留。":"推荐选择另一块本地硬盘。只记录最近 16 个备份点，不自动删除旧文件。历史备份不可直接回滚。",220,70);
            Message(last.message,last.result=="failed");
            ToMaintenance();
            if(last.enabled)ButtonAt("auto_disable","停用",136,100,()=>AutoRequest("auto_disable"));
            ButtonAt("auto_enable",last.enabled?"应用并核验":"启用并备份",373,169,()=>{
                if(String.IsNullOrWhiteSpace(path.Text)){Message("请先选择备份文件夹。",true);return;}
                Request("auto_enable",new{op="auto_enable",folder=path.Text},"正在核对本机库并生成独立备份…");
            },true);
        }

        void History(BackupState[] rows) {
            Page("备份历史","显示本版最近 16 个本机备份点。选中一份即可核验。更早的目录仍保留，可以手动选择。");
            ToMaintenance();
            if(rows.Length==0){ Line("暂无备份记录",165,58).ForeColor=ink;return; }
            var list=new ListBox{Name="points",Bounds=Box(28,111,514,138),BorderStyle=BorderStyle.FixedSingle,
                ForeColor=ink,IntegralHeight=false,HorizontalScrollbar=true};
            page.Controls.Add(list);
            var field=Field("selected","备份目录",261,2048);
            field.ReadOnly=true;
            foreach(var row in rows) {
                var time=DateTimeOffset.FromUnixTimeSeconds(row.at).LocalDateTime.ToString("yyyy-MM-dd HH:mm");
                list.Items.Add(time+"   "+UiLanguage.T(row.manual?"手动":"自动")+"   "+UiLanguage.Message(row.message));
            }
            list.SelectedIndexChanged+=(s,e)=>{
                if(list.SelectedIndex<0)return;
                var row=rows[list.SelectedIndex];
                field.Text=row.path;
                field.SelectionStart=field.Text.Length;
                field.ScrollToCaret();
                Message(row.message,!row.current);
            };
            list.SelectedIndex=0;
            ButtonAt("verifyPoint","核验所选备份",370,172,()=>{
                if(list.SelectedIndex<0)return;
                folder=rows[list.SelectedIndex].path;
                Request("verify",new{op="verify",folder},"正在核验所选备份…");
            },true);
        }

        void KeyPage(string key) {
            if(String.IsNullOrEmpty(key)||!key.StartsWith("HXW1-",StringComparison.Ordinal))throw new InvalidDataException();
            Page("保管迁移密钥","请在另一处离线保管这把密钥。它用于打开迁移包，与本机的 A、B 恢复码分开使用。请勿截图或发给助手。");
            var label=Line(key.Substring(0,32)+"\r\n"+key.Substring(32),117,100,true);
            label.Name="key";
            label.Font=codeFace;
            label.TextAlign=ContentAlignment.MiddleCenter;
            label.BackColor=Color.FromArgb(240,246,251);
            label.ForeColor=ink;
            Line("下一页请按顺序输入这两行。幻星湾不会在本机保管密钥。",232,58);
            Message("丢失密钥后无法打开这份迁移包。");
            ToMaintenance();
            ButtonAt("savedKey","已保管，去核对",344,198,()=>Transfer(true,false,key),true);
        }

        void PickTransfer(TextBox path,bool write) {
            using(FileDialog picker=write?(FileDialog)new SaveFileDialog{OverwritePrompt=true,FileName="幻星湾-"+DateTime.Now.ToString("yyyyMMdd-HHmmss")}:
                                         new OpenFileDialog{CheckFileExists=true}) {
                picker.Filter=UiLanguage.T("幻星湾备份 (*.hxwbak)|*.hxwbak");
                picker.DefaultExt="hxwbak";
                picker.AddExtension=true;
                picker.RestoreDirectory=true;
                picker.Title=UiLanguage.T(write?"选择新备份文件的位置":"选择已有的跨机备份或旧迁移包");
                if(picker.ShowDialog(this)==DialogResult.OK)path.Text=picker.FileName;
            }
        }

        void Transfer(bool write,bool load,string expected=null) {
            Page(write?(simple?"导出跨机备份":"导出加密迁移包"):load?"从备份恢复":simple?"核验跨机备份":"核验迁移包",
                write&&simple?"选择一个新文件名，输入本库的 16 位恢复码和当前登录口令。":
                write?"选择未使用的文件名，输入本人口令和单独保管的迁移密钥。第一次使用可在下方生成密钥。":
                load?"选择 .hxwbak 文件并输入 16 位恢复码。旧版迁移包请使用原迁移密钥。通过核验后可重设口令。":
                "输入文件和恢复码，旧版迁移包请用原密钥。只核对资料与数量，不写入本机库。");
            var path=Field("transferFile","备份文件",119,2048);
            path.Text=transferFile;
            path.Width=P(280);
            path.SelectionStart=path.Text.Length;
            path.ScrollToCaret();
            ButtonAt("pick","选择…",450,92,()=>PickTransfer(path,write),false,115);
            var key=Field("transferKey",load?"恢复码或密钥":simple?"恢复码":"迁移密钥",168,140,true);
            var password=write?Field("ownerPassword","登录口令",216,128,true):null;
            if(write&&!simple&&expected==null)
                ButtonAt("transfer_key","生成迁移密钥",140,158,()=>{
                    transferFile=path.Text;
                    Request("transfer_key",new{op="transfer_key"},"正在生成独立密钥…");
                },false,261);
            else if(write&&simple)Line("输入建库时抄下的恢复码，保留原有分组也可以。",258,44);
            else if(write)Line("请回填刚才保管的密钥。允许省略分组空格。",258,44);
            else if(load)Line(UiLanguage.T("新库位置　")+dataPath,220,68,true).ForeColor=ink;
            else Line("请保管好文件和对应的恢复码或密钥。",220,55);
            if(load)Back();else ToMaintenance();
            ButtonAt("inspectTransfer",write?"导出并核验":load?"核验并继续":simple?"核验跨机备份":"核验迁移包",372,170,()=>{
                var secret=CodeInput(key).ToUpperInvariant();
                if(secret.Length==0||String.IsNullOrWhiteSpace(path.Text)||write&&password.TextLength==0) {
                    Message("请填写文件位置、恢复码或密钥以及所需口令。",true);return;
                }
                if(expected!=null&&secret.Replace("-","")!=expected.Replace("-","")) {
                    Message("迁移密钥未能匹配，请核对离线记录。",true);return;
                }
                transferFile=path.Text;
                if(write)Request(simple?"export16":"transfer_export",new{op=simple?"export16":"transfer_export",file=transferFile,key=secret,password=password.Text},
                        "正在核对本人身份并生成加密文件…");
                else {
                    string op=load?"prepare16":"verify16";
                    Request(op,new{op,file=transferFile,key=secret},"正在解密并检查备份文件…");
                }
            },true);
        }

        void ConfirmTransfer(Totals counts) {
            Page("核对迁移内容","备份文件已核验。请核对资料数量和目标目录。尚未写入新库，返回即可取消。");
            Line(counts.Summary(),116,75).ForeColor=ink;
            Line(UiLanguage.T("新库位置　")+dataPath,198,64,true);
            Message(shortCode.Length==0?"沿用这条 16 位码，登录口令请重新设置，设备需重新授权。":"旧包导入后改用一条新恢复码，设备需重新授权。");
            Back();
            ButtonAt("move","继续设置新库",352,190,()=>{if(shortCode.Length==0)Create();else ShowCode();},true);
        }
    }
}
