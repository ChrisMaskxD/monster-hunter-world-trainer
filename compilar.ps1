# Gera dist\MHW-Trainer.exe (um arquivo so, sem precisar de Python).
# Uso: powershell -ExecutionPolicy Bypass -File .\compilar.ps1 [-Versao 1.0.0]
# O PyInstaller e instalado num ambiente separado (.build\venv); nada muda no Python do PC.
param([string]$Versao = "1.0.0")
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
Add-Type -AssemblyName System.Drawing
$build = Join-Path $PSScriptRoot ".build"
New-Item -ItemType Directory -Force $build, "recursos" | Out-Null

# ---------------------------------------------------------------- icone proprio
# Joia dourada em fundo escuro (desenho do projeto; nada da arte do jogo).
function New-Gem([int]$s) {
    $bmp = New-Object Drawing.Bitmap $s, $s, ([Drawing.Imaging.PixelFormat]::Format32bppArgb)
    $g = [Drawing.Graphics]::FromImage($bmp)
    $g.SmoothingMode = [Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $r = $s * 0.2; $m = $s * 0.04; $w = $s - 2 * $m
    $path = New-Object Drawing.Drawing2D.GraphicsPath
    $path.AddArc($m, $m, $r, $r, 180, 90); $path.AddArc($m + $w - $r, $m, $r, $r, 270, 90)
    $path.AddArc($m + $w - $r, $m + $w - $r, $r, $r, 0, 90); $path.AddArc($m, $m + $w - $r, $r, $r, 90, 90)
    $path.CloseFigure()
    $g.FillPath((New-Object Drawing.SolidBrush ([Drawing.ColorTranslator]::FromHtml("#16120e"))), $path)
    $gold = [Drawing.ColorTranslator]::FromHtml("#c39a5c")
    $g.DrawPath((New-Object Drawing.Pen $gold, ([Math]::Max(1, $s / 32))), $path)
    $c = $s / 2
    function Diamond($rad) { [Drawing.PointF[]]@((New-Object Drawing.PointF $c, ($c - $rad)), (New-Object Drawing.PointF ($c + $rad), $c), (New-Object Drawing.PointF $c, ($c + $rad)), (New-Object Drawing.PointF ($c - $rad), $c)) }
    $g.DrawPolygon((New-Object Drawing.Pen $gold, ([Math]::Max(1, $s / 18))), (Diamond ($s * 0.33)))
    $g.FillPolygon((New-Object Drawing.SolidBrush ([Drawing.ColorTranslator]::FromHtml("#eba43c"))), (Diamond ($s * 0.19)))
    $g.FillPolygon((New-Object Drawing.SolidBrush ([Drawing.Color]::FromArgb(110, 255, 240, 200))),
        [Drawing.PointF[]]@((New-Object Drawing.PointF $c, ($c - $s * 0.19)), (New-Object Drawing.PointF ($c + $s * 0.19), $c), (New-Object Drawing.PointF $c, $c)))
    $g.Dispose()
    return $bmp
}
$sizes = 256, 64, 48, 32, 16
$pngs = New-Object 'System.Collections.Generic.List[byte[]]'
foreach ($s in $sizes) {
    $bmp = New-Gem $s
    $ms = New-Object IO.MemoryStream
    $bmp.Save($ms, [Drawing.Imaging.ImageFormat]::Png)
    $pngs.Add($ms.ToArray())
    if ($s -eq 64) { $bmp.Save((Join-Path $PSScriptRoot "recursos\icone.png"), [Drawing.Imaging.ImageFormat]::Png) }
    $bmp.Dispose()
}
$ico = New-Object IO.MemoryStream; $w = New-Object IO.BinaryWriter $ico
$w.Write([UInt16]0); $w.Write([UInt16]1); $w.Write([UInt16]$sizes.Count)
$offset = 6 + 16 * $sizes.Count
for ($i = 0; $i -lt $sizes.Count; $i++) {
    $w.Write([byte]($sizes[$i] % 256)); $w.Write([byte]($sizes[$i] % 256)); $w.Write([byte]0); $w.Write([byte]0)
    $w.Write([UInt16]1); $w.Write([UInt16]32); $w.Write([UInt32]$pngs[$i].Length); $w.Write([UInt32]$offset)
    $offset += $pngs[$i].Length
}
foreach ($p in $pngs) { $w.Write($p) }
[IO.File]::WriteAllBytes((Join-Path $PSScriptRoot "recursos\icone.ico"), $ico.ToArray())

# ---------------------------------------------------------------- PyInstaller
$py = Join-Path $build "venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    $base = (Get-Command py -ErrorAction SilentlyContinue).Source
    if ($base) { & $base -3 -m venv (Join-Path $build "venv") } else { & python -m venv (Join-Path $build "venv") }
    & $py -m pip install --disable-pip-version-check -q pyinstaller
}

$n = ($Versao.Split(".") + "0", "0", "0")[0..3] -join ", "
@"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($n), prodvers=($n)),
  kids=[StringFileInfo([StringTable('041604B0', [
    StringStruct('CompanyName', 'ChrisMaskxD'),
    StringStruct('FileDescription', 'MHW Trainer (offline)'),
    StringStruct('FileVersion', '$Versao'),
    StringStruct('InternalName', 'MHW-Trainer'),
    StringStruct('OriginalFilename', 'MHW-Trainer.exe'),
    StringStruct('ProductName', 'MHW Trainer'),
    StringStruct('ProductVersion', '$Versao'),
    StringStruct('LegalCopyright', 'MIT - github.com/ChrisMaskxD/monster-hunter-world-trainer')])]),
    VarFileInfo([VarStruct('Translation', [1046, 1200])])]
)
"@ | Set-Content -Encoding UTF8 (Join-Path $build "versao.txt")

$here = $PSScriptRoot
& $py -m PyInstaller --noconfirm --clean --onefile --windowed --name "MHW-Trainer" `
    --icon "$here\recursos\icone.ico" --version-file "$build\versao.txt" `
    --add-data "$here\preparar_imagens.ps1;." --add-data "$here\recursos\icone.png;recursos" `
    --distpath "$here\dist" --workpath "$build\work" --specpath $build "$here\gui.py"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller falhou" }

$exe = Join-Path $here "dist\MHW-Trainer.exe"
"{0}  {1:N1} MB" -f $exe, ((Get-Item $exe).Length / 1MB)
"SHA-256: " + (Get-FileHash $exe -Algorithm SHA256).Hash
