# 사진관리 바로 열기 제거
$key = 'HKCU:\Software\Classes\sagwan'
if (Test-Path $key) { Remove-Item -Path $key -Recurse -Force }
$dir = Join-Path $env:LOCALAPPDATA 'SagwanOpen'
if (Test-Path -LiteralPath $dir) { Remove-Item -LiteralPath $dir -Recurse -Force }
Write-Host '바로 열기 제거 완료. 사진은 변경 없음.'
