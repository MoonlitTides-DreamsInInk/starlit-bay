using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Windows.Forms;

namespace LdcDesktop {
    // Shared with the desk palette in web/room.css. Keep the native controls for
    // keyboard access, password masking and Windows accessibility services.
    internal static class DeskStyle {
        internal static readonly Color Ink=Color.FromArgb(30,50,71);
        internal static readonly Color Muted=Color.FromArgb(85,108,132);
        internal static readonly Color Blue=Color.FromArgb(40,93,135);
        internal static readonly Color Wash=Color.FromArgb(240,246,251);
        internal static readonly Color Line=Color.FromArgb(202,218,233);

        internal static void Round(Graphics g,Rectangle r,int radius,Color fill,Color border) {
            int d=Math.Min(Math.Min(r.Width,r.Height),radius*2);
            if(d<1)return;
            var old=g.SmoothingMode;
            g.SmoothingMode=SmoothingMode.AntiAlias;
            using(var shape=new GraphicsPath())
            using(var brush=new SolidBrush(fill)) {
                shape.AddArc(r.X,r.Y,d,d,180,90);
                shape.AddArc(r.Right-d,r.Y,d,d,270,90);
                shape.AddArc(r.Right-d,r.Bottom-d,d,d,0,90);
                shape.AddArc(r.X,r.Bottom-d,d,d,90,90);
                shape.CloseFigure();
                g.FillPath(brush,shape);
                if(border.A>0)using(var pen=new Pen(border))g.DrawPath(pen,shape);
            }
            g.SmoothingMode=old;
        }

        internal static Bitmap Banner(int w,int h,float scale) {
            var image=new Bitmap(w,h);
            using(var g=Graphics.FromImage(image)) {
                g.Clear(Color.White);
                using(var source=typeof(DeskStyle).Assembly.GetManifestResourceStream("BayLake"))
                using(var tile=new Bitmap(w,h)) {
                    using(var bg=Graphics.FromImage(tile)) {
                        bg.Clear(Color.FromArgb(17,49,87));
                        if(source!=null)using(var scene=Image.FromStream(source)) {
                            bg.InterpolationMode=InterpolationMode.HighQualityBicubic;
                            float crop=Math.Min(scene.Height,(float)h*scene.Width/w);
                            bg.DrawImage(scene,new Rectangle(0,0,w,h),0,(scene.Height-crop)*.52f,scene.Width,crop,GraphicsUnit.Pixel);
                        }
                        using(var shade=new LinearGradientBrush(new Point(0,0),new Point(w*3/4,0),
                              Color.FromArgb(195,6,32,64),Color.FromArgb(0,6,32,64)))
                            bg.FillRectangle(shade,0,0,w*3/4,h);
                    }
                    using(var picture=new TextureBrush(tile)) {
                        int d=(int)(28*scale);
                        using(var frame=new GraphicsPath()) {
                            frame.AddArc(0,0,d,d,180,90);
                            frame.AddArc(w-d,0,d,d,270,90);
                            frame.AddArc(w-d,h-d,d,d,0,90);
                            frame.AddArc(0,h-d,d,d,90,90);
                            frame.CloseFigure();
                            g.SmoothingMode=SmoothingMode.AntiAlias;
                            g.FillPath(picture,frame);
                        }
                    }
                }
                g.TranslateTransform(22*scale,20*scale);
                g.ScaleTransform(.56F*scale,.56F*scale);
                Startup.Mark(g);
            }
            return image;
        }

        internal static void Field(Control panel,TextBox box,int x,int y) {
            panel.Controls.Add(box);
            panel.Paint+=(s,e)=>{
                if(!box.Visible)return;
                var r=box.Bounds;
                r.Inflate(x,y);
                Round(e.Graphics,r,y+2,box.BackColor,box.ReadOnly?Color.Transparent:box.Focused?Blue:Line);
            };
            box.GotFocus+=(s,e)=>panel.Invalidate();
            box.LostFocus+=(s,e)=>panel.Invalidate();
            box.ReadOnlyChanged+=(s,e)=>panel.Invalidate();
        }

        internal static bool ConfirmDiscard(Form owner,string action) {
            using(var dialog=new Form {Text=UiLanguage.T("幻星湾"),Icon=owner.Icon,BackColor=Color.White,ForeColor=Ink,
                    StartPosition=FormStartPosition.CenterParent,ShowInTaskbar=false,
                    FormBorderStyle=FormBorderStyle.FixedDialog,MaximizeBox=false,MinimizeBox=false,
                    AutoScaleMode=AutoScaleMode.None})
            using(var normal=new Font("Microsoft YaHei UI",10F))
            using(var title=new Font(normal.FontFamily,13F,FontStyle.Bold)) {
                dialog.Font=normal;
                float dpi=dialog.DeviceDpi/96F;
                Func<int,int> p=n=>(int)Math.Round(n*dpi);
                Func<int,int,int,int,Rectangle> bounds=(x,y,w,h)=>new Rectangle(p(x),p(y),p(w),p(h));
                dialog.ClientSize=new Size(p(454),p(186));
                dialog.Controls.Add(new Label{Text=UiLanguage.T("还有内容未保存"),Bounds=bounds(24,20,405,34),Font=title});
                dialog.Controls.Add(new Label{Text=UiLanguage.T(action+"会丢失未保存的内容。如果正在保存，请等保存完成后再试。"),
                    Bounds=bounds(24,61,405,52),ForeColor=Muted});
                var cancel=new DeskButton(true){Text=UiLanguage.T("返回工作台"),Bounds=bounds(299,126,131,38),DialogResult=DialogResult.Cancel};
                dialog.Controls.Add(cancel);
                dialog.Controls.Add(new DeskButton(false){Text=UiLanguage.T("放弃并"+action),Bounds=bounds(24,126,187,38),DialogResult=DialogResult.OK});
                dialog.CancelButton=dialog.AcceptButton=cancel;
                dialog.ActiveControl=cancel;
                return dialog.ShowDialog(owner)==DialogResult.OK;
            }
        }

        internal static ContextMenuStrip TrayMenu() {
            var menu=new ContextMenuStrip {ShowImageMargin=false,ShowCheckMargin=false,BackColor=Color.White,
                ForeColor=Ink,Renderer=new TrayPainter(),Padding=new Padding(4),Text=UiLanguage.T("幻星湾 · 托盘菜单")};
            menu.ItemAdded+=(s,e)=>{
                if(e.Item is ToolStripMenuItem)e.Item.Padding=new Padding(12,7,22,7);
            };
            return menu;
        }

        sealed class TrayPainter : ToolStripProfessionalRenderer {
            internal TrayPainter(){RoundedEdges=false;}
            protected override void OnRenderMenuItemBackground(ToolStripItemRenderEventArgs e) {
                if(e.Item.Enabled&&e.Item.Selected)
                    Round(e.Graphics,new Rectangle(1,1,e.Item.Width-3,e.Item.Height-3),6,Color.FromArgb(229,239,248),Color.Transparent);
            }
            protected override void OnRenderItemText(ToolStripItemTextRenderEventArgs e) {
                e.TextColor=!e.Item.Enabled?Muted:e.Item.Selected?Blue:Ink;
                TextRenderer.DrawText(e.Graphics,e.Text,e.TextFont,e.TextRectangle,e.TextColor,e.TextFormat);
            }
            protected override void OnRenderSeparator(ToolStripSeparatorRenderEventArgs e) {
                int y=e.Item.Height/2;
                using(var pen=new Pen(Color.FromArgb(227,235,243)))e.Graphics.DrawLine(pen,10,y,e.Item.Width-10,y);
            }
            protected override void OnRenderToolStripBorder(ToolStripRenderEventArgs e) {
                using(var pen=new Pen(Line))e.Graphics.DrawRectangle(pen,0,0,e.ToolStrip.Width-1,e.ToolStrip.Height-1);
            }
        }
    }

    internal sealed class DeskPage : Panel {
        internal DeskPage(){DoubleBuffered=true;}
    }

    internal sealed class DeskButton : Button {
        readonly bool primary;
        bool hover,pressed;
        internal DeskButton(bool primary) {
            this.primary=primary;
            FlatStyle=FlatStyle.Flat;
            FlatAppearance.BorderSize=0;
            DoubleBuffered=true;
            Cursor=Cursors.Hand;
        }
        protected override void OnMouseEnter(EventArgs e){base.OnMouseEnter(e);hover=true;Invalidate();}
        protected override void OnMouseLeave(EventArgs e){base.OnMouseLeave(e);hover=pressed=false;Invalidate();}
        protected override void OnMouseDown(MouseEventArgs e){base.OnMouseDown(e);pressed=true;Invalidate();}
        protected override void OnMouseUp(MouseEventArgs e){base.OnMouseUp(e);pressed=false;Invalidate();}
        protected override void OnPaint(PaintEventArgs e) {
            var g=e.Graphics;
            if(Parent.BackgroundImage!=null && Parent.BackgroundImageLayout==ImageLayout.None)
                g.DrawImage(Parent.BackgroundImage,ClientRectangle,Bounds,GraphicsUnit.Pixel);
            else g.Clear(Parent.BackColor);
            var fill=!Enabled?DeskStyle.Wash:primary?(pressed?Color.FromArgb(26,70,108):hover?Color.FromArgb(48,111,160):DeskStyle.Blue):
                     pressed||hover?DeskStyle.Wash:Color.White;
            var text=!Enabled?DeskStyle.Muted:primary?Color.White:DeskStyle.Blue;
            var line=!Enabled?Color.Transparent:primary?fill:Focused||hover?DeskStyle.Blue:DeskStyle.Line;
            DeskStyle.Round(g,new Rectangle(0,0,Width-1,Height-1),Math.Max(4,Height/4),fill,line);
            TextRenderer.DrawText(g,Text,Font,ClientRectangle,text,TextFormatFlags.NoPrefix|TextFormatFlags.VerticalCenter|
                TextFormatFlags.HorizontalCenter|TextFormatFlags.SingleLine|TextFormatFlags.NoPadding);
            if(Focused&&ShowFocusCues)ControlPaint.DrawFocusRectangle(g,Rectangle.Inflate(ClientRectangle,-5,-5),text,fill);
        }
    }
}
