using System;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Windows.Forms;
using System.Collections.Generic;
using System.Web.Script.Serialization;

namespace LdcDesktop {
    internal sealed class LiveImport125 : Form {
        internal sealed class Row {
            public string[] branches {get;set;}
            public string title {get;set;} public string date {get;set;}
            public string @ref {get;set;} public int sides {get;set;}
        }
        internal sealed class Target {
            public string key {get;set;} public string member {get;set;} public string account {get;set;}
            public string provider {get;set;} public string device {get;set;} public bool following {get;set;}
            public override string ToString(){return member+"  ·  "+provider+"  ·  "+device+
                (following?(UiLanguage.English?"  ·  Following":"  ·  采集中"):"");}
        }
        internal sealed class Reply {
            public Target[] options {get;set;} public string route {get;set;}
            public string account {get;set;}
            public string @event {get;set;} public Row[] rows {get;set;}
            public string reason {get;set;} public string member {get;set;}
            public int recent {get;set;} public string stage {get;set;}
            public int done {get;set;} public int total {get;set;}
            public int sessions {get;set;} public int sides {get;set;} public int held {get;set;}
            public int existing {get;set;} public int added {get;set;} public int names {get;set;}
            public string ticket {get;set;} public int written {get;set;} public int renamed {get;set;}
            public string[] days {get;set;} public int parents {get;set;}
            public Dictionary<string,int> reasons {get;set;}
            public bool auto {get;set;} public int watching {get;set;}
        }
        readonly Action<object> send;
        readonly string provider,sourceLabel;
        readonly TextBox root;
        readonly ListView sessions;
        readonly Label header,note,result,status;
        readonly Button browse,next,stop,back,hide,all;
        readonly Button dayButton,clearDay;
        readonly Label dayLabel;
        Row[] catalog=new Row[0];
        string[] speechDays=new string[0],activityRange=new string[0],speechRange=new string[0];
        readonly HashSet<string> unticked=new HashSet<string>();
        int recents;
        readonly CheckBox sides,follow,names;
        sealed class ImportMeter : ProgressBar {
            public ImportMeter(){
                SetStyle(ControlStyles.UserPaint|ControlStyles.AllPaintingInWmPaint|ControlStyles.OptimizedDoubleBuffer,true);
            }
            public void Set(int n){Value=n;Invalidate();}
            protected override void OnPaint(PaintEventArgs e){
                e.Graphics.Clear(DeskStyle.Wash);
                using(var fill=new SolidBrush(DeskStyle.Blue))
                    e.Graphics.FillRectangle(fill,0,0,Width*Value/100,Height);
            }
        }
        readonly ImportMeter meter;
        string state="root",token="",member="";
        bool busy,watching,stopping,selecting;
        int updates,renames;
        string T(string cn,string en){return UiLanguage.English?en:cn;}
        Label LabelAt(int y,int h,string text,bool title=false){
            var v=new Label{Left=28,Top=y,Width=674,Height=h,Text=text,UseMnemonic=false,
                Font=new Font("Microsoft YaHei UI",title?15:10,title?FontStyle.Bold:FontStyle.Regular),
                ForeColor=title?DeskStyle.Ink:DeskStyle.Muted};
            Controls.Add(v);return v;
        }
        Button Btn(int x,int y,int width,string text,Action action,bool hot=false){
            var b=new Button{Left=x,Top=y,Width=width,Height=36,Text=text,UseMnemonic=false,FlatStyle=FlatStyle.Flat,
                BackColor=hot?DeskStyle.Blue:Color.White,ForeColor=hot?Color.White:DeskStyle.Blue,Cursor=Cursors.Hand};
            b.FlatAppearance.BorderColor=hot?DeskStyle.Blue:DeskStyle.Line;
            b.Click+=(s,e)=>action();Controls.Add(b);return b;
        }
        CheckBox Choice(int y,string caption,bool selected){
            var c=new CheckBox{Left=30,Top=y,Width=666,Height=30,Text=caption,Checked=selected,ForeColor=DeskStyle.Ink};
            Controls.Add(c);return c;
        }
        internal LiveImport125(Action<object> sender,Icon icon,Target dest){
            provider=dest.provider;member=dest.member;
            sourceLabel=provider+"    ·    "+dest.account.ToUpperInvariant()+"    ·    "+dest.device;
            send=body=>{
                var ser=new JavaScriptSerializer();
                var tagged=ser.Deserialize<Dictionary<string,object>>(ser.Serialize(body));
                tagged["route"]=dest.key;
                sender(tagged);
            };
            Icon=icon;
            Text=T("幻星湾 · 导入对话","Starlit Bay · Import chats")+" · "+member+" · "+provider;
            Font=new Font("Microsoft YaHei UI",10);
            BackColor=Color.White;ForeColor=DeskStyle.Ink;
            AutoScaleDimensions=new SizeF(96,96);AutoScaleMode=AutoScaleMode.Dpi;
            FormBorderStyle=FormBorderStyle.FixedDialog;MaximizeBox=false;
            StartPosition=FormStartPosition.CenterScreen;ClientSize=new Size(730,568);
            header=LabelAt(21,39,"",true);
            note=LabelAt(65,49,"");
            root=new TextBox{Left=30,Top=121,Width=510,Height=32,AccessibleName=T("工作区根目录","Workspace root")};
            Controls.Add(root);
            browse=Btn(555,115,145,T("选择文件夹…","Browse…"),Choose);
            dayLabel=LabelAt(173,30,"");dayLabel.Width=118;
            dayButton=Btn(151,163,268,"",PickDay);
            clearDay=Btn(429,163,120,T("清除日期","Clear dates"),()=>FilterDates(new string[0]));
            sessions=new ListView{Left=30,Top=207,Width=668,Height=154,FullRowSelect=true,HideSelection=false,
                    CheckBoxes=true,View=View.Details,HeaderStyle=ColumnHeaderStyle.Nonclickable,ShowItemToolTips=true};
            sessions.Columns.Add(T("会话名称","Conversation"),342);
            sessions.Columns.Add(T("最近活动","Last activity"),198);
            sessions.Columns.Add(T("侧聊","Branches"),90);
            Controls.Add(sessions);
            result=LabelAt(207,145,"");result.Padding=new Padding(14,9,14,5);result.BackColor=DeskStyle.Wash;
            sides=Choice(365,T("同时导入所选主会话下的侧聊","Include attached conversations"),true);
            sides.Width=495;
            names=Choice(395,T("仅同步已有会话的名称，不读取聊天正文","Only sync existing chat names, without reading messages"),false);
            names.Width=509;
            all=Btn(554,368,145,T("全选 / 取消","Select / clear all"),()=>{
                bool select=sessions.CheckedItems.Count!=sessions.Items.Count;
                selecting=true;sessions.BeginUpdate();try{foreach(ListViewItem item in sessions.Items)item.Checked=select;}
                finally{sessions.EndUpdate();selecting=false;Eligibility();}
            });
            follow=Choice(355,T("完成后自动跟随所选会话，直到停止、锁定或退出","Follow selected chats until stopped, locked or signed out"),false);
            status=LabelAt(429,50,"");status.AccessibleName=T("导入状态","Import status");
            meter=new ImportMeter{Left=30,Top=478,Width=668,Height=8,Maximum=100,AccessibleName=T("导入进度","Import progress")};
            Controls.Add(meter);
            stop=Btn(30,507,144,"",StopJob);
            back=Btn(30,507,137,T("返回","Back"),()=>{state="list";token="";follow.Checked=false;RefreshView();});
            hide=Btn(409,507,103,T("收起","Hide"),Hide);
            next=Btn(527,507,171,"",Advance,true);
            sessions.ItemChecked+=(s,e)=>{if(!busy&&!selecting&&state=="list"&&IsHandleCreated)BeginInvoke(new Action(Eligibility));};
            root.TextChanged+=(s,e)=>{if(next!=null)Eligibility();};
            follow.CheckedChanged+=(s,e)=>{if(state=="preview")Explain();};
            FormClosing+=(s,e)=>{if(e.CloseReason==CloseReason.UserClosing){e.Cancel=true;Hide();}};
            RefreshView();
        }
        void ShowDay(){
            bool list=state=="list";
            bool visible=list||state=="preview"&&speechDays.Length>0;
            string[] dates=list?activityRange:speechRange;
            dayLabel.Visible=dayButton.Visible=visible;
            clearDay.Visible=visible&&dates.Length>0;
            dayButton.Enabled=clearDay.Enabled=!busy&&!stopping;
            dayLabel.Text=list?T("按最近活动","Last activity"):T("按发言日期","Message date");
            dayButton.Text=DatePicker125.Caption(dates)+"  ▾";
        }
        void PickDay(){
            bool list=state=="list";
            if(busy||stopping||!list&&state!="preview")return;
            var keys=list?catalog.Select(r=>r.date.Substring(0,10)).Distinct().ToArray():speechDays;
            using(var picker=new DatePicker125(dayLabel.Text,keys,list?activityRange:speechRange)){
                if(picker.ShowDialog(this)==DialogResult.OK&&!IsDisposed&&!busy&&!stopping)
                    FilterDates(picker.Selection);
            }
        }
        void FilterDates(string[] span){
            if(stopping||busy)return;
            if(state=="list"){
                foreach(ListViewItem row in sessions.Items){
                    if(row.Checked)unticked.Remove((string)row.Tag);
                    else unticked.Add((string)row.Tag);
                }
                activityRange=span;
                Populate();ShowDay();
            }else if(state=="preview"&&!String.IsNullOrEmpty(token)){
                speechRange=span;
                var request=new{op="refine",ticket=token,days=span};
                token="";busy=true;follow.Checked=false;
                meter.Set(0);RefreshView();
                status.Text=T("正在核对匹配的会话…","Checking matches…");
                send(request);
            }
        }
        void Populate(){
            selecting=true;sessions.BeginUpdate();
            try{
                sessions.Items.Clear();
                foreach(var row in catalog){
                    string day=row.date.Substring(0,10);
                    if(activityRange.Length>0&&(String.CompareOrdinal(day,activityRange[0])<0||
                        String.CompareOrdinal(day,activityRange[1])>0))continue;
                    string name=String.IsNullOrEmpty(row.title)?T("未命名会话","Unnamed conversation"):row.title;
                    var detail=name;
                    if(row.branches!=null)foreach(var b in row.branches)
                        detail+="\r\n  ↳ "+(String.IsNullOrEmpty(b)?T("未命名侧聊","Untitled branch"):b);
                    sessions.Items.Add(new ListViewItem(new[]{name,row.date,row.sides.ToString()}){Checked=!unticked.Contains(row.@ref),Tag=row.@ref,ToolTipText=detail});
                }
            }finally{sessions.EndUpdate();selecting=false;Eligibility();}
            status.Text=String.Format(T("显示 {0} / {1} 个主会话。最近 15 分钟内变动的 {2} 组暂缓。\r\n只预检当前列表中勾选的会话。预检后可按实际发言日筛选。",
                "Showing {0} / {1} main chats. {2} recently changed groups deferred.\r\nOnly visible checked chats are previewed. Then filter by message date."),sessions.Items.Count,catalog.Length,recents);
        }
        void Explain(){
            if(String.IsNullOrEmpty(token)){
                status.Text=T("请返回调整选择，本次没有可以导入的会话。","No eligible chats. Go back to change the selection.");
                return;
            }
            status.Text=!follow.Checked?T("只执行本次操作。收起后可从托盘查看进度。","Run once. Reopen progress from the tray."):
                names.Checked?T("只跟随名称，显示最新名称。锁定或退出后停止。","Follow latest names only. Lock or exit to stop."):
                T("跟随新增正文和最新名称。不会加入新会话，锁定或退出后停止。","Follow new text and names. No new conversations. Lock or exit to stop.");
        }
        void Eligibility(){
            next.Enabled=!busy&&!watching&&(state=="root"?root.Text.Trim().Length>0:
                state=="list"?sessions.CheckedItems.Count>0:state!="preview"||!String.IsNullOrEmpty(token));
        }
        void RefreshView(){
            bool list=state=="list",intro=state=="root",confirm=state=="preview",done=state=="done";
            ShowDay();
            sessions.Visible=sides.Visible=names.Visible=all.Visible=list;
            sessions.Enabled=sides.Enabled=names.Enabled=all.Enabled=!busy;
            result.Visible=!list;
            root.ReadOnly=!intro||busy; browse.Enabled=!busy&&!watching;
            follow.Visible=confirm&&!String.IsNullOrEmpty(token);follow.Enabled=!busy;
            back.Visible=confirm&&!busy;
            next.Visible=!watching&&!busy;stop.Visible=busy||watching;
            stop.Enabled=!stopping;stop.Text=watching?T("停止跟随","Stop following"):T("取消","Cancel");
            meter.Visible=busy||done;
            header.Text=intro?T("选择工作区","Choose workspace")+" · "+provider:
              list?T("选择对话","Select conversations"):confirm?T("核对导入范围","Review selection"):
              watching?T("正在跟随所选会话","Following selected chats"):
              done?T("导入完成","Import complete"):T("本次操作已停止","Operation stopped");
            next.Text=intro?T("读取会话列表","List conversations"):list?T("预检所选","Preview selection"):
              confirm?(names.Checked?T("确认同步名称","Sync names"):T("确认导入","Confirm import")):T("重新选择","Start over");
            if(intro){
                note.Text=T("目标　","Destination   ")+member+T(" 的私人档案    ·    "," · Private archive · ")+sourceLabel;
                result.Text=T("仅匹配所选工作区的会话，不会扫描项目文件。\r\n\r\n下一步可以核对会话名称、侧聊和接收档案。\r\n预检前只核对索引与名称，导入无需停服。","Only matching workspace sessions are listed. Project files are never scanned.\r\n\r\nCheck names, branches and destination before preview. No need to stop the app.");
                status.Text=T("默认仅导入一次。现有会话和助手连接保持不变。","One import by default. Existing chats and connections stay open.");
            }else note.Text=String.Format(T("目标　{0} 的私人档案    ·    {1}\r\n只保留可见发言，排除工具输出、附件和子代理。","Destination   {0} · Private archive · {1}\r\nVisible messages only. No tools, attachments or subagents."),member,sourceLabel);
            if(confirm&&!busy)Explain();
            if(intro && provider=="DSH")result.Text=T("选择 DSH 中打开的项目根目录。只导入已完成回合的用户文字和助手最终答复。\r\n\r\n遇到分支来源不明确、回合未结束或格式不支持时会暂缓。","Select the DSH project folder. Only completed conversations with verifiable sources are supported.");
            Eligibility();
        }
        void Choose(){
            if(busy||watching)return;
            using(var f=new FolderBrowserDialog{ShowNewFolderButton=false,Description=T("选择工作区根目录","Select a workspace folder")}){
                if(f.ShowDialog(this)!=DialogResult.OK||IsDisposed)return;
                root.Text=f.SelectedPath;state="root";Advance();
            }
        }
        void StopJob(){
            if(stopping)return;
            stopping=true;stop.Enabled=false;next.Enabled=false;
            status.Text=T("正在停止，已经核验的记录会保留。","Stopping. Verified records will be kept.");
            send(new{op="stop"});
        }
        void Advance(){
            if(busy||watching||stopping)return;
            if(state=="done"||state=="end"){state="root";follow.Checked=false;RefreshView();return;}
            object request;
            if(state=="root"){
                follow.Checked=false;names.Checked=false;sides.Checked=true;
                request=new{op="catalog",folder=root.Text.Trim()};
            }else if(state=="list"){
                speechRange=speechDays=new string[0];
                string[] groups=sessions.CheckedItems.Cast<ListViewItem>().Select(i=>(string)i.Tag).ToArray();
                if(groups.Length==0)return;
                request=new{op="preview",groups=groups,sides=sides.Checked,namesOnly=names.Checked};
            }else if(state=="preview"&&!String.IsNullOrEmpty(token)){
                request=new{op="commit",ticket=token,follow=follow.Checked};
            }else return;
            busy=true;RefreshView();
            meter.Set(0);
            status.Text=state=="root"?T("正在核对工作区索引…","Reading workspace index…"):T("正在核对所选会话…","Checking chats…");
            send(request);
        }
        internal void Receive(Reply r){
            if(stopping&&r.@event!="stopped")return;
            if(r.@event=="progress"){
                meter.Set(r.total==0?100:Math.Min(100,(int)(100.0*r.done/r.total)));
                string action=r.stage=="write"?T("写入并核验分段","Saving parts"):r.stage=="verify"?T("复核会话","Rechecking chats"):T("预检会话","Checking chats");
                status.Text=action+"     "+r.done+" / "+r.total+"    "+meter.Value+"%"+T("       可收起窗口，稍后从托盘查看。","       Hide and return from the tray.");
                return;
            }
            busy=stopping=false;watching=r.auto;
            meter.Set(0);
            if(r.@event=="catalog"){
                member=r.member;state="list";catalog=r.rows;recents=r.recent;
                activityRange=speechRange=speechDays=new string[0];unticked.Clear();Populate();
            }else if(r.@event=="preview"){
                state="preview";token=r.ticket;speechDays=r.days??new string[0];
                result.Text=String.Format(T("主会话 {0} 个　　侧聊 {1} 个　　可用名称 {2} 个\r\n\r\n新增正文 {3} 条　　已有 {4} 段　　暂缓 {5} 个会话\r\n\r\n只保留最新名称，原有正文不会被覆盖。","{0} main chats, {1} branches, {2} available names\r\n\r\n{3} new messages, {4} existing parts, {5} chats held\r\n\r\nOnly the latest names are displayed. Original messages are never overwritten."),r.sessions-r.sides,r.sides,r.names,r.added,r.existing,r.held);
                if(names.Checked)result.Text=String.Format(T("仅同步名称，未读取聊天正文。\r\n\r\n主会话 {0} 个　　侧聊 {1} 个　　可用名称 {2} 个　　暂缓 {3} 个","Only sync names. No messages read.\r\n\r\n{0} main chats, {1} branches, {2} available names, {3} held."),r.sessions-r.sides,r.sides,r.names,r.held);
                if(speechRange.Length>0){
                    result.Text=result.Text.Replace(T("只保留最新名称，原有正文不会被覆盖。","Only the latest names are displayed. Original messages are never overwritten."),
                        T("保留匹配会话的全部发言。","Keep entire matching conversations.")+
                        (r.parents>0?String.Format(T(" 已含侧聊所属的 {0} 个主会话。"," Includes {0} required parents."),r.parents):""));
                }
                if(r.reasons!=null&&r.held>0){
                    var reasons=r.reasons.Select(p=>(p.Key=="sensitive_manual_review"?T("隐私复核","Privacy review"):
                        p.Key=="incomplete_turn"?T("回合未完成","Incomplete turn"):p.Key=="missing"?T("尚未归档","Not archived"):p.Key=="parent"?T("主会话暂缓","Parent held"):
                        p.Key=="prefix_changed"?T("原文有变化","Changed text"):T("需核对格式","Check format"))+" "+p.Value);
                    result.Text+="\r\n"+String.Join("  ·  ",reasons);
                }
            }else if(r.@event=="done"||r.@event=="update"){
                state="done";meter.Set(100);
                if(r.@event=="done")updates=renames=0;
                updates+=r.written;renames+=r.renamed;
                result.Text=String.Format(T("已核验新增 {0} 段，更新了 {1} 个名称。\r\n\r\n记忆库 → 成员记忆 → {2} → 原始对话","Added {0} verified parts. Updated {1} names.\r\n\r\nMemory → Member memories → {2} → Original conversations"),updates,renames,member);
                status.Text=watching?(names.Checked?T("仅跟随名称","Following names only"):T("跟随新增正文和名称","Following new text and names"))+"  ·  "+DateTime.Now.ToString("HH:mm:ss"):T("已完成本次导入。自动采集已关闭。","Import finished. Following is off.");
            }else{
                state="end";
                result.Text=r.@event=="stopped"?T("已停止。已写入的记录会保留。","Stopped. Saved entries are kept."):
                   r.reason=="bad_selection"?T("一次最多选择 1,024 个会话，含侧聊。请缩小范围。","Select up to 1,024 chats, including branches."):
                   r.reason=="changed_file"?T("会话有变化，请稍后重新预检。","Chats changed. Review again later."):
                   r.reason=="expired"?T("预检已过期，请重新选择对话。","Preview expired. Select conversations again."):
                   r.reason=="unsupported"||r.reason=="untrusted_path"?T("连接器尚不支持这份索引或路径。请核对来源并查看接入手册。","Check this source and its adapter in the connector guide."):
                   r.reason=="invalid_root"?T("请选本机固定磁盘上的项目目录。","Choose a project folder on a fixed local drive."):
                   r.reason=="grant"||r.reason=="module"?T("请检查助手的档案权限和档案室模块。","Check the assistant's archive permissions and module."):
                   T("会话或访问状态有变化，请重新预检。已写入的内容可按原编号核对。","The conversation or access may have changed. Review your selection again. Saved parts can be checked by ID.");
                status.Text=T("未开启自动采集。","Following is off.");
            }
            RefreshView();
        }
    }
}
