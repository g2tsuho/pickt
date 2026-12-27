# 사진관리 바로 열기 설치: 지금 로그인한 사용자에게만 등록함. 관리자 권한이 필요 없음.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$dir = Join-Path $env:LOCALAPPDATA 'SagwanOpen'
New-Item -ItemType Directory -Force -Path $dir | Out-Null
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'open.ps1') -Destination (Join-Path $dir 'open.ps1') -Force
[IO.File]::WriteAllText((Join-Path $dir 'root.txt'), $root, (New-Object Text.UTF8Encoding($false)))
$ps = Join-Path $env:WINDIR 'System32\WindowsPowerShell\v1.0\powershell.exe'
$cmd = '"' + $ps + '" -NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + (Join-Path $dir 'open.ps1') + '" "%1"'
$key = 'HKCU:\Software\Classes\sagwan'
New-Item -Path "$key\shell\open\command" -Force | Out-Null
Set-Item -Path $key -Value 'URL:사진관리 바로 열기'
New-ItemProperty -Path $key -Name 'URL Protocol' -Value '' -Force | Out-Null
Set-Item -Path "$key\shell\open\command" -Value $cmd
Write-Host ''
Write-Host '설치 완료. 열 수 있는 위치:'
Write-Host "  $root"
Write-Host '사진관리 폴더를 옮기면 다시 설치 필요.'
