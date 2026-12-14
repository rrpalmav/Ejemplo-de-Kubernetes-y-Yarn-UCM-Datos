$ErrorActionPreference='Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$config = & minikube -p yk-demo kubectl -- -n yk-demo create configmap hadoop-config --from-file=infra/conf --dry-run=client -o yaml
if($LASTEXITCODE -ne 0){throw 'No se pudo generar el ConfigMap'}
$config | & minikube -p yk-demo kubectl -- apply -f -
if($LASTEXITCODE -ne 0){throw 'No se pudo guardar el ConfigMap'}
foreach($name in @('namenode','datanode','resourcemanager','nodemanager','analytics')) {
 & minikube -p yk-demo kubectl -- -n yk-demo rollout restart "deployment/$name"
 if($LASTEXITCODE -ne 0){throw "No se pudo reiniciar $name"}
}
Write-Host 'Esperar a que HDFS y YARN se registren y ejecutar check-demo.ps1. No ejecutar durante un informe activo.'
