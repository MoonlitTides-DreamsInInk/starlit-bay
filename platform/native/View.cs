using System;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace LdcDesktop
{
    // Compare the literal loopback origin including the port. A view never follows
    // external links and cannot double as a general-purpose browser.
    internal sealed class DeskPolicy
    {
        private readonly string root;

        internal DeskPolicy(Uri first)
        {
            if (first == null || !first.IsAbsoluteUri || first.Scheme != Uri.UriSchemeHttp ||
                first.Host != "127.0.0.1" || first.Port <= 0 || first.UserInfo.Length != 0)
                throw new ArgumentException(UiLanguage.T("请使用本次本机工作台入口。"));
            root = first.GetLeftPart(UriPartial.Authority) + "/";
            if (!Ticket(first.OriginalString))
                throw new ArgumentException(UiLanguage.T("本次工作台入口无效。"));
        }

        internal bool Ticket(string value)
        {
            if (value == null || value.Length != root.Length + 65 ||
                !value.StartsWith(root + "#", StringComparison.Ordinal)) return false;
            for (int i = root.Length + 1; i < value.Length; ++i)
                if (!(value[i] >= '0' && value[i] <= '9') &&
                    !(value[i] >= 'a' && value[i] <= 'f')) return false;
            return true;
        }

        internal bool Document(string value)
        {
            // room.js discards the initial fragment; identity switches reload "/".
            return value == root || value == root + "exchange" ||
                   value == root + "collaboration" || Ticket(value);
        }

        private bool Blob(string value)
        {
            string prefix = "blob:" + root;
            Guid id;
            return value != null && value.StartsWith(prefix, StringComparison.Ordinal) &&
                Guid.TryParseExact(value.Substring(prefix.Length), "D", out id);
        }

        internal bool Resource(string method, string value)
        {
            if (method == "POST") return value == root + "api";
            return method == "GET" && value != null &&
                (value.StartsWith(root, StringComparison.Ordinal) || Blob(value));
        }

        internal bool Export(string uri, string mime, string path)
        {
            if (!Blob(uri) || String.IsNullOrEmpty(mime) || String.IsNullOrEmpty(path)) return false;
            string name;
            try { name = Path.GetFileName(path); }
            catch (ArgumentException) { return false; }
            if (String.IsNullOrEmpty(name) || name.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0) return false;
            string expected;
            switch (Path.GetExtension(name).ToLowerInvariant()) {
                case ".txt": expected = "text/plain"; break;
                case ".md": expected = "text/markdown"; break;
                case ".json": expected = "application/json"; break;
                case ".csv": expected = "text/csv"; break;
                case ".png": expected = "image/png"; break;
                case ".jpg": case ".jpeg": expected = "image/jpeg"; break;
                case ".webp": expected = "image/webp"; break;
                case ".pdf": expected = "application/pdf"; break;
                case ".docx": expected = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"; break;
                case ".xlsx": expected = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"; break;
                default: return false;
            }
            return String.Equals(mime.Split(';')[0].Trim(), expected, StringComparison.OrdinalIgnoreCase);
        }
    }

    internal sealed class DeskView : Form
    {
        private readonly CoreWebView2Environment environment;
        private Uri start;
        private DeskPolicy policy;
        private readonly Action<Uri> openWindow;
        private readonly Action<string> onFailure;
        private readonly TaskCompletionSource<bool> ready =
            new TaskCompletionSource<bool>(TaskCreationOptions.RunContinuationsAsynchronously);
        private readonly TaskCompletionSource<bool> content =
            new TaskCompletionSource<bool>(TaskCreationOptions.RunContinuationsAsynchronously);
        internal Task ContentReady {get {return content.Task;}}
        private bool started, failed;
        private ulong navigation;

        internal WebView2 Browser { get; private set; }
        internal Task<bool> Ready { get { return ready.Task; } }

        internal DeskView(CoreWebView2Environment environment, Icon icon,
                          Action<Uri> openWindow, Action<string> onFailure)
        {
            this.environment = environment;
            this.openWindow = openWindow;
            this.onFailure = onFailure;

            SuspendLayout();
            // The desk title is set only after the first successful navigation.
            Text = Program.Caption;
            if (icon != null) Icon = icon;
            StartPosition = FormStartPosition.CenterScreen;
            AutoScaleDimensions = new SizeF(96F, 96F);
            AutoScaleMode = AutoScaleMode.Dpi;
            FormBorderStyle = FormBorderStyle.Sizable;
            BackColor = Color.White;
            MinimumSize = new Size(420, 460);
            Size = new Size(1250, 850);
            Browser = new WebView2 {
                AccessibleName = UiLanguage.T("幻星湾工作台"),
                Dock = DockStyle.Fill,
                DefaultBackgroundColor = BackColor
            };
            Controls.Add(Browser);
            ResumeLayout(false);
        }

        bool integrated, frameReady;
        const int WM_NCCALCSIZE = 0x83, WM_NCHITTEST = 0x84, WM_NCLBUTTONDBLCLK=0xA3;
        [DllImport("user32.dll")]
        static extern bool SetWindowPos(IntPtr h,IntPtr after,int x,int y,int w,int height,uint flags);
        [DllImport("user32.dll")]
        static extern bool IsZoomed(IntPtr h);
        // Keep the OS sizing frame, system menu and snap behaviour. Only the caption
        // is reclaimed, after the trusted local toolbar has reported it is usable.
        protected override void WndProc(ref Message m)
        {
            if (integrated && m.Msg==WM_NCCALCSIZE && m.WParam!=IntPtr.Zero && m.LParam!=IntPtr.Zero) {
                int left=Marshal.ReadInt32(m.LParam,0), top=Marshal.ReadInt32(m.LParam,4);
                base.WndProc(ref m);
                int frame=Math.Max(0,Marshal.ReadInt32(m.LParam,0)-left);
                Marshal.WriteInt32(m.LParam,4,top+(IsZoomed(m.HWnd)?frame:0));
                m.Result=IntPtr.Zero;
                return;
            }
            if (integrated && m.Msg==WM_NCHITTEST && !IsZoomed(m.HWnd)) {
                int xy=unchecked((int)m.LParam.ToInt64());
                var pt=PointToClient(new Point((short)xy,(short)(xy>>16)));
                if(pt.Y>=0 && pt.Y<Padding.Top) {
                    m.Result=(IntPtr)(pt.X<10?13:pt.X>ClientSize.Width-10?14:12);
                    return;
                }
            }
            base.WndProc(ref m);
        }
        void SetFrame(bool integrate)
        {
            if(!IsHandleCreated || IsDisposed || integrated==integrate)return;
            integrated=integrate;
            Padding=new Padding(0,integrate?4:0,0,0);
            SetWindowPos(Handle,IntPtr.Zero,0,0,0,0,0x37);
        }
        async void ShowWindowState()
        {
            try {
                if (!frameReady || IsDisposed || WindowState==FormWindowState.Minimized) return;
                await Browser.CoreWebView2.ExecuteScriptAsync("window.ldcWindowState?.("+
                    (WindowState==FormWindowState.Maximized?"true":"false")+")");
            }catch(Exception){/* a navigation may retire this document */}
        }
        internal Action RefreshTitle;
        internal Action RequestExit;
        internal Action<string> RequestImport;
        void WindowCommand(object sender, CoreWebView2WebMessageReceivedEventArgs e)
        {
            if (failed || IsDisposed || !policy.Document(e.Source) || !policy.Document(Browser.CoreWebView2.Source)) return;
            string command;
            try{command=e.TryGetWebMessageAsString();}catch(Exception){return;}
            if (command=="language:en" || command=="language:zh-CN") {
                string locale=command.Substring("language:".Length);
                bool saved=UiLanguage.Save(locale);
                try {
                    Browser.CoreWebView2.PostWebMessageAsString(saved?"language:saved:"+locale:"language:error");
                } catch(InvalidOperationException) { /* document retired */ }
                  catch(COMException) { /* controller closed */ }
                return;
            }
            if (command=="desk:ready"){content.TrySetResult(true);return;}
            if (command=="frame:ready"){
                frameReady=true; SetFrame(true); ShowWindowState();return;
            }
            if (!frameReady || !integrated) return;
            if (Program.Formal && RequestImport!=null && command!=null &&
                System.Text.RegularExpressions.Regex.IsMatch(command,@"\Aframe:import125:hx[0-9]{6}\z")) {
                string account=command.Substring("frame:import125:".Length);
                Post(delegate{if(!IsDisposed && RequestImport!=null)RequestImport(account);});
                return;
            }
            switch(command) {
                case "frame:min":WindowState=FormWindowState.Minimized;break;
                case "frame:max":WindowState=WindowState==FormWindowState.Maximized?
                    FormWindowState.Normal:FormWindowState.Maximized;break;
                case "frame:exit":if(Program.Formal&&RequestExit!=null)Post(RequestExit);break;
                case "frame:close":Post(delegate{if(!IsDisposed)Close();});break;
            }
        }

        protected override void OnLoad(EventArgs e)
        {
            base.OnLoad(e);
            Prepare();
        }

        bool rendererReady;
        internal void Bind(Uri location)
        {
            if (policy!=null) throw new InvalidOperationException();
            policy=new DeskPolicy(location);
            start=location;
            if (rendererReady) Navigate();
        }

        private void Navigate()
        {
            // No navigation until both the private controller and validated ticket exist.
            var web=Browser.CoreWebView2;
            Configure(web);
            web.Navigate(start.AbsoluteUri);
        }

        // A first view gets native handles without showing its blank window.
        internal async void Prepare()
        {
            if (started || IsDisposed || Disposing) return;
            started = true;
            if (StartPosition == FormStartPosition.CenterScreen && WindowState == FormWindowState.Normal)
            {
                Rectangle area = Screen.FromControl(this).WorkingArea;
                int w = Math.Min(Width, Math.Max(MinimumSize.Width, area.Width - 48));
                int h = Math.Min(Height, Math.Max(MinimumSize.Height, area.Height - 44));
                SetBounds(area.Left + (area.Width - w) / 2, area.Top + (area.Height - h) / 2, w, h);
            }
            try
            {
                GC.KeepAlive(Handle);
                GC.KeepAlive(Browser.Handle);
                // One temporary profile lets the windows exchange refresh signals.
                // Each independent controller has its own sessionStorage and ticket.
                var options = environment.CreateCoreWebView2ControllerOptions();
                options.IsInPrivateModeEnabled = true;
                await Browser.EnsureCoreWebView2Async(environment, options);
                if (IsDisposed || Disposing) return;
                Browser.AllowExternalDrop = false;
                rendererReady=true;
                if (start!=null) Navigate();
            }
            catch (Exception ex)
            {
#if DESK_CHECK
                System.IO.File.AppendAllText(Program.FileAt("result.txt"),"FAIL  WV init "+ex.GetType().Name+" "+ex.HResult+System.Environment.NewLine);
#else
                GC.KeepAlive(ex);
#endif
                Fail("无法初始化桌面窗口。请确认 WebView2 运行环境可用后再试。");
            }
        }

        private void Configure(CoreWebView2 web)
        {
            var settings = web.Settings;
            settings.AreDefaultContextMenusEnabled = false;
            settings.AreDefaultScriptDialogsEnabled = false;
            settings.AreDevToolsEnabled = false;
            settings.AreHostObjectsAllowed = false;
            settings.IsBuiltInErrorPageEnabled = false;
            settings.IsStatusBarEnabled = false;
            settings.IsWebMessageEnabled = false;
            try {
                settings.IsNonClientRegionSupportEnabled = true;
                web.WebMessageReceived += WindowCommand;
                settings.IsWebMessageEnabled = true;
                Resize += (s,e)=>ShowWindowState();
            } catch(NotImplementedException) { /* keep the native caption on old runtimes */ }
            settings.AreBrowserAcceleratorKeysEnabled = false;
            settings.IsGeneralAutofillEnabled = false;
            settings.IsPasswordAutosaveEnabled = false;
            settings.IsSwipeNavigationEnabled = false;

            web.NavigationStarting += (s, a) => {
                if (!policy.Document(a.Uri) || a.IsRedirected) { a.Cancel = true; return; }
                navigation = a.NavigationId;
                frameReady=false;
            };
            web.NavigationCompleted += (s, a) => {
                if (navigation == 0 || a.NavigationId != navigation || failed) return;
                if (!a.IsSuccess || a.HttpStatusCode >= 400)
                    Fail("未能加载本机工作台，请检查本机服务是否正常。");
                else {
                    if(!frameReady)SetFrame(false);
                    if(!web.Settings.IsWebMessageEnabled)content.TrySetResult(true);
                    ready.TrySetResult(true);
                }
            };
            web.FrameNavigationStarting += (s, a) => { a.Cancel = true; };
            web.LaunchingExternalUriScheme += (s, a) => { a.Cancel = true; };
            web.BasicAuthenticationRequested += (s, a) => { a.Cancel = true; };
            web.PermissionRequested += (s, a) => {
                a.SavesInProfile = false;
                a.State = CoreWebView2PermissionState.Deny;
                a.Handled = true;
            };
            web.SaveAsUIShowing += (s, a) => { a.Cancel = true; };
            web.ProcessFailed += (s, a) => {
                if (a.ProcessFailedKind == CoreWebView2ProcessFailedKind.BrowserProcessExited ||
                    a.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited)
                    Fail("桌面窗口的显示进程已退出，请重新打开工作台。");
            };
            web.NewWindowRequested += (s, a) => {
                a.Handled = true;
                if (!a.IsUserInitiated || !policy.Ticket(a.Uri)) return;
                Uri next = new Uri(a.Uri);
                Post(delegate { if (!failed) openWindow(next); });
            };
            web.AddWebResourceRequestedFilter("*", CoreWebView2WebResourceContext.All,
                                             CoreWebView2WebResourceRequestSourceKinds.All);
            web.WebResourceRequested += (s, a) => {
                if (!policy.Resource(a.Request.Method, a.Request.Uri))
                    a.Response = environment.CreateWebResourceResponse(null, 403, "Forbidden", "Cache-Control: no-store");
            };
            web.DownloadStarting += ExportFile;
        }

        private void ExportFile(object sender, CoreWebView2DownloadStartingEventArgs e)
        {
            e.Handled = true;
            var download = e.DownloadOperation;
            if (!policy.Export(download.Uri, download.MimeType, e.ResultFilePath))
            {
                e.Cancel = true;
                return;
            }
            // A native modal dialog must run after the WebView event returns.
            string ext = Path.GetExtension(e.ResultFilePath).ToLowerInvariant();
            var pending = e.GetDeferral();
            if (!Post(delegate {
                try
                {
                    using (var save = new SaveFileDialog {
                        Title = UiLanguage.T("另存副本"), Filter = UiLanguage.T("本地副本 (*") + ext + ")|*" + ext,
                        DefaultExt = ext.Substring(1), FileName = Path.GetFileName(e.ResultFilePath),
                        AddExtension = true, RestoreDirectory = true, OverwritePrompt = true
                    })
                    {
                        if (!failed && save.ShowDialog(this) == DialogResult.OK &&
                            String.Equals(Path.GetExtension(save.FileName), ext, StringComparison.OrdinalIgnoreCase) &&
                            policy.Export(download.Uri, download.MimeType, save.FileName))
                            e.ResultFilePath = save.FileName;
                        else
                            e.Cancel = true;
                    }
                }
                catch (Exception) { e.Cancel = true; }
                finally { pending.Complete(); }
            }))
            {
                e.Cancel = true;
                pending.Complete();
            }
        }

        private bool Post(Action action)
        {
            if (IsDisposed || Disposing || !IsHandleCreated) return false;
            try
            {
                BeginInvoke(new Action(delegate {
                    if (!IsDisposed && !Disposing) action();
                }));
                return true;
            }
            catch (InvalidOperationException) { return false; }
        }

        private void Fail(string reason)
        {
            if (failed || IsDisposed || Disposing) return;
            failed = true;
            ready.TrySetResult(false);
            Post(delegate { onFailure(reason); });
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing) {ready.TrySetResult(false);content.TrySetResult(false);}
            base.Dispose(disposing);
        }
    }
}
