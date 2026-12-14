$ErrorActionPreference='Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
function Checked { param([string]$Exe,[string[]]$Arguments)
 & $Exe @Arguments
 if ($LASTEXITCODE -ne 0) { throw "Fallo: $Exe $Arguments" }
}
Checked minikube @('start','-p','yk-demo','--driver=docker','--cpus=4','--memory=8192','--keep-context')
function kubectl { & minikube -p yk-demo kubectl -- @args }
Checked docker @('build','-t','yk-app:v1','./services')
Checked docker @('build','-t','yk-hadoop:3.4.2','-f','infra/Dockerfile','.')
Checked minikube @('-p','yk-demo','image','load','yk-app:v1')
Checked minikube @('-p','yk-demo','image','load','yk-hadoop:3.4.2')
Checked kubectl @('--context=yk-demo','apply','-f','k8s/00-base.yaml')
Checked kubectl @('--context=yk-demo','apply','-f','k8s/10-workloads.yaml')
foreach($name in @('namenode','datanode','resourcemanager','nodemanager','catalog','orders','analytics','gateway')) {
 Checked kubectl @('--context=yk-demo','-n','yk-demo','rollout','status',"deployment/$name",'--timeout=300s')
}
Write-Host 'En otra consola: kubectl --context=yk-demo -n yk-demo port-forward svc/gateway 18080:8080'
