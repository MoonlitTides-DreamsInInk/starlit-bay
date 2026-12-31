// SPDX-License-Identifier: MPL-2.0
// Compiled only into an isolated UI test executable. No remote control socket.
using System;
using System.IO;
using System.Text;
using System.Threading.Tasks;
using Microsoft.Web.WebView2.Core;

namespace LdcDesktop {
    internal sealed partial class Workbench {
        private CoreWebView2 probe;
        private const string Prelude =
            "(()=>{const q=s=>document.querySelector(s),v=s=>!!q(s)?.getClientRects().length,"+
            "text=s=>q(s)?.textContent,has=s=>document.body.innerText.includes(s);return ";
        private static void Log(string text) {
            File.AppendAllText(Program.FileAt("result.txt"),text+Environment.NewLine,Encoding.UTF8);
        }
        private async Task WaitFor(string expression, int seconds=16) {
            var until=DateTime.UtcNow.AddSeconds(seconds);
            while (DateTime.UtcNow<until) {
                if (await probe.ExecuteScriptAsync(Prelude+"!!("+expression+");})()")=="true") return;
                await Task.Delay(125);
            }
            Log("TIMEOUT "+expression);
            throw new TimeoutException();
        }
        private async Task Click(string selector, string containing=null) {
            // Only fixed selectors and synthetic test labels are used here.
            var target=containing==null?"q('"+selector+"')":
                "Array.from(document.querySelectorAll('"+selector+"')).find(e=>e.textContent.includes('"+containing+"'))";
            // Wait out layout changes and drawer transitions before the single click.
            var ready="(()=>{const el="+target+";if(!el?.getClientRects().length||el.disabled)return false;"+
                "el.scrollIntoView({block:'center',behavior:'instant'});const r=el.getBoundingClientRect();"+
                "return el.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))})()";
            await WaitFor(ready);
            if(await probe.ExecuteScriptAsync(Prelude+ready+"&&("+target+".click(),true);})()")!="true")
                throw new InvalidOperationException("Control no longer available: "+selector);
        }
        private async Task Snapshot(string name) {
            await Task.Delay(250);
            using (var stream=File.Create(Program.FileAt("screen-"+name+".png"))) {
                await probe.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,stream);
            }
        }
        private const string Legend="Use a solid blue line outbound and a dashed gold line for the return.";
        private const string Revised=Legend+" Check B03 before coloring the lighthouse.";
        private const string RecordsReady="v('#memberMemoryRows:not([aria-busy]) [data-mm=read]')&&q('#memberMemoryAccount').value==='ink'";
        private const string Saved="!v('#memberMemoryDialog')&&!q('#memberMemoryDialog[aria-busy]')&&"+RecordsReady;
        private async Task OpenMemberMemory() {
            await Click("#views [data-view=mem]");
            await Click("#memoryBar [data-scope=members]");
            await WaitFor("v('#memberMemoryAccount')&&q('#memberMemoryAccount [value=ink]')");
            await probe.ExecuteScriptAsync("(()=>{const list=document.getElementById('memberMemoryAccount');list.value='ink';list.dispatchEvent(new Event('change',{bubbles:true}))})()");
            await WaitFor(RecordsReady);
        }
        private async Task ReadOriginal(bool snapshot) {
            await Click(".mm-parts [data-part=dialogs]");
            await WaitFor("v('.mm-record[data-mm=dialog]')&&has('lighthouse')");
            await Click(".mm-record[data-mm=dialog]");
            await WaitFor("v('#memberMemoryClose')&&text('#memberMemoryDialog').includes('19:17')&&"+
                "text('#memberMemoryDialog').includes('dashed gold line')&&!text('#memberMemoryDialog').includes('Check B03 before coloring')&&"+
                "!q('#memberMemoryDialog [data-mm=correct]')");
            if(snapshot)await Snapshot("06-original");
            await Click("#memberMemoryClose");
            await Click(".mm-parts [data-part=records]");
            await WaitFor(RecordsReady);
        }
        private async Task OpenLegend(string expected) {
            await Click("#memberMemoryRows [data-mm=read]","Map legend");
            await WaitFor("v('#memberMemoryText')&&text('#memberMemoryText')==='"+expected+"'");
        }
        private async Task CorrectLegend() {
            await Click("#memoryBar [data-mm=configure]");
            await WaitFor("v('#memberMemoryRequireConfirmation')&&!q('#memberMemoryRequireConfirmation').checked&&q('#memberMemorySubmit').disabled");
            await Click("#memberMemoryClose");
            await OpenLegend(Legend);
            await WaitFor("v('#memberMemoryDialog [data-mm=source]')&&v('#memberMemoryDialog [data-mm=suggest]')");
            await Click("#memberMemoryDialog [data-mm=correct]");
            await WaitFor("v('#memberMemoryCorrectConfirm')&&q('#memberMemoryCorrectConfirm').validity.valueMissing&&"+
                "q('#memberMemoryForm textarea[name=text]').value==='"+Legend+"'");
            await probe.ExecuteScriptAsync("(()=>{const fill=(name,value)=>{const el=document.querySelector('#memberMemoryForm textarea[name='+name+']');"+
                "el.value=value;el.dispatchEvent(new Event('input',{bubbles:true}));};fill('text','"+Revised+"');fill('reason','Verified line four at 19:17.');})()");
            await Click("#memberMemoryCorrectConfirm");
            await WaitFor("q('#memberMemoryForm').checkValidity()");
            await Click("#memberMemorySubmit");
            await WaitFor(Saved);
            await OpenLegend(Revised);
            await Click("#memberMemoryClose");
            await ReadOriginal(false);
            Log("PASS direct owner correction created a revision and left the original conversation unchanged");

            await Click("#memoryBar [data-mm=configure]");
            await Click("#memberMemoryRequireConfirmation");
            await WaitFor("q('#memberMemoryRequireConfirmation').checked&&!q('#memberMemorySubmit').disabled");
            await Click("#memberMemorySubmit");
            await WaitFor(Saved);
            await OpenLegend(Revised);
            await WaitFor("v('#memberMemoryDialog [data-mm=suggest]')&&!q('#memberMemoryDialog [data-mm=correct]')");
            await Click("#memberMemoryClose");
            Log("PASS enabling member approval leaves only the suggestion action");
        }
        private async Task RemoveArchive() {
            await Click("#views [data-view=mem]");
            await WaitFor("v('#views [data-view=mem][aria-current=page]')");
            // Watch documents visited after setup, including very short paints.
            await probe.AddScriptToExecuteOnDocumentCreatedAsync(
                "new MutationObserver(()=>{const el=document.querySelector('#baseDesk > main');"+
                "if(el&&el.getClientRects().length)sessionStorage.setItem('test.sawWelcome',document.readyState)"+
                "}).observe(document,{subtree:true,childList:true,attributes:true,attributeFilter:['data-preparing','hidden']})");
            await Click("#desktopModules");
            await probe.ExecuteScriptAsync("window.testSamePanel=document.querySelector('#desktopModulePanel')");
            await Click("#desktopModulePanel [data-module=archive-room] [data-dm-action=uninstall]");
            await WaitFor("v('#dmChangePreview')&&text('#dmChangePreview').includes('archive-room')");
            await Click("#dmChangeConfirm");
            const string samePanel="window.testSamePanel===q('#desktopModulePanel[open]')&&v('#desktopModulePanel [data-module=archive-room][data-state=uninstalled]')";
            const string usable="v('#desktopModulePanel [data-module=memory][data-state=enabled] [data-dm-action=open]')";
            await WaitFor(samePanel+"&&"+usable,40);
            await Click("#desktopModulePanel [data-module=memory] [data-dm-action=disable]");
            await Click("#dmChangeConfirm");
            await WaitFor(samePanel+"&&v('#desktopModulePanel [data-module=memory][data-state=disabled]')",40);
            await probe.ExecuteScriptAsync("window.dispatchEvent(new Event('focus'))");
            await Task.Delay(7000);
            await WaitFor(samePanel+"&&v('#desktopModulePanel [data-module=memory] [data-dm-action=enable]')");
            await Click("#desktopModulePanel [data-module=memory] [data-dm-action=enable]");
            await WaitFor(samePanel+"&&"+usable,40);
            await Snapshot("09a-in-place");
            Log("PASS same manager and document across uninstall, all record services off, focus, heartbeat and re-enable");
            await Click("#desktopModuleClose");
            const string standalone="v('#views [data-view=mem][aria-current=page]')&&!v('#views [data-view=chat]')&&!v('#views [data-view=docs]')&&"+
                "window.BayI18n.has('memory')&&!window.BayI18n.has('archive-room')";
            await WaitFor("document.documentElement.lang==='zh-CN'&&"+standalone,60);
            await Click("#bayLanguage");
            await WaitFor("document.documentElement.lang==='en'&&"+standalone,35);
            await WaitFor("!sessionStorage.getItem('test.sawWelcome')");
            Log("PASS restored Memory after closing manager and switching language, no empty catalog flashed");
            await OpenMemberMemory();
            await WaitFor("!q('.mm-parts [data-part=dialogs]')");
            await OpenLegend(Revised);
            await WaitFor("!q('#memberMemoryDialog [data-mm=source]')&&!q('#memberMemoryDialog [data-mm=correct]')&&v('#memberMemoryDialog [data-mm=suggest]')");
            await Click("#memberMemoryDialog [data-mm=history]");
            // The linked example is first proposed and then confirmed. A correction adds exactly one revision.
            await WaitFor("document.querySelectorAll('#memberMemoryHistory [data-mm=version]').length===3&&"+
                "document.querySelectorAll('#memberMemoryHistory [aria-current=true]').length===1&&v('#memberMemoryHistory [aria-current=true]')");
            await Click("#memberMemoryHistory [data-mm=version]:not([disabled])");
            await WaitFor("text('#memberMemoryText')==='"+Legend+"'&&!q('#memberMemoryDialog [data-mm=correct]')");
            await Snapshot("10-memory-history");
            await Click("#memberMemoryClose");
            Log("PASS independent bilingual memory and revision history after removing archive, no conversation or source access");
            await Click("#desktopModules");
            await WaitFor("!!q('#desktopModulePanel[open] #dmPackFile')");
            // Feed the actual bundled package to the normal inspection and confirmation path.
            string pkg=Convert.ToBase64String(File.ReadAllBytes(Program.FileAt(@"packages\档案室.hxwmod")));
            await probe.ExecuteScriptAsync(
                "(()=>{const el=document.getElementById('dmPackFile'),dt=new DataTransfer();"+
                "dt.items.add(new File([Uint8Array.from(atob('"+pkg+"'),c=>c.charCodeAt(0))],'档案室.hxwmod'));"+
                "el.files=dt.files;el.dispatchEvent(new Event('change',{bubbles:true}))})()");
            await WaitFor("v('#dmPackPreview')&&text('#dmPackPreview').includes('archive-room')");
            await Click("#dmPackConfirm");
            await WaitFor("v('#desktopModulePanel[open] [data-module=archive-room][data-state=enabled] [data-dm-action=open]')",45);
            await Click("#desktopModulePanel [data-module=archive-room] [data-dm-action=open]");
            await WaitFor("v('#views [data-view=chat][aria-current=page]')&&v('#views [data-view=mem]')&&!v('#desktopModulePanel')",40);
            await WaitFor("!sessionStorage.getItem('test.sawWelcome')");
            await Snapshot("11-open-archive");
            Log("PASS reinstalled the bundled archive and opened Conversations directly, no intermediate welcome");
            // Close as soon as the new catalog is committed, not after the
            // remaining worker starts. The welcome catalog must never paint.
            await Click("#desktopModules");
            await Click("#desktopModulePanel [data-module=memory] [data-dm-action=disable]");
            await Click("#dmChangeConfirm");
            await WaitFor("v('#desktopModulePanel [data-module=memory][data-state=disabled]')",35);
            await Click("#desktopModuleClose");
            await WaitFor("v('#views [data-view=chat][aria-current=page]')&&!q('#views [data-view=mem]')&&"+
                "window.BayI18n.has('archive-room')&&!window.BayI18n.has('memory')",50);
            await WaitFor("!sessionStorage.getItem('test.sawWelcome')");
            Log("PASS immediate close during record service restart kept Conversations, no empty catalog painted");
        }
        private async Task Field(string selector,string value) {
            await WaitFor("v('"+selector+"')&&!q('"+selector+"').disabled");
            var json=new System.Web.Script.Serialization.JavaScriptSerializer().Serialize(value);
            await probe.ExecuteScriptAsync("(()=>{const el=document.querySelector('"+selector+"');el.value="+json+
                ";for(const t of ['input','change'])el.dispatchEvent(new Event(t,{bubbles:true}))})()");
        }
        private const string Proof="North Shore map proof";
        private const string ThreeCriteria="document.querySelectorAll('#teamCriteria [data-criterion]').length===3";
        private const string ConfirmTask="#teamDialog button[type=submit]";
        private async Task AsMember(string member) {
            await Field("#hubMember",member);
            await WaitFor("q('#hubMember')?.value==='"+member+"'&&v('[data-team=task]')&&has('"+Proof+"')",40);
            await Click("[data-team=task]",Proof);
            await WaitFor(ThreeCriteria);
        }
        private async Task CheckFirstTwo() {
            await WaitFor("v('#teamReviewProgress')&&document.querySelectorAll('#teamDialog input[name=checks]:checked').length===0");
            await Click("#teamDialog input[name=checks][value=\"0\"]");
            await Click("#teamDialog input[name=checks][value=\"1\"]");
            await WaitFor("document.querySelectorAll('#teamDialog input[name=checks]:checked').length===2&&text('#teamReviewProgress')==='2 of 3 checked'");
        }
        private async Task Deliver(string text) {
            await Click("[data-team=submit]");
            await Field("#teamDialog textarea[name=text]",text);
            await Click(ConfirmTask);
            await WaitFor("!v('#teamDialog')&&text('.tm-timeline')?.includes('"+text+"')",30);
        }
        private const string CheckedHistory=
            "document.querySelectorAll('.tm-timeline [data-op=submit]').length===2&&"+
            "document.querySelectorAll('.tm-timeline [data-op=return] [data-check=false]').length===1&&"+
            "document.querySelectorAll('.tm-timeline [data-op=approve] [data-check=true]').length===3&&"+
            "text('.tm-timeline').includes('Add the chart reference')";
        private async Task ReviewChecklist() {
            var root=new Uri(probe.Source).GetLeftPart(UriPartial.Authority);
            probe.Navigate(root+"/collaboration");
            await WaitFor("v('#teamFilter')&&has('North Shore map')&&v('[data-team=task-new]')",45);
            await Click("[data-team=task-new]");
            await Field("#teamDialog input[name=title]",Proof);
            await Field("#teamDialog textarea[name=text]","Check the route legend and the source for the lighthouse.");
            await Field("#teamCriteriaInput","The outbound line is solid blue.\nThe return line is dashed gold.\nThe lighthouse cites chart B03.");
            await Field("#teamDialog select[name=assignee]","ink");
            await Field("#teamDialog select[name=reviewer]","star");
            await Click(ConfirmTask);
            await WaitFor("!v('#teamDialog')&&has('"+Proof+"')",30);
            await Click("[data-team=task]",Proof);
            await WaitFor(ThreeCriteria);
            await AsMember("ink");
            await Click("[data-team=accept]");
            await Deliver("Both lines match the legend. The lighthouse is marked.");
            await AsMember("star");
            await Click("[data-team=return]");
            await CheckFirstTwo();
            await Field("#teamDialog textarea[name=text]","Add the chart reference for the lighthouse.");
            await Click(ConfirmTask);
            await WaitFor("!v('#teamDialog')&&v('.tm-timeline [data-op=return] [data-check=false]')",30);
            Log("PASS separate criteria and delivery, partial checks and return reason");
            await AsMember("ink");
            await Deliver("Both lines checked again. Added chart B03 beside the lighthouse.");
            await AsMember("star");
            await Click("[data-team=approve]");
            await CheckFirstTwo();
            await WaitFor("q('#teamDialog button[type=submit]').disabled");
            await Snapshot("13-review");
            await Click("#teamDialog input[name=checks][value=\"2\"]");
            await Click(ConfirmTask);
            await WaitFor("!v('#teamDialog')&&"+CheckedHistory,30);
            await probe.ExecuteScriptAsync("window.testOldReview=true");
            probe.Reload();
            await WaitFor("!window.testOldReview&&v('[data-team=task]')&&has('"+Proof+"')",45);
            await Click("[data-team=task]",Proof);
            await WaitFor(CheckedHistory);
            await Snapshot("14-history");
            Log("PASS resubmission requires fresh checks, partial approval blocked, both reviews visible after reload");
        }
        private async Task QuickDemo() {
            await WaitFor("v('#qsTryDemo')&&!q('#qsTryDemo').disabled&&text('#qsTryDemo')==='一键体验'&&!v('#qsInstall')",45);
            await Snapshot("12-start-zh");
            await Click("#qsLang-en");
            await WaitFor("v('#qsTryDemo')&&text('#qsTryDemo')==='Try demo'&&!q('#qsTryDemo').disabled");
            await Snapshot("12-start-en");
            await probe.ExecuteScriptAsync("(()=>{const button=document.querySelector('#qsTryDemo');button.click();button.click()})()");
            await WaitFor("document.readyState==='complete'&&v('#sidebar')&&has('Find the fourth line')&&!v('#bayStart130')",180);
            await WaitFor("['archive-room','exchange','collaboration','memory'].every(k=>window.BayI18n.has(k))");
            await Snapshot("12-desk");
            await Click("#desktopModules");
            await Click("#dmQuickStart");
            await WaitFor("v('#qsExample')&&text('#qsExample')==='Added'&&!v('#qsTryDemo')&&!v('#qsInstall')");
            await probe.ExecuteScriptAsync("window.testOldDesk=true");
            await Click("#qsDesk");
            await WaitFor("!window.testOldDesk&&document.readyState==='complete'&&!v('#bayStart130')&&v('#sidebar')",40);
            Log("PASS Try demo in a clean profile, rapid clicks, four modules, single sample and automatic desktop");
            await ReviewChecklist();
        }
        [System.Runtime.InteropServices.DllImport("user32.dll",CharSet=System.Runtime.InteropServices.CharSet.Unicode)]
        static extern IntPtr FindWindowEx(IntPtr parent, IntPtr last, string cls, string text);
        [System.Runtime.InteropServices.DllImport("user32.dll",CharSet=System.Runtime.InteropServices.CharSet.Unicode)]
        static extern int GetWindowText(IntPtr h, StringBuilder b, int length);
        private async Task ConfirmLocalInvite() {
            // This test runs on a private desktop with a new, empty synthetic store.
            // Only compare in memory, never append the code or device ID to test logs.
            string id=(await probe.ExecuteScriptAsync(Prelude+"q('#ivText').value.split('--connect ').pop().trim();})()")).Trim('"');
            if(!System.Text.RegularExpressions.Regex.IsMatch(id,"^[0-9a-f]{24}$")) throw new InvalidOperationException();
            var psi=new System.Diagnostics.ProcessStartInfo(Program.FileAt(@"core\app\runtime\python.exe"),
                "-IBu -X utf8 \""+Program.FileAt(@"desktop\mcp121.py")+"\" --connect "+id+" Codex 1.0") {
                UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true,
                WorkingDirectory=Path.GetDirectoryName(Program.FileAt("invites.test"))
            };
            using(var client=System.Diagnostics.Process.Start(psi)) {
                try {
                    var output=client.StandardOutput.ReadToEndAsync();
                    await Click("#bay18 [data-a18=admin]");
                    await WaitFor("v('#bay18 [data-a18=approve]')&&has('Demo · Codex')",35);
                    string code=(await probe.ExecuteScriptAsync(Prelude+"text('#bay18 .ac-line strong');})()")).Trim('"');
                    if(!System.Text.RegularExpressions.Regex.IsMatch(code,"^[0-9A-F]{8}$")) throw new InvalidOperationException();
                    IntPtr box=IntPtr.Zero;
                    for(int i=0;i<120&&box==IntPtr.Zero;i++){
                        await Task.Delay(150);
                        box=FindWindowEx(IntPtr.Zero,IntPtr.Zero,"#32770","幻星湾 · Starlit Bay");
                    }
                    if(box==IntPtr.Zero)throw new InvalidOperationException("Local confirmation missing");
                    bool match=false;
                    IntPtr label=IntPtr.Zero;
                    while((label=FindWindowEx(box,label,"Static",null))!=IntPtr.Zero){
                        var line=new StringBuilder(3000);
                        GetWindowText(label,line,line.Capacity);
                        if(line.ToString().Contains("Demo · Codex")&&line.ToString().Contains(code))match=true;
                    }
                    if(!match)throw new InvalidOperationException("Local confirmation did not match");
                    await Click("#bay18 [data-a18=approve]");
                    await Click("#bay18 [data-a18=yes]");
                    await WaitFor("!q('#bay18 [data-a18=approve]')&&v('#bay18 [data-a18=revoke]')");
                    // Let the verified client dismiss the OS check sheet after approval.
                    for(int k=0;k<85&&FindWindowEx(IntPtr.Zero,IntPtr.Zero,"#32770","幻星湾 · Starlit Bay")!=IntPtr.Zero;k++)
                        await Task.Delay(125);
                    if(FindWindowEx(IntPtr.Zero,IntPtr.Zero,"#32770","幻星湾 · Starlit Bay")!=IntPtr.Zero)
                        throw new InvalidOperationException("Confirmation window remained open after approval");
                    for(int j=0;j<300&&!client.HasExited;j++)await Task.Delay(200);
                    if(!client.HasExited||client.ExitCode!=0||!(await output).Contains("verified"))
                        throw new InvalidOperationException("Automatic draft self-check failed");
                    await Click("#bay18 [data-a18=refresh]");
                    await Click("#bay18 .iv-report summary");
                    await WaitFor("v('#bay18 .iv-report dd.ac-active')&&document.querySelectorAll('#bay18 .iv-report dd').length===10");
                    await Snapshot("05-check");
                    Log("PASS real check dialog, approval, local CLI and device capability panel");
                } finally {
                    if(!client.HasExited)client.Kill();
                }
            }
        }
        private async Task InviteTour() {
            await Click("#bay18Open");
            await Click("#bay18 [data-a18=invite121]");
            await WaitFor("v('#acInvite121')&&!q('#acInvite121 [name=host]')&&!q('#acInvite121 [name=device]')&&has('MCP')");
            await Field("#acInvite121 [name=name]","Demo");
            await WaitFor("q('#acInvite121 [value=exchange]').checked&&q('#acInvite121 [value=collaboration]').checked&&!q('#acInvite121 [value=archive-room]').checked");
            await Snapshot("05-invite");
            await Click("#acInvite121 button[type=submit]");
            await WaitFor("v('#ivText')&&q('#ivText').value.includes('mcp121.py')&&q('#ivText').value.includes('--connect ')");
            await WaitFor("Object.values(JSON.parse(q('#ivJson').value).mcpServers)[0].args.includes('--stdio')");
            await Snapshot("05-mcp");
            if(File.Exists(Program.FileAt("invites.test")))await ConfirmLocalInvite();
            else await Click("#bay18 [data-a18=admin]");
            await WaitFor("v('#bay18 [data-a18=invite121]')");
            await Click("#bay18 [data-a18=close]");
            Log("PASS compact MCP invitation, optional archive, local command, temporary stdio configuration");
        }
        private async Task Tour(bool setup) {
            if(setup) {
                await WaitFor("v('#qsTryDemo')&&!q('#qsTryDemo').disabled&&!v('#qsInstall')",60);
                await Snapshot("01-start-zh");
                await Click("#qsSkip");
                await WaitFor("!v('#bayStart130')");
                probe.Reload();
                await Task.Delay(1100);
                await WaitFor("v('#desktopModules')&&!v('#bayStart130')");
                await Click("#desktopModules");
                await Click("#dmQuickStart");
                await Click("#qsLang-en");
                await WaitFor("v('#qsExample')&&!q('#qsExample').disabled&&!v('#qsInstall')");
                await WaitFor("Array.from(document.querySelectorAll('#bayStart130 .qs-list li'),e=>e.dataset.id).join(',')==='archive-room,exchange,collaboration,memory'");
                await Snapshot("02-start-en");
                Log("PASS first launch, skip, manual reopen and language selection");
                // All four modules start with a fresh desktop.
                await WaitFor("v('#qsExample')&&!q('#qsExample').disabled&&document.querySelectorAll('#bayStart130 [data-mode=enabled]').length===4",110);
                await Snapshot("03-modules");
                Log("PASS all four installed before interaction, no manual install needed");
                await Click("#qsExample");await Click("#qsCancel");
                await WaitFor("!v('#qsConsent')&&!q('#qsExample').disabled");
                await Click("#qsExample");await Click("#qsConfirm");
                await WaitFor("text('#qsExample')==='Added'&&v('#qsDesk')&&!q('#qsDesk').disabled&&has('North Shore map')",95);
                Log("PASS cancelled and confirmed sample workspace creation");
                await Click("#qsDesk");
            }
            await WaitFor("v('#sidebar')&&has('Find the fourth line')",35);
            await WaitFor("document.documentElement.lang==='en'&&!v('#bayStart130')&&['archive-room','exchange','collaboration','memory'].every(k=>window.BayI18n.has(k))");
            await WaitFor("document.documentElement.scrollWidth<=innerWidth+1");
            await Snapshot(setup?"04-desk-en":"05-reopen");
            if(setup) {
                await Click("#desktopModules");
                await Click("#dmQuickStart");
                await WaitFor("v('#qsExample')&&text('#qsExample')==='Added'&&!v('#qsInstall')");
                Log("PASS module manager reopens guide, example stays unique");
            } else {
                await InviteTour();
                await Click("#bayManualOpen");
                await Click("#bayHelp14Nav [data-section=mod-memory]");
                await WaitFor("q('#bayHelp14Page')?.dataset.section==='mod-memory'&&text('#bayHelp14Page').includes('Memory')");
                await Click("#bayHelp14Nav [data-section=mod-exchange]");
                await WaitFor("q('#bayHelp14Page')?.dataset.section==='mod-exchange'&&text('#bayHelp14Page').includes('Messaging')");
                await Snapshot("05a-module-guide");
                await Click("#bayHelp14Close");
                Log("PASS installed English module guide in the native desktop");
                await OpenMemberMemory();
                await ReadOriginal(true);
                await CorrectLegend();
                var root=new Uri(probe.Source).GetLeftPart(UriPartial.Authority);
                probe.Navigate(root+"/exchange");
                await WaitFor("v('#exHeading')&&has('North Shore map')&&document.documentElement.lang==='en'");
                await Click("#exRooms button[data-ex-room]");
                await WaitFor("v('#exInput')&&text('#exLog').includes('dashed gold line')");
                await Snapshot("07-messaging");
                await probe.ExecuteScriptAsync("(()=>{let i=document.querySelector('#exInput');i.value='Synthetic draft';i.dispatchEvent(new Event('input',{bubbles:true}))})()");
                await Click("#bayLanguage");
                await WaitFor("v('.bayLanguageWarning button')&&q('#exInput').value==='Synthetic draft'&&document.documentElement.lang==='en'");
                await Click(".bayLanguageWarning button");
                await probe.ExecuteScriptAsync("(()=>{let i=document.querySelector('#exInput');i.value='';i.dispatchEvent(new Event('input',{bubbles:true}))})()");
                Log("PASS draft protected when switching language, quoted reply matches archive");
                probe.Navigate(root+"/collaboration");
                await WaitFor("v('#teamFilter')&&has('North Shore map')&&document.documentElement.lang==='en'");
                await WaitFor("has('Submit the revised return route')&&has('Check the light at B03')&&has('Done')");
                await Snapshot("08-collaboration");
                probe.Navigate(root+"/");
                await WaitFor("v('#new')&&has('Find the fourth line')");
                await Click("#bayLanguage");
                await WaitFor("document.documentElement.lang==='zh-CN'&&v('#new')&&has('Find the fourth line')");
                await Snapshot("09-desk-zh");
                Log("PASS persistence, original conversation, messaging, project, unchanged user content");
                await RemoveArchive();
            }
        }
        partial void AfterOpen(DeskView win) {
            if(probe!=null || Program.Formal) { Stop(); return; }
            probe=win.Browser.CoreWebView2;
            probe.NavigationCompleted+=(s,e)=>{
                if(!e.IsSuccess) Log("FAIL navigation "+e.WebErrorStatus+" HTTP "+e.HttpStatusCode);
            };
            VerifyTour();
        }
        private async void VerifyTour() {
            try {
                if(File.Exists(Program.FileAt("invites.test"))) {
                    await WaitFor("v('#qsTryDemo')&&!q('#qsTryDemo').disabled&&!v('#qsInstall')",80);
                    if(File.ReadAllText(Program.FileAt("invites.test"))=="en"){
                        await Click("#qsLang-en");
                        await WaitFor("v('#qsTryDemo')&&text('#qsTryDemo')==='Try demo'&&!q('#qsTryDemo').disabled");
                    }
                    await Click("#qsSkip");
                    await WaitFor("v('#sidebar')&&!v('#bayStart130')");
                    await InviteTour();
                    Log("PASS invite");
                } else if(File.Exists(Program.FileAt("oneclick.test"))) {
                    await QuickDemo();
                    Log("PASS demo");
                } else {
                    bool setup=!File.Exists(Program.FileAt("restart.test"));
                    await Tour(setup);
                    Log(setup?"PASS setup":"PASS reopen");
                }
            }catch(Exception ex) {
                Log("FAIL "+ex.GetType().Name);
                Environment.ExitCode=1;
            }
            if(Environment.ExitCode!=0)try {await Snapshot("diagnostic");}catch(Exception){}
            Stop();
        }
    }
}
