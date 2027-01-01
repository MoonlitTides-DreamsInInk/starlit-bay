using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Timer = System.Windows.Forms.Timer;

namespace LdcDesktop {
    internal sealed partial class Workbench : ApplicationContext {
        readonly Startup intro;
        readonly Icon icon;
        readonly List<DeskView> windows=new List<DeskView>();
        readonly Timer activation=new Timer{Interval=240};
        readonly EventWaitHandle request;
        CoreWebView2Environment web;
        DeskView prepared;
        bool firstRun;
        Process host;
        DeskView recent;
        NotifyIcon tray;
        Access13 access;
        readonly Dictionary<string,LiveImport125> importers=new Dictionary<string,LiveImport125>();
        readonly HashSet<string> watches=new HashSet<string>();
        Form destination;
        bool readingSources;
        bool following;
        bool formalRunning,keepAssistants,locking;
        Uri deferredDesk;
        // Restore may arrive before the host reports the first login screen.
        // Activation affects visibility only, never the permission to auto-login.
        readonly bool startedInTray=Array.IndexOf(Environment.GetCommandLineArgs(),"--tray",1)>=0;
        bool startInTray;
        bool ending, stopping, approved, closing, restoring;
        [System.Runtime.InteropServices.DllImport("user32.dll")]
        static extern bool ShowWindow(IntPtr window, int command);
        string error;
        internal Workbench(EventWaitHandle request) {
            this.request=request;
            startInTray=startedInTray;
            icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath) ?? SystemIcons.Application;
            intro=new Startup(icon);
            intro.FormClosing+=(s,e)=>{if(!ending){e.Cancel=true;Stop();}};
            activation.Tick+=(s,e)=>{if(request.WaitOne(0)){
#if DESK_CHECK
                Log("CHECK  received activation event");
#endif
                Restore();
            }};
            UiLanguage.Changed+=RefreshLanguage;
            Application.Idle+=Start;
        }

        void RefreshLanguage() {
            if(ending||stopping)return;
            intro.RefreshLanguage();
            if(tray!=null)MakeTray();
            foreach(var win in windows.ToArray()) {
                if(win.IsDisposed || win.RefreshTitle==null)continue;
                try { win.RefreshTitle(); }
                catch(InvalidOperationException) {}
                catch(System.Runtime.InteropServices.COMException) {}
            }
        }

        static Task<CoreWebView2Environment> EnvironmentForDesk() {
            return CoreWebView2Environment.CreateAsync(null,UiLanguage.Cache,
                new CoreWebView2EnvironmentOptions("--disable-background-networking --disable-sync --no-first-run"));
        }

        async void Start(object s, EventArgs args) {
            Application.Idle-=Start;
            if(startInTray)GC.KeepAlive(intro.Handle);
            else intro.Show();
            activation.Start();
            bool verified=false;
            string step="runtime";
            try {
                CoreWebView2Environment.SetLoaderDllFolderPath(Program.FileAt("lib"));
                CoreWebView2Environment.GetAvailableBrowserVersionString(null);
                step="bundle";
                var info=new ProcessStartInfo {
                    FileName=Program.FileAt(@"core\app\runtime\python.exe"),
                    Arguments=@"-IBu -X utf8 desktop\host.py"+(Program.Pair?" --pair15":Program.Formal?" --formal":startInTray?"":" --splash"),
                    WorkingDirectory=Program.Root,UseShellExecute=false,CreateNoWindow=true,
                    StandardOutputEncoding=new UTF8Encoding(false,true),
                    RedirectStandardInput=true,RedirectStandardOutput=true,RedirectStandardError=true
                };
                host=Process.Start(info);
                host.ErrorDataReceived+=(sender,e)=>{};
                host.BeginErrorReadLine();
                host.StandardInput.BaseStream.WriteByte((byte)'1');
                host.StandardInput.BaseStream.Flush();
                if(stopping)host.StandardInput.Close();
                step="service";
                string line;
                while((line=await host.StandardOutput.ReadLineAsync())!=null) {
                    if(line=="STOPPED") {verified=true;continue;}
                    if(line=="STOPPING") {ShowStop();continue;}
                    if(Program.Formal&&line=="BACKINGUP") {
                        if(stopping)intro.Note("正在自动备份并核对本机资料…");
                        continue;
                    }
                    if(Program.Formal&&line=="BACKUP_WARNING") {
                        if(stopping)error="本机服务已正常停止，但自动备份没有通过核验。请保留原件，检查备份位置并重做。";
                        continue;
                    }
                    if(line.StartsWith("ERROR ",StringComparison.Ordinal)) {
                        if(error==null)error=Explain(line.Substring(6));
                        continue;
                    }
                    if(stopping)continue;
                    if(line.StartsWith("IMPORT125 ",StringComparison.Ordinal)){
                        if(!locking && formalRunning){
                            var decode=new System.Web.Script.Serialization.JavaScriptSerializer {MaxJsonLength=8388608};
                            var message=decode.Deserialize<LiveImport125.Reply>(line.Substring(10));
                            if(message.@event=="sources"){readingSources=false;ChooseSource(message);continue;}
                            LiveImport125 importer;
                            if(message.route==null||!importers.TryGetValue(message.route,out importer)||importer.IsDisposed)continue;
                            importer.Receive(message);
                            if(message.auto)watches.Add(message.route);else watches.Remove(message.route);
                            if(following!=(watches.Count>0)){following=watches.Count>0;MakeTray();}
                            if(message.@event!="progress")foreach(var window in windows.ToArray())
                                ImportNotice(window,message.@event=="done"||message.@event=="update");
                        }
                        continue;
                    }
                    if(Program.Formal&&line=="RESIDENT") {
                        if(formalRunning||access==null||!access.LoginPending)throw new InvalidDataException();
                        keepAssistants=true;
                        continue;
                    }
                    if(Program.Formal&&line.StartsWith("FORMAL ",StringComparison.Ordinal)) {
                        if(formalRunning&&!locking)throw new InvalidDataException();
                        bool backFromLock=locking;
                        bool foregroundStart=access==null&&!backFromLock&&!startedInTray;
                        if(access==null) {
                            intro.Hide();
                            access=new Access13(icon,SendFormal,backFromLock);
                            access.FormClosing+=(sender,e)=>{
                                if(ending)return;
                                e.Cancel=true;
                                if(e.CloseReason==CloseReason.WindowsShutDown){Stop();return;}
                                if(access.Busy)return;
                                if(access.ManuallyLocked&&tray!=null&&tray.Visible)access.ToTray();
                                else Stop();
                            };
                        }
                        bool wasActive=access.Active;
                        access.Receive(line.Substring(7),foregroundStart);
                        if(backFromLock) {
                            if(access.Active!=keepAssistants)throw new InvalidDataException();
                            formalRunning=keepAssistants=locking=false;
                        }
                        if(backFromLock||wasActive!=access.Active||(startInTray&&tray==null))MakeTray();
                        if(!startInTray&&!access.Visible)access.Reveal();
                        continue;
                    }
                    if(line=="VERIFY")intro.Note("正在检查本机运行环境…");
                    if(line=="REOPEN")intro.Note("正在打开体验空间…");
                    if(line=="CREATE"){firstRun=true;intro.Note(Program.Pair?"正在连接隔离的 Codex 与 DSH…":"首次启动，正在创建体验空间…");}
                    if(!Program.Formal && line.StartsWith("SPACE ",StringComparison.Ordinal)) {
                        intro.Note(firstRun?"正在创建合成成员的私人空间…":"正在核对体验成员…",line.Substring(6).Replace("/"," / "));
                        // The host has verified and opened the private demo directory.
                        if(!startInTray && web==null) {
                            step="view";
                            web=await EnvironmentForDesk();
                            step="service";
                            if(stopping)continue;
                            prepared=new DeskView(web,icon,Open,Failed);
                            prepared.Prepare();
                        }
                    }
                    if(line=="MODULE")intro.Note("正在连接工作台模块…");
                    if(line=="ARCHIVE")intro.Note("正在准备书桌资料…");
                    if(line.StartsWith("READY ",StringComparison.Ordinal)) {
                        if(Program.Formal) {
                            if(access==null||!access.LoginPending)throw new InvalidDataException();
                            formalRunning=true;
                            access.Dispose();
                            access=null;
                            if(!startInTray)intro.Show();
                        }
                        step="view";
                        intro.Note("正在打开工作台…");
                        var uri=new Uri(line.Substring(6));
                        new DeskPolicy(uri);
                        if(web==null)web=await EnvironmentForDesk();
                        if(stopping)continue;
                        MakeTray();
                        if(startInTray) {
                            deferredDesk=uri;
#if DESK_CHECK
                            if(intro.Visible || !tray.Visible || windows.Count!=0)throw new Exception("tray state");
                            Log("PASS  仅在托盘启动，不显示启动框和书桌，单独请求恢复窗口");
                            request.Set();
#endif
                        } else Open(uri);
                        step="service";
                    }
                }
                await Task.Run(()=>host.WaitForExit());
                if(!verified && error==null && !(stopping && web==null && host.ExitCode==0))
                    error="未收到正常停服确认，请保留本目录，先不要重复启动。";
            } catch(Exception ex) {
                if(error==null) error=(step=="runtime"?"没有找到可用的 Microsoft Edge WebView2 运行时。请检查本机环境后重试。":
                    step=="view"?"无法打开内嵌窗口，请确认 WebView2 运行时和本目录的写入权限。":
                    step=="bundle"?"程序文件不完整。请核对安装目录及随包运行环境。":
                    "与本机服务的连接中断，请保留当前目录。");
#if DESK_CHECK
                error+=" ["+step+" "+ex.GetType().Name+" "+ex.HResult+"]";
#else
                GC.KeepAlive(ex);
#endif
                Stop();
            }
            if(error!=null&&host!=null) {
                try { await Task.Run(()=>host.WaitForExit(30000)); } catch(InvalidOperationException) {}
            }
            Finish();
        }

        static string Explain(string stage) {
            if(Program.Pair && stage=="VERIFY")return "双端验证只允许从 X 盘本版原目录运行。请检查程序完整性，普通体验可选择幻星湾.exe。";
            if(Program.Pair && stage=="PAIR")return "隔离客户端未能启动。请核对本机 Codex、Node.js 和 DSH 是否可用。未改用日常会话。";
            if(Program.Formal) {
                switch(stage) {
                    case "VERIFY":return "安装核验未通过。请保留原目录，核对安装登记和程序文件。";
                    case "OPEN":return "未能打开本机库。请保留原目录，核对上次停服状态和本机账户。";
                    case "MODULE":return "本机模块启动失败，请保留原目录并核对程序文件。";
                    case "STOP":return "停服后未能完成核验，请保留本机数据。";
                    default:return "本机服务异常退出，请保留原安装和数据。";
                }
            }
            switch(stage) {
                case "VERIFY":return "底座文件核验未通过。请将完整体验包解压到新目录。";
                case "OPEN":return "没有打开合成体验库。请确认原路径和 Windows 账户未改变，目录可写，且上一次已正常停服。";
                case "MODULE":return "未能启动桌面服务，请确认本机文件完整。";
                case "STOP":return "停服核验未通过，请保留当前体验目录。";
                default:return "工作台服务异常退出，请先保留当前体验目录。";
            }
        }

        void SendFormal(string json) {
            if(ending||stopping||access==null||formalRunning)return;
            var bytes=Encoding.UTF8.GetBytes(json+"\n");
            try {
                host.StandardInput.BaseStream.Write(bytes,0,bytes.Length);
                host.StandardInput.BaseStream.Flush();
            } catch(IOException) {Failed("本机入口已断开，请保留原安装并重新打开。");}
              catch(InvalidOperationException) {Failed("本机入口已关闭，请保留原安装并重新打开。");}
            finally {Array.Clear(bytes,0,bytes.Length);}
        }

        void ImportNotice(DeskView win,bool changed) {
            if(!Program.Formal||win.IsDisposed||win.Browser.CoreWebView2==null)return;
            try{
                win.Browser.CoreWebView2.PostWebMessageAsString("history125:"+(following?"on":"off")+(changed?":refresh":""));
            }catch(InvalidOperationException){}
            catch(System.Runtime.InteropServices.COMException){}
        }
        void SendImport(object body) {
            if(stopping||locking||ending||!formalRunning||access!=null)return;
            byte[] data=Encoding.UTF8.GetBytes(new System.Web.Script.Serialization.JavaScriptSerializer().Serialize(body));
            if(data.Length>65536) {
                var tagged=body as Dictionary<string,object>;
                LiveImport125 importer;
                if(tagged!=null && importers.TryGetValue((string)tagged["route"],out importer))
                    importer.Receive(new LiveImport125.Reply{reason="bad_selection"});
                return;
            }
            var packet=new byte[data.Length+5];
            packet[0]=(byte)'I';
            BitConverter.GetBytes(data.Length).CopyTo(packet,1);
            data.CopyTo(packet,5);
            try{
                host.StandardInput.BaseStream.Write(packet,0,packet.Length);
                host.StandardInput.BaseStream.Flush();
            }catch(IOException){Failed("与本机服务的连接中断，请保留当前目录。");}
            catch(InvalidOperationException){Failed("本机入口已关闭，请保留原安装并重新打开。");}
            finally{Array.Clear(data,0,data.Length);Array.Clear(packet,0,packet.Length);}
        }
        void OpenImport(string account=""){
            if(!Program.Formal||!formalRunning||access!=null||locking||ending||closing||stopping||readingSources)return;
            readingSources=true;
            SendImport(new{op="sources",account=account});
        }
        void ChooseSource(LiveImport125.Reply r){
            if(destination!=null)destination.Dispose();
            var list=r.options??new LiveImport125.Target[0];
            if(list.Length==1){ShowSource(list[0]);return;}
            destination=new HistoryPicker125(icon,list,ShowSource);
            destination.Show();destination.Activate();
        }
        void ShowSource(LiveImport125.Target target){
            if(!formalRunning||locking||ending||stopping)return;
            LiveImport125 importer;
            if(!importers.TryGetValue(target.key,out importer)||importer.IsDisposed){
                importer=new LiveImport125(SendImport,icon,target);
                importers[target.key]=importer;
            }
            if(!importer.Visible)importer.Show();
            if(importer.WindowState==FormWindowState.Minimized)importer.WindowState=FormWindowState.Normal;
            importer.Activate();
        }
        void CloseImport(){
            if(destination!=null)destination.Dispose();
            destination=null;
            foreach(var importer in importers.Values)importer.Dispose();
            importers.Clear();watches.Clear();
            readingSources=following=false;
        }
        void MakeTray() {
            RemoveTray();
            var menu=DeskStyle.TrayMenu();
            bool locked=access!=null&&access.Locked;
            bool desktop=access==null;
            string state=UiLanguage.T(locked?"已锁定":desktop?"未锁定":"待登录");
            var status=menu.Items.Add(UiLanguage.T("幻星湾   ·   ")+state);
            status.Enabled=false;
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add(UiLanguage.T(desktop?"显示书桌":locked?"解锁工作台":"打开本机入口"),null,(s,e)=>Restore());
            if(desktop) {
                menu.Items.Add(UiLanguage.T("收起到托盘"),null,(s,e)=>{
                    if(!closing&&!stopping){foreach(var win in windows)win.Hide();foreach(var importer in importers.Values)importer.Hide();if(destination!=null)destination.Hide();}
                });
                if (Program.Formal&&formalRunning)
                    menu.Items.Add(following?(UiLanguage.English?"Import chats · Following…":"导入对话 · 跟随中…"):
                        (UiLanguage.English?"Import chats / progress…":"导入对话与进度…"),null,(s,e)=>OpenImport());
                if(Program.Formal&&formalRunning)
                    menu.Items.Add(UiLanguage.T("锁定工作台"),null,(s,e)=>AskClose(null,true));
            }
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add(UiLanguage.T(desktop||locked?"正常停服并退出":"退出"),null,(s,e)=>{
                if(access==null)AskClose(null);
                else if(!access.Busy)Stop();
            });
            menu.Opening+=(s,e)=>{if(closing||stopping||locking||ending)e.Cancel=true;};
            string hint=state+UiLanguage.T(locked?" · 单击解锁":desktop?" · 单击恢复":" · 单击打开");
            tray=new NotifyIcon{Icon=icon,Text=Program.Caption+" · "+hint,ContextMenuStrip=menu};
            tray.MouseClick+=(s,e)=>{if(e.Button==MouseButtons.Left)Restore();};
            tray.Visible=true;
        }

        void Restore() {
            if(stopping||ending)return;
            startInTray=false;
            if(locking)return;
            if(access!=null){access.Reveal();return;}
            if(deferredDesk!=null){
                Uri location=deferredDesk;
                deferredDesk=null;
                intro.WindowState=FormWindowState.Normal;
                intro.Show();
                Open(location);
                return;
            }
            if(windows.Count==0||intro.Visible){intro.WindowState=FormWindowState.Normal;intro.Show();intro.Activate();return;}
            var target=windows.Contains(recent)?recent:windows[windows.Count-1];
            restoring=true;
            try {
                foreach(var win in windows.ToArray()) {
                    if(!win.Visible)win.Show();
                    if(win.WindowState==FormWindowState.Minimized)ShowWindow(win.Handle,9);
                }
                target.Activate();
                target.Browser.Focus();
#if DESK_CHECK
                Log("CHECK  restore "+target.Visible+" "+target.WindowState);
#endif
            } finally {restoring=false;}
        }

        async void Open(Uri location) {
            if(stopping||ending||locking||Program.Formal&&!formalRunning)return;
            try {
                var win=prepared??new DeskView(web,icon,Open,Failed);
                prepared=null;
                windows.Add(win);
                win.RequestExit=()=>AskClose(null);
                win.RequestImport=OpenImport;
                win.Activated+=(s,e)=>recent=win;
                win.Resize+=(s,e)=>{
                    if(!restoring && !stopping && win.WindowState==FormWindowState.Minimized && tray!=null && tray.Visible)
                        win.Hide();
                };
                win.FormClosing+=(s,e)=>{
                    if(!ending&&!approved) {
                        if(e.CloseReason==CloseReason.WindowsShutDown){Stop();return;}
                        e.Cancel=true;
                        win.BeginInvoke(new Action(()=>AskClose(win)));
                    }
                };
                win.FormClosed+=(s,e)=>{
                    windows.Remove(win);
                    if(!ending&&!stopping&&!locking) {
                        if(windows.Count==0)Stop();
                        else if(!windows.Exists(w=>w.Visible))Restore();
                    }
                };
                win.Bind(location);
                bool first=windows.Count==1 && intro.Visible;
                if(first)win.Prepare();
                else win.Show();
                if(windows.Count>1) {
                    var wa=Screen.FromControl(win).WorkingArea;
                    win.Left=Math.Min(wa.Right-win.Width,win.Left+22);
                    win.Top=Math.Min(wa.Bottom-win.Height,win.Top+20);
                }
                if(!await win.Ready || ending||stopping||win.IsDisposed)return;
                var page=win.Browser.CoreWebView2;
                Action updateTitle=()=>{
                    if(win.IsDisposed)return;
                    Uri address;
                    if(!Uri.TryCreate(page.Source,UriKind.Absolute,out address))return;
                    string area=address.AbsolutePath=="/exchange"?"交流":
                        address.AbsolutePath=="/collaboration"?"协作":
                        address.AbsolutePath=="/"?"书桌":"工作台";
                    win.Text=Program.Caption+" · "+UiLanguage.T(area);
                    win.Browser.AccessibleName=UiLanguage.T("幻星湾工作台");
                };
                win.RefreshTitle=updateTitle;
                page.NavigationCompleted+=(s,e)=>{if(e.IsSuccess){updateTitle();ImportNotice(win,false);}};
                ImportNotice(win,false);
                updateTitle();
                if(first) {
                    // Prefer the completed desk, but leave a stalled module's fallback accessible.
                    await Task.WhenAny(win.ContentReady,Task.Delay(4500));
                    if(ending||stopping||locking||win.IsDisposed)return;
                    if(intro.WindowState==FormWindowState.Minimized) {
                        intro.Hide();
                        return;
                    }
                    win.Show();
                }
                intro.Hide();
                win.Activate();
                win.Browser.Focus();
                AfterOpen(win);
            } catch(Exception) {Failed("工作台窗口启动失败，请核对运行环境。");}
        }

        // Closing one window keeps the other windows and the service alive.
        async void AskClose(DeskView which,bool lockRequested=false) {
            if(stopping||closing||ending||locking||which!=null&&which.IsDisposed)return;
            // Keep the last page, scroll position and unsaved inputs in its original WebView.
            if(which!=null&&windows.Count==1&&tray!=null&&tray.Visible) {
                which.Hide();
                return;
            }
            closing=true;
            try {
                foreach(var win in which==null?windows.ToArray():new[]{which}) {
                    if(win.IsDisposed||!win.Ready.IsCompleted||win.Browser.CoreWebView2==null)continue;
                    bool changed;
                    try {
                        var test=win.Browser.CoreWebView2.ExecuteScriptAsync(
                            "!!window.bayModulesHasDraft?.() || !!window.hubHasDraft?.() || !!document.querySelector('#editor[open],dialog[open] form:not(#criteria-form):not(#crewForm):not(#noticeForm),#noticeDialog[open]:is([data-dirty],[data-writing]),#crewDialog[open] #crewForm:is([data-dirty],[data-writing])') || (typeof busy!=='undefined'&&busy)");
                        changed=await Task.WhenAny(test,Task.Delay(1800))!=test||test.Result=="true";
                    } catch {changed=true;}
                    if(ending||stopping)return;
                    if(changed){
                        Restore();
                        if(!DeskStyle.ConfirmDiscard(win,lockRequested?"锁定工作台":which==null?"正常停服并退出":"关闭窗口"))return;
                    }
                }
                if(stopping||ending)return;
                if(lockRequested)LockWorkbench();
                else if(which==null||windows.Count<=1){Stop();}
                else {
                    approved=true;
                    try{which.Close();}finally{approved=false;}
                }
            } finally {closing=false;}
        }

        void LockWorkbench() {
            if(!Program.Formal||!formalRunning||locking||stopping||ending)return;
            locking=true;
            CloseImport();
            startInTray=true;
            deferredDesk=null;
            recent=null;
            if(tray!=null)tray.Text=Program.Caption+UiLanguage.T(" · 正在锁定");
            // Do not leave a reusable WebView or an old management URL behind.
            foreach(var win in windows.ToArray()){win.Hide();win.Dispose();}
            windows.Clear();
            web=null;
            try {
                host.StandardInput.BaseStream.WriteByte((byte)'L');
                host.StandardInput.BaseStream.Flush();
            } catch(IOException){Failed("锁定未确认，已请求停服。");}
              catch(InvalidOperationException){Failed("锁定未确认，已请求停服。");}
        }

        internal void Failed(string reason) {
            if(ending||stopping)return;
            error=reason;
            Stop();
        }

        void ShowStop() {
            if(stopping||ending)return;
            stopping=true;
            foreach(var win in windows)win.Hide();
            if(tray!=null)tray.Visible=false;
            if(access!=null)access.Hide();
            if(deferredDesk!=null||startInTray)return;
            intro.Note(!Program.Formal?"正在正常停服并核对合成库…":
                       (formalRunning||access!=null&&access.Active)?"正在正常停服并核对本机库…":"正在关闭本机入口…");
            intro.WindowState=FormWindowState.Normal;
            intro.Show();
        }

        void Stop() {
            CloseImport();
            ShowStop();
            try{
                if(host!=null) {
                    if(!Program.Formal||formalRunning) {
                        host.StandardInput.BaseStream.WriteByte((byte)'0');
                        host.StandardInput.BaseStream.Flush();
                    }
                    host.StandardInput.Close();
                }
            }catch(InvalidOperationException){}catch(IOException){}
        }
        void RemoveTray() {
            if(tray!=null){
                var menu=tray.ContextMenuStrip;
                tray.Visible=false;
                tray.Dispose();
                menu.Dispose();
                tray=null;
            }
        }
        void Finish() {
            CloseImport();
            ending=true;
            UiLanguage.Changed-=RefreshLanguage;
            activation.Stop();
            RemoveTray();
            if(access!=null)access.Dispose();
            foreach(var win in windows.ToArray())win.Dispose();
            if(prepared!=null)prepared.Dispose();
            intro.Dispose();
            if(host!=null)host.Dispose();
            activation.Dispose();
            icon.Dispose();
            if(error!=null)Program.Error(error);
            ExitThread();
        }
        partial void AfterOpen(DeskView win);
    }
}
