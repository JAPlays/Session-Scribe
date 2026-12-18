<#
.SYNOPSIS
  Packages the Session Scribe Chrome extension (browser-extension\) as its own download:
  dist\Session-Scribe-extension-<version>.zip. It isn't part of the app's installer.
  To install it: unzip, then in Chrome open chrome://extensions, turn on Developer mode,
  click Load unpacked and choose the unzipped folder.
#>
$ErrorActionPreference = 'Stop'
$Repo = Split-Path -Parent $PSScriptRoot
$Src = Join-Path $Repo 'browser-extension'
$Version = (Get-Content (Join-Path $Src 'manifest.json') -Raw | ConvertFrom-Json).version
$Dist = Join-Path $Repo 'dist'
New-Item -ItemType Directory -Force $Dist | Out-Null
$Zip = Join-Path $Dist "Session-Scribe-extension-$Version.zip"
if (Test-Path $Zip) { Remove-Item $Zip -Force }
$Files = 'manifest.json', 'parts.js', 'background.js', 'content.js', 'popup.html', 'popup.js', 'README.txt' |
    ForEach-Object { Join-Path $Src $_ }
Compress-Archive -Path $Files -DestinationPath $Zip
Write-Host "Built $Zip"
