$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent $PSScriptRoot
$spec=Get-Content -LiteralPath (Join-Path $PSScriptRoot 'runtime-windows.json') -Raw | ConvertFrom-Json
$toolsRoot=Join-Path $projectRoot 'build-tools'
$runtimeRoot=Join-Path $toolsRoot ("python-"+$spec.python)
$runtimePython=Join-Path $runtimeRoot 'python/python.exe'
if (!(Test-Path -LiteralPath $runtimePython)) {
    New-Item -ItemType Directory -Path $toolsRoot -Force | Out-Null
    $archive=Join-Path $toolsRoot ("python-"+$spec.python+'.tar.gz')
    if (!(Test-Path -LiteralPath $archive)) {
        $pending=$archive+'.download'
        Invoke-WebRequest -Uri $spec.url -OutFile $pending
        if ((Get-FileHash -LiteralPath $pending -Algorithm SHA256).Hash -ne $spec.sha256) {
            throw 'Python runtime checksum mismatch; the downloaded file was not executed.'
        }
        Move-Item -LiteralPath $pending -Destination $archive
    }
    if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $spec.sha256) {
        throw 'Python runtime checksum mismatch; the archive was not extracted.'
    }
    New-Item -ItemType Directory -Path $runtimeRoot -Force | Out-Null
    & tar -xzf $archive -C $runtimeRoot
    if ($LASTEXITCODE) { throw 'Could not extract the Python runtime' }
}
$actual=(& $runtimePython -I -c "import platform,struct; print(platform.python_version()+' '+str(struct.calcsize('P')*8))").Trim()
if ($LASTEXITCODE -or $actual -ne ($spec.python+' 64')) { throw 'Unexpected Python runtime version or architecture' }
Write-Output $runtimePython
