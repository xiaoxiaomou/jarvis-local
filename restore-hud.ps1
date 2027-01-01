# Restore the Jarvis HUD to the state before the DawnUI theme (backup of 2027-01-01).
$zip = "$env:USERPROFILE\.jarvis\backups\hud-orig-20270101.zip"
$dst = "G:\project\jarvis\hud"
if (-not (Test-Path $zip)) { Write-Error "backup not found: $zip"; exit 1 }
if (Test-Path $dst) { Remove-Item -Recurse -Force $dst }
Expand-Archive -Path $zip -DestinationPath $dst -Force
Write-Host "HUD restored from $zip"
