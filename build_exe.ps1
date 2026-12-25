$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

python -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --console `
    --uac-admin `
    --name "bluestacks-rpm-wpm" `
    main.py

Write-Host "[+] Built: $PSScriptRoot\dist\bluestacks-rpm-wpm.exe"
