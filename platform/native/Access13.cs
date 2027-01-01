using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace LdcDesktop {
    // The login and offline maintenance screens live outside the web view.
    // Only the redirected stdin/stdout pair carries credentials.
    internal sealed partial class Access13 : Form {
        sealed class Reply {
            public bool ok {get;set;}
            public string state {get;set;}
            public string message {get;set;}
            public string error {get;set;}
            public string code {get;set;}
            public bool simple {get;set;}
            public string folder {get;set;}
            public string home {get;set;}
            public string transferKey {get;set;}
            public BackupState automatic {get;set;}
            public BackupState[] history {get;set;}
            public Totals counts {get;set;}
            public bool eligible {get;set;}
            public bool resident {get;set;}
            public bool active {get;set;}
            public bool rememberLogin {get;set;}
            public bool autoLogin {get;set;}
            public bool canUseSaved {get;set;}
            public bool invalidLogin {get;set;}
        }

        readonly JavaScriptSerializer json=new JavaScriptSerializer();
        readonly Action<string> send;
        readonly Color ink=DeskStyle.Ink;
        readonly Color muted=DeskStyle.Muted;
        readonly Color blue=DeskStyle.Blue;
        readonly Font titleFace,codeFace;
        readonly float scale;
        Panel page,banner;
        // Only translatable UI labels belong here. Never retain input values,
        // paths, recovery codes or account names in a language binding.
        readonly Dictionary<Control,string> captions=new Dictionary<Control,string>();
        Label note;
        string state, operation, initialPassword, folder="";
        string shortCode="";
        bool simple;
        bool resident,initialResident,rememberLogin,autoLogin,canUseSaved,invalidLogin;
        internal bool Active {get;private set;}
        internal bool Busy {get{return operation!=null;}}
        internal bool LoginPending {get{return operation=="login";}}

        internal readonly bool ManuallyLocked;
        internal bool Locked {get{return Active||ManuallyLocked;}}
        const int HeaderLift=76;
        readonly Bitmap lake;

        internal Access13(Icon icon,Action<string> send,bool manualLock) {
            ManuallyLocked=manualLock;
            this.send=send;
            Icon=icon;
            Text=Program.Caption;
            BackColor=Color.White;
            ForeColor=ink;
            AutoScaleMode=AutoScaleMode.None;
            StartPosition=FormStartPosition.CenterScreen;
            FormBorderStyle=FormBorderStyle.FixedDialog;
            MaximizeBox=false;
            Font=new Font("Microsoft YaHei UI",10F);
            titleFace=new Font(Font.FontFamily,16F,FontStyle.Bold);
            codeFace=new Font("Consolas",15F,FontStyle.Bold);
            scale=DeviceDpi/96F;
            ClientSize=new Size(P(570),P(426+HeaderLift));
            lake=DeskStyle.Banner(P(514),P(110),scale);
            AutoScroll=true;
        }

        int P(int n) {return (int)Math.Round(n*scale);}
        Rectangle Box(int x,int y,int w,int h) {return new Rectangle(P(x),P(y+HeaderLift),P(w),P(h));}

        void Bind(Control control,string text) {
            captions[control]=text;
            Apply(control,text);
        }
        void Apply(Control control,string source) {
            if(control is TextBox)control.AccessibleName=UiLanguage.T(source);
            else control.Text=UiLanguage.T(source);
        }
        // Choose the language before entering the setup or recovery flow. Update
        // the initial screen in place so input, consent and focus are preserved.
        void LanguageOption(TextBox password=null,bool saved=false) {
            var language=new DeskButton(false) {Name="language",Text=UiLanguage.English?"简体中文":"English",
                Bounds=new Rectangle(P(389),P(12),P(107),P(33)),TabStop=true};
            banner.Controls.Add(language);
            language.Click+=(s,e)=>{
                if(Busy)return;
                CancelCountdown();
                if(!UiLanguage.Save(UiLanguage.English?"zh-CN":"en")) {
                    Message("未能保存语言设置。请检查工作台缓存目录是否可写。",true);
                    return;
                }
                Text=Program.Caption;
                language.Text=UiLanguage.English?"简体中文":"English";
                foreach(var pair in captions)Apply(pair.Key,pair.Value);
                if(saved)SetCue(password.Handle,0x1501,new IntPtr(1),UiLanguage.T("●●●●●●●●    已保存"));
                note.Text=UiLanguage.Message(noteSource);
            };
        }

        Label Line(string text,int y,int height=28,bool raw=false) {
            var l=new Label {Text=text,UseMnemonic=false,Bounds=Box(28,y,514,height),
                             ForeColor=muted,TextAlign=ContentAlignment.MiddleLeft};
            if(!raw)Bind(l,text);
            page.Controls.Add(l);
            return l;
        }

        void Page(string heading,string summary) {
            CancelCountdown();
            AcceptButton=null;
            captions.Clear();
            noteSource="";
            if(page!=null)page.Dispose();
            page=new DeskPage{Size=new Size(P(570),P(426+HeaderLift)),BackColor=Color.White};
            Controls.Add(page);
            banner=new Panel{BackgroundImage=lake,BackgroundImageLayout=ImageLayout.None,
                Bounds=new Rectangle(P(28),P(18),lake.Width,lake.Height)};
            page.Controls.Add(banner);
            var brand=new Label{BackColor=Color.Transparent,ForeColor=Color.White,
                Bounds=new Rectangle(P(51),P(18),P(130),P(26)),TextAlign=ContentAlignment.MiddleLeft};
            var title=new Label{UseMnemonic=false,BackColor=Color.Transparent,
                ForeColor=Color.White,Font=titleFace,Bounds=new Rectangle(P(19),P(47),P(480),P(44)),
                TextAlign=ContentAlignment.MiddleLeft};
            Bind(brand,"幻星湾");
            Bind(title,heading);
            banner.Controls.Add(brand);
            banner.Controls.Add(title);
            Line(summary,62,51);
            note=Line("",306,52,true);
            note.Name="message";
            page.Controls.Add(new Panel{BackColor=Color.FromArgb(221,232,242),Bounds=Box(28,361,514,1)});
        }

        string noteSource="";
        void Message(string text,bool failed=false) {
            noteSource=text??"";
            note.Text=UiLanguage.Message(noteSource);
            note.ForeColor=failed?Color.FromArgb(162,52,30):blue;
        }

        TextBox Field(string name,string caption,int y,int max,bool secret=false) {
            var l=Line(caption,y);
            l.Width=P(108);
            l.ForeColor=ink;
            var b=new TextBox{Name=name,AccessibleName=caption,BorderStyle=BorderStyle.None,Bounds=Box(150,y+5,382,23),
                              MaxLength=max,UseSystemPasswordChar=secret};
            Bind(b,caption);
            DeskStyle.Field(page,b,P(10),P(6));
            return b;
        }

        Button ButtonAt(string name,string caption,int x,int w,Action click,bool primary=false,int y=374) {
            var b=new DeskButton(primary){Name=name,Text=caption,
                             Bounds=Box(x,y,w,36),BackColor=primary?blue:Color.White,
                             ForeColor=primary?Color.White:blue,Cursor=Cursors.Hand};
            Bind(b,caption);
            b.Click+=(s,e)=>{if(!Busy)click();};
            page.Controls.Add(b);
            return b;
        }

        void Back() {ButtonAt("back","返回",28,92,()=>Home());}

        void Request(string op,object data,string message) {
            if(Busy)return;
            CancelCountdown();
            string wire=json.Serialize(data);
            operation=op;
            foreach(Control c in page.Controls) {
                var box=c as TextBox;
                if(box!=null&&box.UseSystemPasswordChar)box.Clear();
                if(c is Button||box!=null||c is CheckBox)c.Enabled=false;
            }
            Message(message);
            send(wire);
        }

        internal void ToTray() {
            if(!Locked||Busy)return;
            // Discard a partially entered password and any unsaved change to the checkbox.
            Home();
            Hide();
        }

        [System.Runtime.InteropServices.DllImport("user32.dll")]
        static extern bool IsWindowVisible(IntPtr hwnd);
        [System.Runtime.InteropServices.DllImport("user32.dll")]
        static extern bool ShowWindow(IntPtr hwnd,int command);

        internal void Reveal() {
            if(!Visible) {
                var area=Screen.FromControl(this).WorkingArea;
                Height=Math.Min(Height,area.Height-16);
                Width=Math.Min(Width,area.Width-16);
                Show();
            }
            if(WindowState==FormWindowState.Minimized)WindowState=FormWindowState.Normal;
            // A hidden launch can consume the first Show while WinForms already
            // reports Visible. Repair only this form on an explicit restore.
            const int SW_SHOW=5;
            if(Visible && IsHandleCreated && !IsWindowVisible(Handle))ShowWindow(Handle,SW_SHOW);
            Activate();
        }

        internal void Receive(string line,bool foregroundStart) {
            var reply=json.Deserialize<Reply>(line);
            if(reply==null)throw new InvalidDataException();
            var op=operation;
            operation=null;
            if(!String.IsNullOrEmpty(reply.home))dataPath=reply.home;
            if(!String.IsNullOrEmpty(reply.state))state=reply.state;
            if(state!="new"&&state!="ready"&&state!="pending"&&state!="locked")throw new InvalidDataException();
            rememberLogin=reply.rememberLogin;
            autoLogin=reply.autoLogin;
            canUseSaved=reply.canUseSaved;
            invalidLogin=reply.invalidLogin;
            resident=reply.resident;
            simple=reply.simple;
            Active=reply.active;
            if(Active&&(state!="ready"||!resident))throw new InvalidDataException();
            if(!reply.ok||!String.IsNullOrEmpty(reply.error)) {
                if(op=="backup"||op=="verify"||op=="restore"||op=="auto_status"||op=="auto_enable"||
                   op=="auto_disable"||op=="history"||op=="transfer_export"||op=="transfer_verify"||op=="export16"||op=="verify16")Maintenance();
                else Home();
                Message(reply.error??"操作未完成，请检查输入和本机状态。",true);
                return;
            }
            if(BackupReply(op,reply))return;
            if((op=="generate16"||op=="prepare16")&&state=="new") {
                importing=op=="prepare16";
                shortCode=reply.code??"";
                if(shortCode.Length!=16&&(!importing||shortCode.Length!=0))throw new InvalidDataException();
                if(importing)ConfirmTransfer(reply.counts);else ShowCode();
            } else if(op=="create16"&&state=="ready"&&initialPassword!=null) {
                var password=initialPassword;
                initialPassword=null;
                Login(password,initialResident);
                initialResident=false;
            } else if(op=="pause"&&!Active&&state=="ready") {
                Maintenance();
                Message(reply.message??"本次服务已暂停。可核验备份，或返回登录。");
            } else if(op=="backup"||op=="verify") {
                if(!String.IsNullOrEmpty(reply.folder))folder=reply.folder;
                Maintenance(op=="verify"&&reply.eligible);
                Message(reply.message??(op=="backup"?"备份已生成。请继续核验这份副本。":"核验完成。"));
            } else {
                Home(foregroundStart&&String.IsNullOrEmpty(reply.message));
                if(!String.IsNullOrEmpty(reply.message))Message(reply.message);
            }
        }

        CheckBox ResidentChoice(int y,bool initial) {
            var value=new CheckBox{Name="resident",Text="允许幻星湾启动后在工作台锁定时保持助手常驻",
                FlatStyle=FlatStyle.System,ForeColor=ink,Checked=initial,Bounds=Box(28,y,514,34)};
            Bind(value,value.Text);
            page.Controls.Add(value);
            return value;
        }

        void Home(){Home(false);}

        void Home(bool startAuto) {
            shortCode="";
            importing=false;
            transferFile="";
            initialPassword=null;
            if(state=="new") {
                Page("建立本机库","首次启用会创建独立的本机库。体验版的数据不会带入，聊天采集保持关闭。");
                LocationLine();
                Line("只需离线保管一条 16 位恢复码。已有 .hxwbak 文件时，可用它和恢复码在新电脑上恢复。",170,54);
                var agree=new CheckBox {Name="consent",Text="只创建我的所有者账号，助手以后自行申请",
                                        Bounds=Box(28,245,514,36)};
                Bind(agree,agree.Text);
                page.Controls.Add(agree);
                Message("助手首次入驻由你批准。每个账号的个人档案独立保存。");
                ButtonAt("import","从备份恢复",28,152,()=>Transfer(false,true));
                var next=ButtonAt("generate","准备恢复码",394,148,
                    ()=>Request("generate16",new{op="generate16"},"正在准备恢复码…"),true);
                LanguageOption();
                next.Enabled=false;
                agree.CheckedChanged+=(s,e)=>next.Enabled=agree.Checked;
                return;
            }
            if(state=="locked") {
                Page("本机库暂时无法打开","已有数据或登记需要核对。本次不会新建或覆盖原库。");
                LocationLine();
                Line("如有独立备份，可先核验备份和本机登记。只有符合条件时才会出现恢复入口。",184,55);
                LanguageOption();
                ButtonAt("maintenance","核验备份",394,148,()=>Maintenance(),true);
                return;
            }
            bool pending=state=="pending";
            bool saved=!pending&&canUseSaved;
            Page(pending?"继续首次登记":Locked?"工作台已锁定":"打开本机工作台",pending?
                "上次建库中断，请使用原口令继续。工作台会先核对已经完成的步骤。":
                saved?"本机已记住密码。可直接进入，也可以手动输入登录口令。":
                rememberLogin?"为保护已锁定或上次中断的工作台，请手动输入一次登录口令。":
                "使用本人的登录口令。请只在自己的 Windows 账户上记住密码。");
            LocationLine();
            var pass=Field("password","登录口令",174,128,true);
            bool adjusting=false;
            var remember=LoginOption("rememberLogin","记住密码",28,rememberLogin);
            var auto=LoginOption("autoLogin","自动登录",172,autoLogin);
            if(pending)remember.Visible=auto.Visible=false;
            if(saved) {
                // A cue only. The control and clipboard never hold a saved password.
                SetCue(pass.Handle,0x1501,new IntPtr(1),UiLanguage.T("●●●●●●●●    已保存"));
            }
            var choice=ResidentChoice(246,resident);
            Line("常驻仅供已授权的助手使用，和本人登录、开机启动分开设置。",277,28);
            if(Active) {
                ButtonAt("pause","暂停服务",28,130,()=>
                    Request("pause",new{op="pause"},"正在正常停服并核对本机库…"));
                ButtonAt("hide","收起到托盘",171,135,ToTray);
            } else if(!pending)ButtonAt("maintenance","备份与恢复",28,136,()=>Maintenance());
            if(!pending)Message("点 × 收起书桌，保持登录。右键托盘图标可锁定或正常停服。");
            if(Active)Message("助手服务正在运行。需要备份与恢复时，请先暂停服务。");
            if(invalidLogin)Message("保存的登录信息不可用，请输入口令重新登录。",true);
            Action forget=()=>Request("forget_login",new{op="forget_login"},"正在清除本机保存的密码…");
            if(!pending&&(rememberLogin||invalidLogin)) {
                var clear=ButtonAt("forgetLogin","清除保存的密码",394,148,forget,false,207);
                clear.Height=P(32);
            }
            remember.CheckedChanged+=(s,e)=>{
                if(adjusting)return;
                CancelCountdown();
                if(!remember.Checked) {
                    adjusting=true;
                    auto.Checked=false;
                    adjusting=false;
                    if(rememberLogin||invalidLogin)forget();
                } else Message("仅限本机当前 Windows 账户。正常停服后生效。");
            };
            auto.CheckedChanged+=(s,e)=>{
                if(adjusting)return;
                CancelCountdown();
                if(auto.Checked) {
                    adjusting=true;
                    remember.Checked=true;
                    adjusting=false;
                    Message("正常打开时将自动进入书桌。请勿在共用账户上启用。");
                } else if(autoLogin) {
                    Request("disable_auto_login",new{op="disable_auto_login"},"正在关闭自动登录…");
                } else Message("下次需要点击登录。");
            };
            choice.CheckedChanged+=(s,e)=>CancelCountdown();
            pass.TextChanged+=(s,e)=>CancelCountdown();
            pass.MouseDown+=(s,e)=>CancelCountdown();
            var loginButton=ButtonAt("login",pending?"继续登记":Locked?"解锁工作台":"进入工作台",394,148,()=>{
                CancelCountdown();
                if(pass.TextLength==0&&!(saved&&remember.Checked)){Message("请输入登录口令。",true);return;}
                if(pending)Login(pass.Text,choice.Checked);
                else Request("login",new{op="login",password=pass.TextLength==0?null:pass.Text,
                    resident=choice.Checked,rememberLogin=remember.Checked,autoLogin=auto.Checked},
                    Active?"正在核对本人身份…":"正在核对身份并启动本机服务…");
            },true);
            LanguageOption(pass,saved);
            AcceptButton=loginButton;
            ActiveControl=saved?(Control)loginButton:pass;
            if(startAuto&&saved&&auto.Checked)StartCountdown(loginButton);
        }

        [System.Runtime.InteropServices.DllImport("user32.dll",EntryPoint="SendMessageW",CharSet=System.Runtime.InteropServices.CharSet.Unicode)]
        static extern IntPtr SetCue(IntPtr hwnd,int message,IntPtr wParam,string text);

        CheckBox LoginOption(string name,string text,int x,bool selected) {
            var box=new CheckBox{Name=name,Text=text,Checked=selected,FlatStyle=FlatStyle.System,
                                 Bounds=Box(x,206,135,34),ForeColor=ink,Cursor=Cursors.Hand};
            Bind(box,text);
            page.Controls.Add(box);
            return box;
        }

        Timer countdown;
        Button cancelOnce;

        void StartCountdown(Button login) {
            int seconds=3;
            note.Width=P(355);
            cancelOnce=ButtonAt("cancelAuto","取消本次登录",394,148,CancelCountdown,false,314);
            CancelButton=cancelOnce;
            string countdownText=UiLanguage.T("{0} 秒后自动登录，可按 Esc 取消。");
            Message(String.Format(countdownText,seconds));
            countdown=new Timer{Interval=1000};
            countdown.Tick+=(s,e)=>{
                if(!Visible||Busy||WindowState==FormWindowState.Minimized){CancelCountdown();return;}
                if(--seconds>0){Message(String.Format(countdownText,seconds));return;}
                CancelCountdown();
                login.PerformClick();
            };
            countdown.Start();
        }

        void CancelCountdown() {
            if(countdown==null)return;
            countdown.Stop();
            countdown.Dispose();
            countdown=null;
            CancelButton=null;
            cancelOnce.Visible=false;
            cancelOnce=null;
            note.Width=P(514);
            Message("已取消本次自动登录。");
        }

        void LocationLine() {
            var b=new TextBox{ReadOnly=true,Name="location",AccessibleName="本机库",Multiline=true,WordWrap=true,
                Text=dataPath,Bounds=Box(40,122,490,35),BackColor=DeskStyle.Wash,
                ForeColor=blue,BorderStyle=BorderStyle.None,TabStop=false};
            Bind(b,b.AccessibleName);
            DeskStyle.Field(page,b,P(12),P(7));
        }

        void Login(string password,bool enableResident) {
            Request("login",new{op="login",password,resident=enableResident},
                Active?"正在核对本人身份…":"正在核对身份并启动本机服务…");
        }

        void ShowCode() {
            Page("保管 16 位恢复码","请把下面 4 组字符抄在纸上，和备份分开保管。请勿截图、发给助手或写进文件名。");
            string[] blocks=new string[4];
            for(int i=0;i<4;i++)blocks[i]=shortCode.Substring(4*i,4);
            var label=Line(String.Join("  ",blocks),126,83,true);
            label.Name="recoveryCode";
            label.Font=codeFace;
            label.TextAlign=ContentAlignment.MiddleCenter;
            label.BackColor=Color.FromArgb(240,246,251);
            label.ForeColor=ink;
            Line("重装或换电脑时，用这条码和一份 .hxwbak 文件恢复。丢失恢复码将无法打开该备份。",228,58);
            Message("建库后无法查看原码。现在返回首页会作废本次新码。");
            Back();
            ButtonAt("saved","已抄好，去核对",365,177,ConfirmCode,true);
        }

        static string CodeInput(TextBox field) {return field.Text.Replace(" ","").Trim();}
        static string ShortInput(TextBox field) {return CodeInput(field).Replace("-","").ToUpperInvariant();}

        void ConfirmCode() {
            Page("核对恢复码","请按顺序输入刚才抄下的 16 位字符。可省略分组空格，字母大小写均可。");
            var code=Field("confirm","恢复码",153,48,true);
            Line("日常登录时使用单独设置的口令。",218,48);
            Back();
            ButtonAt("show","重新查看",136,116,ShowCode);
            AcceptButton=ButtonAt("confirmCode","确认恢复码",394,148,()=>{
                if(ShortInput(code)!=shortCode) {Message("恢复码未能匹配，请重新核对。",true);return;}
                Create();
            },true);
            ActiveControl=code;
        }

        void Create() {
            Page(importing?"设置新库身份":"创建本人身份","请设置你的显示名。登录口令为 15 至 128 个字符，不能全为空白。");
            var name=Field("name","显示名",120,24);
            var pass=Field("password","登录口令",167,128,true);
            var again=Field("again","确认口令",214,128,true);
            var choice=ResidentChoice(264,false);
            if(importing) {
                choice.Visible=false;
                Line("原设备均需重新授权，本次不会开启常驻。",265);
            }
            Message("常驻仅供本机已授权的助手接入。Windows 登录时启动需另行开启。");
            Back();
            ButtonAt("create",importing?"恢复到新库":"建库并进入",394,148,()=>{
                if(String.IsNullOrWhiteSpace(name.Text)||name.Text!=name.Text.Trim()||name.Text.IndexOfAny(new[]{'<','>'})>=0) {
                    Message("请填写本人的显示名，去掉首尾空格及尖括号。",true);return;
                }
                if(pass.TextLength<15||String.IsNullOrWhiteSpace(pass.Text)) {
                    Message("登录口令至少需要 15 个字符，不能全为空白。",true);return;
                }
                if(pass.Text!=again.Text) {Message("两次输入的口令不一致。",true);return;}
                if(importing) {
                    Request("commit16",new{op="commit16",code=shortCode,name=name.Text,password=pass.Text,consent=true},
                        "正在重新核对迁移包并建立新库，请勿中断…");
                    shortCode="";
                    return;
                }
                initialPassword=pass.Text;
                initialResident=choice.Checked;
                Request("create16",new{op="create16",code=shortCode,name=name.Text,password=initialPassword,consent=true},
                    "正在创建空白本机库和你的账号，请稍候…");
                shortCode="";
            },true);
            ActiveControl=name;
        }

        void Maintenance(bool eligible=false) {
            Page("备份与恢复","此时工作台已停服。备份请选择安装目录以外的独立文件夹，核验时请直接选择 HXW-20- 开头的备份子目录。");
            var path=Field("folder","文件夹",135,1024);
            path.Text=folder;
            path.Width=P(280);
            path.SelectionStart=path.TextLength;
            path.ScrollToCaret();
            ButtonAt("browse","选择…",450,92,()=>{
                using(var picker=new FolderBrowserDialog{Description=UiLanguage.T("选择备份父目录或要核验的备份目录")}) {
                    if(picker.ShowDialog(this)==DialogResult.OK)path.Text=picker.SelectedPath;
                }
            },false,130);
            if(state=="ready") {
                Line(simple?"新建或自动备份会同时保存 .hxwbak 文件。换电脑请保留该文件和 16 位恢复码。":"本机备份用于原安装补缺。换电脑前，请另做加密迁移包。",177,44);
                ButtonAt("automatic","自动备份",28,114,()=>AutoRequest("auto_status"),false,233);
                ButtonAt("history","备份历史",152,114,()=>AutoRequest("history"),false,233);
                ButtonAt("transfer",simple?"导出跨机备份":"导出迁移包",276,126,()=>Transfer(true,false),false,233);
                ButtonAt("inspect",simple?"核验跨机备份":"核验迁移包",412,130,()=>Transfer(false,false),false,233);
            } else Line("仅支持在原电脑、原 Windows 账户和本机登记下恢复。",196,54);
            Action<string> ask=op=>{
                if(String.IsNullOrWhiteSpace(path.Text)){Message("请先选择文件夹。",true);return;}
                folder=path.Text;
                Request(op,new{op,folder},op=="backup"?"正在创建独立备份…":"正在核验备份和本机状态…");
            };
            Back();
            if(state=="ready")ButtonAt("backup","新建备份",151,116,()=>ask("backup"));
            ButtonAt("verify","核验备份",282,116,()=>ask("verify"),!eligible);
            if(eligible) {
                var restore=ButtonAt("restore","准备恢复",413,129,Restore,true);
                path.TextChanged+=(s,e)=>restore.Enabled=false;
            }
        }

        void Restore() {
            Page("恢复本机库",simple?"请核对本机备份目录，填入 16 位恢复码。恢复后需要重新绑定助手。":"恢复只用于补回缺失或中断的数据。恢复后需重新绑定助手。请核对下方目录并填入两份恢复码。");
            var path=Field("source","备份目录",124,1024);
            path.ReadOnly=true;
            path.Text=folder;
            path.SelectionStart=folder.Length;
            path.ScrollToCaret();
            var a=Field("a",simple?"恢复码":"恢复码 A",175,96,true);
            var b=simple?null:Field("b","恢复码 B",222,96,true);
            var agree=new CheckBox{Name="restoreConsent",Text="我已核对备份目录，同意在原位置恢复",
                                   Bounds=Box(28,263,514,34)};
            Bind(agree,agree.Text);
            page.Controls.Add(agree);
            ButtonAt("back","返回",28,92,()=>Maintenance());
            var restore=ButtonAt("confirmRestore","确认恢复",394,148,()=>{
                var codes=simple?new[]{ShortInput(a)}:new[]{CodeInput(a),CodeInput(b)};
                if(simple&&codes[0].Length!=16){Message("请填入 16 位恢复码。",true);return;}
                if(!simple&&(codes[0].Length!=64||codes[1].Length!=64)){Message("请按 A、B 顺序填入两份 64 位恢复码。",true);return;}
                Request("restore",new{op="restore",folder,pair=codes},"正在恢复并核验本机数据，请勿中断…");
            },true);
            restore.Enabled=false;
            agree.CheckedChanged+=(s,e)=>restore.Enabled=agree.Checked;
            ActiveControl=a;
        }

        protected override void Dispose(bool disposing) {
            if(disposing) {
                CancelCountdown();
                captions.Clear();
                initialPassword=null;
                shortCode="";
                if(lake!=null)lake.Dispose();
                titleFace.Dispose();
                codeFace.Dispose();
            }
            base.Dispose(disposing);
        }
    }
}
