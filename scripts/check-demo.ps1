param([string]$BaseUrl='http://localhost:18080')
$ErrorActionPreference='Stop'
Invoke-RestMethod "$BaseUrl/health"
$products=Invoke-RestMethod "$BaseUrl/products"
if ($products.Count -ne 2) { throw 'Catalogo inesperado' }
$before=@(Invoke-RestMethod "$BaseUrl/orders")
foreach($order in @(@{product_id='tea';quantity=2},@{product_id='coffee';quantity=1})) {
 Invoke-RestMethod "$BaseUrl/orders" -Method Post -ContentType 'application/json' -Body ($order|ConvertTo-Json) | Out-Host
}
$snapshot=Invoke-RestMethod "$BaseUrl/orders"
$expected=@{}
foreach($order in $snapshot) {
 if (-not $expected.ContainsKey($order.product_id)) { $expected[$order.product_id]=@{quantity=0;revenue_cents=0} }
 $expected[$order.product_id].quantity += $order.quantity
 $expected[$order.product_id].revenue_cents += $order.quantity * $order.unit_price_cents
}
$job=Invoke-RestMethod "$BaseUrl/reports" -Method Post -ContentType 'application/json' -Body '{}'
$deadline=(Get-Date).AddSeconds(360)
do {
 Start-Sleep -Seconds 3
 $result=Invoke-RestMethod "$BaseUrl/reports/$($job.id)"
 Write-Host "$($result.status) $($result.application_id)"
 if ($result.status -eq 'FAILED') { throw ($result|ConvertTo-Json -Depth 6) }
 if ((Get-Date) -gt $deadline) { throw 'Tiempo agotado' }
} until ($result.status -eq 'SUCCEEDED')
if (@($result.result).Count -ne $expected.Count) { throw 'Faltan productos en el informe' }
foreach($row in $result.result) {
 if ($row.quantity -ne $expected[$row.product_id].quantity -or $row.revenue_cents -ne $expected[$row.product_id].revenue_cents) { throw 'El informe no coincide con los pedidos' }
}
New-Item -ItemType Directory -Force evidence | Out-Null
$result|ConvertTo-Json -Depth 8|Set-Content evidence/ultimo-informe.json -Encoding utf8
Write-Host 'CORRECTO: informe YARN coincide con los pedidos. Evidencia guardada.'
