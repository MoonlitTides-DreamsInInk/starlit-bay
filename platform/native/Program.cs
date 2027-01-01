using System;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("幻星湾 · 单机正式版")]
[assembly: AssemblyInformationalVersion("1.2.5")]
[assembly: AssemblyProduct("幻星湾 · 单机正式版")]
[assembly: AssemblyVersion("1.2.5.0")]
[assembly: AssemblyFileVersion("1.2.5.0")]

namespace LdcDesktop {
    internal static class Program {
        internal static readonly string Root = Path.GetFullPath(AppDomain.CurrentDomain.BaseDirectory);
        internal static string FileAt(string name) { return Path.Combine(Root,name); }
        internal static bool Formal {get; private set;}
        internal static bool Pair {
            get {
#if NATIVE_PAIR
                return true;
#else
                return false;
#endif
            }
        }
        internal static string Caption {
            get {return UiLanguage.T(Pair?"幻星湾 · 双端隔离验证 1.2.5":(Formal?"幻星湾 · 单机正式版 1.2.5":"幻星湾 · 合成体验 1.2.5"));}
        }
        // Any sign of an installation requires validation by the formal host.
        // Never treat an inaccessible marker as permission to create a demo.
        static bool Present(string name) {
            try {File.GetAttributes(FileAt(name));return true;}
            catch(FileNotFoundException){return false;}
            catch(DirectoryNotFoundException){return false;}
        }

        internal static void Error(string message) {
#if DESK_CHECK
            File.AppendAllText(FileAt("result.txt"),"FAIL  "+message+Environment.NewLine, Encoding.UTF8);
#else
            MessageBox.Show(UiLanguage.T(message), Caption, MessageBoxButtons.OK, MessageBoxIcon.Warning);
#endif
            Environment.ExitCode=1;
        }

        [STAThread]
        private static void Main() {
            try {
                if(Environment.GetCommandLineArgs().Length==2 && Environment.GetCommandLineArgs()[1]=="--setup"){
                    Application.EnableVisualStyles();
                    Application.SetCompatibleTextRenderingDefault(false);
                    using(var form=new Setup121())Application.Run(form);
                    return;
                }
                string tag;
                using (var hash=SHA256.Create()) {
                    tag=BitConverter.ToString(hash.ComputeHash(Encoding.Unicode.GetBytes(Root.ToUpperInvariant())),0,16);
                }
                if(Pair)tag+="-Pair";
                bool first;
                using (var instance=new Mutex(true,@"Local\LdcDesk200-"+tag,out first))
                using (var activate=new EventWaitHandle(false,EventResetMode.AutoReset,@"Local\LdcShow200-"+tag)) {
                    if(!first){
                        if(Array.IndexOf(Environment.GetCommandLineArgs(),"--tray",1)<0)activate.Set();
                        return;
                    }
                    try {
                        Directory.SetCurrentDirectory(Root);
                        Formal=Present(".ldc13-install.json")||Present("单机数据")||Present(".ldc13-created")||Present(".ldc203-layout.json");
                        UiLanguage.Load();
                        if(Present(".ldc20-updating.json")){Error("上次程序更新未完成，请用原更新包继续。");return;}
                        if(Formal && (Pair || !Present(".ldc13-install.json") || Present("体验数据"))) {
                            Error("请从登记的单机安装打开幻星湾。正式库和体验数据不能混用。");
                            return;
                        }
                        Application.EnableVisualStyles();
                        Application.SetCompatibleTextRenderingDefault(false);
                        Application.SetUnhandledExceptionMode(UnhandledExceptionMode.CatchException);
                        using(var app=new Workbench(activate)) {
                            Application.ThreadException+=(s,e)=>app.Failed("桌面窗口出现异常，请等待正常停服后重开。");
                            Application.Run(app);
                        }
                    } finally {instance.ReleaseMutex();}
                }
            }catch(Exception e) {
#if DESK_CHECK
                Error("initialization "+e.GetType().Name+" "+e.HResult);
#else
                GC.KeepAlive(e);
                Error("无法启动工作台。请确认本机目录可用，保留原安装和数据。");
#endif
            }
        }
    }
}
