# 사진관리 바로 열기: 사진관리 폴더 안의 위치를 탐색기로 보여 주기만 함. 파일을 실행하지 않음.
param([string]$Link, [switch]$Test)
$ErrorActionPreference = 'Stop'
try {
  $root = ([IO.File]::ReadAllText((Join-Path $PSScriptRoot 'root.txt'))).Trim()
  if ($Link.Length -gt 3000 -or $Link -cnotmatch '^sagwan:([fd])([A-Za-z0-9_-]*)/?$') { exit 1 }
  $kind = $Matches[1]
  $b = $Matches[2].Replace('-', '+').Replace('_', '/')
  $b = $b.PadRight([int]([Math]::Ceiling($b.Length / 4) * 4), '=')
  $rel = (New-Object Text.UTF8Encoding($false, $true)).GetString([Convert]::FromBase64String($b))
  if ($rel -match '[":*?<>|\x00-\x1f]') { exit 1 }
  $sep = [IO.Path]::DirectorySeparatorChar
  $base = [IO.Path]::GetFullPath($root).TrimEnd($sep)
  $full = [IO.Path]::GetFullPath((Join-Path $base $rel.Replace('/', $sep))).TrimEnd($sep)
  if ($full -ne $base -and -not $full.StartsWith($base + $sep, [StringComparison]::OrdinalIgnoreCase)) { exit 1 }
  if ($kind -eq 'd' -and (Test-Path -LiteralPath $full -PathType Container)) { $a = '"' + $full + '"' }
  elseif ($kind -eq 'f' -and (Test-Path -LiteralPath $full -PathType Leaf)) { $a = '/select,"' + $full + '"' }
  else { exit 1 }
  if ($Test) { Write-Output $a } else { Start-Process -FilePath (Join-Path $env:WINDIR 'explorer.exe') -ArgumentList $a }
} catch { exit 1 }
