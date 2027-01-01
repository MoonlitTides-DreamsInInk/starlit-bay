param()
$ErrorActionPreference='Stop'
$Root=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
# Compile the existing desk mark at native Windows icon sizes, offline.
function Write-HuanXingWanIcon {
    param([string]$SvgPath,[string]$IconPath)
    Add-Type -AssemblyName WindowsBase
    Add-Type -AssemblyName PresentationCore
    [xml]$mark = [IO.File]::ReadAllText($SvgPath)
    if ($mark.svg.viewBox -ne '0 0 42 42' -or $mark.svg.path.Count -ne 4) { throw 'Unexpected brand asset' }
    $sizes = @(16,20,24,32,40,48,64,96,128,256)
    $images = [Collections.Generic.List[byte[]]]::new()
    foreach($size in $sizes) {
        $visual = [Windows.Media.DrawingVisual]::new()
        $context = $visual.RenderOpen()
        try {
            $context.PushTransform([Windows.Media.ScaleTransform]::new($size / 42.0,$size / 42.0))
            $context.PushTransform([Windows.Media.TranslateTransform]::new(0,2))
            foreach($shape in $mark.svg.path) {
                $brush = [Windows.Media.SolidColorBrush]::new([Windows.Media.ColorConverter]::ConvertFromString($shape.fill))
                $context.DrawGeometry($brush,$null,[Windows.Media.Geometry]::Parse($shape.d))
            }
            $context.Pop()
            $context.Pop()
        } finally { $context.Close() }
        $image = [Windows.Media.Imaging.RenderTargetBitmap]::new($size,$size,96,96,[Windows.Media.PixelFormats]::Pbgra32)
        $image.Render($visual)
        $encoder = [Windows.Media.Imaging.PngBitmapEncoder]::new()
        $encoder.Frames.Add([Windows.Media.Imaging.BitmapFrame]::Create($image))
        $buffer = [IO.MemoryStream]::new()
        try { $encoder.Save($buffer); $images.Add($buffer.ToArray()) } finally { $buffer.Dispose() }
    }
    $ico = [IO.BinaryWriter]::new([IO.File]::Open($IconPath,[IO.FileMode]::Create,[IO.FileAccess]::Write))
    try {
        $ico.Write([uint16]0); $ico.Write([uint16]1); $ico.Write([uint16]$sizes.Count)
        $offset = 6 + 16 * $sizes.Count
        for($index=0; $index -lt $sizes.Count; $index++) {
            $size = [byte]($sizes[$index] % 256)
            $ico.Write($size); $ico.Write($size); $ico.Write([uint16]0)
            $ico.Write([uint16]1); $ico.Write([uint16]32)
            $ico.Write([uint32]$images[$index].Length); $ico.Write([uint32]$offset)
            $offset += $images[$index].Length
        }
        foreach($bytes in $images){ $ico.Write([byte[]]$bytes) }
    } finally { $ico.Dispose() }
}

Push-Location -LiteralPath $Root
try {
    Write-HuanXingWanIcon (Join-Path $Root 'web\mark.svg') (Join-Path $Root 'native\bay.ico')
    $compiler=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
    $base=@('/nologo','/codepage:65001','/langversion:5','/target:winexe','/platform:x64','/optimize+',
        '/win32manifest:native\app.manifest','/win32icon:native\bay.ico','/r:System.dll',
        '/r:System.Core.dll','/r:System.Drawing.dll','/r:System.Windows.Forms.dll','/r:System.Web.Extensions.dll',
        '/r:lib\Microsoft.Web.WebView2.Core.dll','/r:lib\Microsoft.Web.WebView2.WinForms.dll')
    if(Test-Path -LiteralPath 'web\lake.png' -PathType Leaf){ $base+='/resource:web\lake.png,BayLake' }
    $files=@('native\Program.cs','native\Setup121.cs','native\DatePicker125.cs','native\HistoryPicker125.cs','native\LiveImport125.cs','native\Startup.cs','native\View.cs','native\Workbench.cs','native\Access13.cs','native\Backup203.cs','native\DeskStyle.cs','native\Language130.cs')
    $target='幻星湾.exe'
    & $compiler @base "/out:$target" @files
    if($LASTEXITCODE -ne 0){throw "C# build failed"}
    Copy-Item -LiteralPath 'native\app.config' -Destination "$target.config" -Force
    Get-Item -LiteralPath $target | Select-Object Name,Length
}finally{Pop-Location}
