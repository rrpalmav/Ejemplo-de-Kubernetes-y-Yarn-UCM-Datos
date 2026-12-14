$ErrorActionPreference='Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
docker compose up -d --build --wait --wait-timeout 360
if ($LASTEXITCODE -ne 0) { throw 'Revisar docker compose logs y memoria disponible' }
Write-Host 'API http://localhost:18080 - YARN http://localhost:18088 - HDFS http://localhost:19870'
