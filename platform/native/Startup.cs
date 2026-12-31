using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace LdcDesktop {
    // The launcher runs before a WebView or even an archive module is available.
    internal sealed class Startup : Form {
        const int W=552, H=296, Horizon=184, Pad=28, Rail=236;
        readonly Button minimize, dismiss;
        readonly Timer tick=new Timer {Interval=30};
        readonly Stopwatch elapsed=new Stopwatch();
        Bitmap lake;
        string message="正在准备工作台…", detail="";
        bool animate;
        float ScaleBy { get {return ClientSize.Width/(float)W;} }
        int At(int n) {return (int)Math.Round(n*ScaleBy);}

        [DllImport("user32.dll")]
        static extern bool SystemParametersInfo(uint action,uint param,out int value,uint flags);

        internal Startup(Icon icon) {
            Text=Program.Caption;
            Icon=icon;
            AutoScaleDimensions=new SizeF(96F,96F);
            AutoScaleMode=AutoScaleMode.Dpi;
            FormBorderStyle=FormBorderStyle.None;
            MaximizeBox=false;
            StartPosition=FormStartPosition.CenterScreen;
            ClientSize=new Size(W,H);
            DoubleBuffered=true;
            SetStyle(ControlStyles.ResizeRedraw,true);
            BackColor=Color.White;
            AccessibleName=Text;
            AccessibleDescription=UiLanguage.T(message);
            minimize=CaptionKey("最小化","\ue921",W-82);
            dismiss=CaptionKey("关闭","\ue8bb",W-46);
            minimize.Click+=(s,e)=>WindowState=FormWindowState.Minimized;
            dismiss.Click+=(s,e)=>Close();
            tick.Tick+=(s,e)=>Invalidate(new Rectangle(At(Pad-1),At(Rail-1),At(W-2*Pad+2),At(7)));
        }

        Button CaptionKey(string label,string glyph,int x) {
            var b=new Button {AccessibleName=UiLanguage.T(label), Text=glyph, Bounds=new Rectangle(x,10,34,30),
                Font=new Font("Segoe MDL2 Assets",9f), FlatStyle=FlatStyle.Flat, TabStop=true,
                ForeColor=Color.White, BackColor=Color.Transparent, UseVisualStyleBackColor=false};
            b.FlatAppearance.BorderSize=0;
            b.FlatAppearance.MouseOverBackColor=Color.FromArgb(56,255,255,255);
            b.FlatAppearance.MouseDownBackColor=Color.FromArgb(92,255,255,255);
            Controls.Add(b);
            return b;
        }

        internal void RefreshLanguage() {
            Text=AccessibleName=Program.Caption;
            minimize.AccessibleName=UiLanguage.T("最小化");
            dismiss.AccessibleName=UiLanguage.T("关闭");
            AccessibleDescription=UiLanguage.T(message)+" "+detail;
            DropArt();
            Invalidate();
        }

        internal void Note(string text,string hint="") {
            message=text;
            detail=hint;
            AccessibleDescription=UiLanguage.T(text)+" "+hint;
            if(IsHandleCreated)AccessibilityNotifyClients(AccessibleEvents.DescriptionChange,-1);
            Invalidate(new Rectangle(0,At(Horizon),ClientSize.Width,At(Rail-Horizon)));
        }

        void Motion() {
            if(tick==null || IsDisposed || Disposing)return;
            int enabled;
            animate=Visible && WindowState!=FormWindowState.Minimized && !SystemInformation.HighContrast &&
                SystemParametersInfo(0x1042,0,out enabled,0) && enabled!=0; // SPI_GETCLIENTAREAANIMATION
            tick.Enabled=animate;
            if(animate)elapsed.Start();else elapsed.Stop();
        }
        protected override void OnVisibleChanged(EventArgs e) {
            base.OnVisibleChanged(e);
            Motion();
            if(!Visible)DropArt();
        }
        protected override void OnResize(EventArgs e) {
            base.OnResize(e);
            Motion();
            if(ClientSize.Width<=0 || ClientSize.Height<=0 || WindowState==FormWindowState.Minimized)return;
            DropArt();
            using(var path=new GraphicsPath()){
                int w=ClientSize.Width,h=ClientSize.Height,d=At(26);
                if(d<=0)return;
                path.AddArc(0,0,d,d,180,90);path.AddArc(w-d,0,d,d,270,90);
                path.AddArc(w-d,h-d,d,d,0,90);path.AddArc(0,h-d,d,d,90,90);
                path.CloseFigure();
                Region=new Region(path);
            }
        }
        protected override void WndProc(ref Message m) {
            base.WndProc(ref m);
            if(m.Msg==0x1A)Motion(); // WM_SETTINGCHANGE
            if(m.Msg==0x84 && m.Result==(IntPtr)1) {
                int xy=unchecked((int)m.LParam.ToInt64());
                Point p=PointToClient(new Point((short)xy,(short)(xy>>16)));
                if(p.Y<At(Horizon) && GetChildAtPoint(p)==null)m.Result=(IntPtr)2; // HTCAPTION
            }
        }

        // Same book and star paths as web/mark.svg, in a light palette over the lake.
        internal static void Mark(Graphics g) {
            using(var book=new GraphicsPath())
            using(var pages=new SolidBrush(Color.FromArgb(172,216,241)))
            using(var gold=new SolidBrush(Color.FromArgb(255,202,121))){
                book.AddBezier(3,10,9,10,14,11,19,15);
                book.AddBezier(19,38,14,34,9,33,3,33);
                g.FillPath(Brushes.White,book);
                book.Reset();
                book.AddBezier(39,11,33,11,28,13,22,17);
                book.AddBezier(22,38,26,35,32,33,39,33);
                book.CloseFigure();
                book.AddBezier(20,11,18,6,13,4,8,4);
                book.AddBezier(8,8,13,8,17,9,20,12);
                g.FillPath(pages,book);
                book.Reset();
                book.AddBezier(28,0,29,6,30,7,36,8);
                book.AddBezier(36,8,30,9,29,10,28,16);
                book.AddBezier(28,16,27,10,26,9,20,8);
                book.AddBezier(20,8,26,7,27,6,28,0);
                g.FillPath(gold,book);
            }
        }
        void LabelAt(Graphics g,string text,int x,int y,int w,int h,int size,Color ink,bool bold=false,bool right=false) {
            using(var f=new Font("Microsoft YaHei UI",size*ScaleBy,bold?FontStyle.Bold:FontStyle.Regular,GraphicsUnit.Pixel)){
                TextRenderer.DrawText(g,UiLanguage.T(text),f,new Rectangle(At(x),At(y),At(w),At(h)),ink,
                    TextFormatFlags.SingleLine|TextFormatFlags.NoPadding|TextFormatFlags.NoPrefix|
                    TextFormatFlags.VerticalCenter|TextFormatFlags.EndEllipsis|
                    (right?TextFormatFlags.Right:TextFormatFlags.Left));
            }
        }
        void PaintLake() {
            lake=new Bitmap(ClientSize.Width,At(Horizon),PixelFormat.Format32bppPArgb);
            using(var g=Graphics.FromImage(lake)){
                g.Clear(Color.FromArgb(12,40,81));
                using(var stream=typeof(Startup).Assembly.GetManifestResourceStream("BayLake")){
                    if(stream!=null)using(var scene=Image.FromStream(stream)){
                        g.InterpolationMode=InterpolationMode.HighQualityBicubic;
                        g.PixelOffsetMode=PixelOffsetMode.HighQuality;
                        g.DrawImage(scene,new Rectangle(0,0,lake.Width,lake.Height),0,0,scene.Width,scene.Height,GraphicsUnit.Pixel);
                    }
                }
                using(var shade=new LinearGradientBrush(new Point(0,0),new Point(At(340),0),
                          Color.FromArgb(110,4,25,55),Color.FromArgb(0,4,25,55))){
                    g.FillRectangle(shade,0,0,At(340),lake.Height);
                }
                g.SmoothingMode=SmoothingMode.AntiAlias;
                g.TranslateTransform(At(28),At(55));
                g.ScaleTransform(.9f*ScaleBy,.9f*ScaleBy);
                Mark(g);
                g.ResetTransform();
                LabelAt(g,"幻星湾",75,49,210,46,30,Color.White,true);
                LabelAt(g,"各有星光，共有归处。",31,100,245,25,15,Color.FromArgb(228,241,255));
            }
        }
        void DrawRail(Graphics g) {
            // The light signals activity only. The counter comes from actual member setup.
            var track=new Rectangle(At(Pad),At(Rail),At(W-2*Pad),At(4));
            using(var shape=new GraphicsPath()){
                int d=track.Height;
                shape.AddArc(track.X,track.Y,d,d,90,180);
                shape.AddArc(track.Right-d,track.Y,d,d,270,180);
                shape.CloseFigure();
                using(var sky=new SolidBrush(Color.FromArgb(222,234,246)))g.FillPath(sky,shape);
                float t=animate?(float)(elapsed.Elapsed.TotalSeconds%2.4)/2.4f:.5f;
                int span=At(180),x=track.X+(int)((track.Width+span)*t)-span;
                var light=new Rectangle(x,track.Y,span,d);
                using(var brush=new LinearGradientBrush(light,Color.FromArgb(222,234,246),Color.FromArgb(42,105,155),0f)){
                    brush.Blend=new Blend {Positions=new[]{0f,.35f,.62f,1f}, Factors=new[]{0f,.58f,1f,0f}};
                    var saved=g.Save();
                    g.SetClip(shape,CombineMode.Intersect);
                    g.FillRectangle(brush,light);
                    g.Restore(saved);
                }
            }
        }
        protected override void OnPaint(PaintEventArgs e) {
            var g=e.Graphics;
            if(ClientSize.Width<100 || ClientSize.Height<80)return;
            g.SmoothingMode=SmoothingMode.AntiAlias;
            if(e.ClipRectangle.Top<At(Horizon)){
                if(lake==null)PaintLake();
                g.DrawImageUnscaled(lake,0,0);
            }
            if(e.ClipRectangle.Bottom<=At(Horizon))return;
            var muted=Color.FromArgb(83,108,134);
            if(e.ClipRectangle.Top<At(231)){
                LabelAt(g,message,Pad,199,372,29,15,Color.FromArgb(22,51,82),true);
                LabelAt(g,detail,W-Pad-120,199,120,29,13,Color.FromArgb(42,99,149),false,true);
            }
            DrawRail(g);
            if(e.ClipRectangle.Bottom>At(248)) {
                LabelAt(g,Program.Pair?"双端隔离验证  1.2.1":(Program.Formal?"开源预览版  1.2.1":"桌面体验版  1.2.1"),Pad,251,260,28,12,muted);
                string status=UiLanguage.T(Program.Formal?"采集已关闭":"合成体验  ·  采集已关闭");
                LabelAt(g,status,W-Pad-204,251,204,28,12,muted,false,true);
                using(var f=new Font("Microsoft YaHei UI",12*ScaleBy,GraphicsUnit.Pixel))
                using(var dot=new SolidBrush(Color.FromArgb(54,151,127))){
                    int width=TextRenderer.MeasureText(g,status,f,Size.Empty,TextFormatFlags.NoPadding|TextFormatFlags.SingleLine).Width;
                    g.FillEllipse(dot,At(W-Pad-14)-width,At(262),At(6),At(6));
                }
            }
        }
        void DropArt(){if(lake!=null){lake.Dispose();lake=null;}}
        protected override void Dispose(bool disposing) {
            if(disposing){tick.Dispose();DropArt();}
            base.Dispose(disposing);
        }
    }
}
