# MPK Reborn - Diva presets on MIDI Program Change / Bank Select.
# Diva ignores folder links, so for every preset folder with .h2p files this makes a numbered
# folder in "MIDI Programs" (bank 1 = "01 ...", Bank Select MSB, CC0) filled with HARD LINKS to
# its presets: the same files under a second name, no copy and no extra disk space.
# Program 0-127 in a bank = the presets of that folder in alphabetical order (max 128).
# Run it again after installing new presets, then restart Live. It removes only what it made.
$diva = 'C:\VstPlugins\u-he\Diva.data\Presets\Diva'
$mp = Join-Path $diva 'MIDI Programs'
$made = Join-Path $mp '_mpk_reborn_folders.txt'   # the folders this script made (no extra files inside the banks)
if (-not (Test-Path -LiteralPath $diva)) { Write-Host "Diva presets not found in $diva"; exit 1 }
New-Item -ItemType Directory -Force -Path $mp | Out-Null

# remove what this script made last time (links of the first version, folders listed in $made)
Get-ChildItem -LiteralPath $mp -Directory -Force | ForEach-Object {
    if ($_.Attributes -band [IO.FileAttributes]::ReparsePoint) { [IO.Directory]::Delete($_.FullName) }
}
if (Test-Path -LiteralPath $made) {
    Get-Content -LiteralPath $made | Where-Object { $_ } | ForEach-Object {
        $d = Join-Path $mp $_
        if (Test-Path -LiteralPath $d) { Remove-Item -LiteralPath $d -Recurse -Force }
    }
}
Remove-Item -LiteralPath (Join-Path $mp 'Midi.Bank.Cache.txt') -Force -ErrorAction SilentlyContinue

$folders = Get-ChildItem -LiteralPath $diva -Directory -Recurse -Force |
    Where-Object { -not ($_.Attributes -band [IO.FileAttributes]::ReparsePoint) -and
                   -not $_.FullName.StartsWith($mp) -and
                   (Get-ChildItem -LiteralPath $_.FullName -Filter *.h2p -File -Force | Select-Object -First 1) } |
    Sort-Object FullName

$lines = @('Bank (MSB) = folder')
$madeNames = @()
$n = 0
foreach ($f in $folders) {
    $n++
    $name = $f.FullName.Substring($diva.Length + 1) -replace '\\', ' - '
    $bank = Join-Path $mp ('{0:D2} {1}' -f $n, $name)
    New-Item -ItemType Directory -Force -Path $bank | Out-Null
    $madeNames += Split-Path -Leaf $bank
    $presets = Get-ChildItem -LiteralPath $f.FullName -Filter *.h2p -File -Force | Sort-Object Name
    foreach ($p in ($presets | Select-Object -First 128)) {
        New-Item -ItemType HardLink -Path (Join-Path $bank $p.Name) -Target $p.FullName | Out-Null
    }
    $note = if ($presets.Count -gt 128) { ", only the first 128 reachable" } else { "" }
    $lines += "$n = $name ($($presets.Count) presets$note)"
}
$madeNames | Set-Content -LiteralPath $made -Encoding UTF8
$lines | Set-Content -LiteralPath (Join-Path $mp '_banks.txt') -Encoding UTF8
$lines | ForEach-Object { Write-Host $_ }
Write-Host ""
Write-Host "Done: $n banks. Restart Live so Diva reads them."
