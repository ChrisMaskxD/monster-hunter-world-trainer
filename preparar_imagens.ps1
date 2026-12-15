# Prepara as imagens da janela a partir da arte que a Steam ja guarda no PC
# (appcache\librarycache). Nada e baixado. O trainer roda este script sozinho
# na primeira vez; rode de novo se a pasta "imagens" sumir.
param(
    [string]$Saida = (Join-Path $PSScriptRoot "imagens"),
    [string]$Steam = ""
)
Add-Type -AssemblyName System.Drawing
$ErrorActionPreference = "Stop"
if (-not $Steam) { $Steam = (Get-ItemProperty "HKCU:\Software\Valve\Steam" -ErrorAction SilentlyContinue).SteamPath }
if (-not $Steam) { $Steam = "C:\Program Files (x86)\Steam" }
$cache = Join-Path $Steam "appcache\librarycache"

function Find-Art($name) {
    # Steam nova: librarycache\582010\nome ; antiga: librarycache\582010_nome
    foreach ($path in (Join-Path $cache "582010\$name"), (Join-Path $cache "582010_$name")) {
        if (Test-Path $path) { return $path }
    }
    throw "Nao achei $name no cache da Steam. Abra o jogo na Biblioteca da Steam uma vez."
}
$out = $Saida
New-Item -ItemType Directory -Force $out | Out-Null

function New-Canvas($w, $h) {
    $bmp = New-Object Drawing.Bitmap $w, $h, ([Drawing.Imaging.PixelFormat]::Format32bppArgb)
    $g = [Drawing.Graphics]::FromImage($bmp)
    $g.InterpolationMode = [Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $g.SmoothingMode = [Drawing.Drawing2D.SmoothingMode]::HighQuality
    $g.PixelOffsetMode = [Drawing.Drawing2D.PixelOffsetMode]::HighQuality
    return $bmp, $g
}

# Banner: faixa do library_hero com o Rathalos e os cacadores, escurecida a esquerda
# (onde fica a logo) e com a parte de baixo se misturando a cor do tema.
$hero = [Drawing.Image]::FromFile((Find-Art "library_hero.jpg"))
$W, $H = 1920, 230
$scale = $W / $hero.Width                       # 1920 -> mesma largura
$cropTop = 40
foreach ($theme in @(@("dark", "#0d0b09"), @("light", "#d8c9a8"))) {
    $bmp, $g = New-Canvas $W $H
    $srcRect = New-Object Drawing.RectangleF 0, ($cropTop / $scale), $hero.Width, ($H / $scale)
    $g.DrawImage($hero, (New-Object Drawing.RectangleF 0, 0, $W, $H), $srcRect, [Drawing.GraphicsUnit]::Pixel)
    $bg = [Drawing.ColorTranslator]::FromHtml($theme[1])
    $shade = [Drawing.Color]::FromArgb(255, 8, 6, 5)
    # escurece o lado esquerdo (legibilidade da logo)
    $left = New-Object Drawing.Drawing2D.LinearGradientBrush (New-Object Drawing.Rectangle 0, 0, 900, $H),
        ([Drawing.Color]::FromArgb(215, $shade)), ([Drawing.Color]::FromArgb(0, $shade)), 0.0
    $g.FillRectangle($left, 0, 0, 900, $H)
    # leve escurecida geral
    $g.FillRectangle((New-Object Drawing.SolidBrush ([Drawing.Color]::FromArgb(60, $shade))), 0, 0, $W, $H)
    # base se mistura com a cor do tema
    $fadeH = 60
    $bottom = New-Object Drawing.Drawing2D.LinearGradientBrush (New-Object Drawing.Rectangle 0, ($H - $fadeH - 1), $W, ($fadeH + 1)),
        ([Drawing.Color]::FromArgb(0, $bg)), ([Drawing.Color]::FromArgb(255, $bg)), 90.0
    $g.FillRectangle($bottom, 0, $H - $fadeH, $W, $fadeH)
    $g.Dispose()
    $bmp.Save((Join-Path $out ("banner_" + $theme[0] + ".png")), [Drawing.Imaging.ImageFormat]::Png)
    $bmp.Dispose()
}
$hero.Dispose()

# Logo com fundo transparente, menor
$logo = [Drawing.Image]::FromFile((Find-Art "logo.png"))
$lh = 132; $lw = [int]($logo.Width * $lh / $logo.Height)
$bmp, $g = New-Canvas $lw $lh
$g.DrawImage($logo, 0, 0, $lw, $lh)
$g.Dispose()
$bmp.Save((Join-Path $out "logo.png"), [Drawing.Imaging.ImageFormat]::Png)
$bmp.Dispose()

# Icone da janela: topo do brasao da logo (com o olho verde)
foreach ($size in 32, 64) {
    $bmp, $g = New-Canvas $size $size
    $crest = New-Object Drawing.RectangleF 252, 14, 136, 136
    $g.DrawImage($logo, (New-Object Drawing.RectangleF 0, 0, $size, $size), $crest, [Drawing.GraphicsUnit]::Pixel)
    $g.Dispose()
    $bmp.Save((Join-Path $out ("icone$size.png")), [Drawing.Imaging.ImageFormat]::Png)
    $bmp.Dispose()
}
$logo.Dispose()
Get-ChildItem $out | ForEach-Object { "{0}  {1} bytes" -f $_.Name, $_.Length }
