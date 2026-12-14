# Tienda con microservicios Python, Apache YARN y Kubernetes

## Qué demuestra

Una API gateway comunica catálogo, pedidos e informes. Pedidos consulta precios al catálogo y conserva pedidos en SQLite. Informes toma una instantánea de pedidos, la escribe en HDFS y envía un MapReduce real con mapper y reducer Python mediante Hadoop Streaming. El resultado agrupa unidades e ingresos por producto. YARN asigna recursos al cálculo y Kubernetes administra los servicios si se utiliza Minikube.

Los cuatro servicios de infraestructura son demonios de Hadoop separados: NameNode, DataNode, ResourceManager y NodeManager. Se empaquetan como servicios de contenedores para el laboratorio, aunque no son microservicios de negocio. No se usa el gestor de paquetes JavaScript llamado yarn.

```mermaid
flowchart LR
  U[Usuario] --> G[Gateway]
  G --> C[Catalogo]
  G --> O[Pedidos / SQLite]
  O --> C
  G --> A[Informes Python]
  A --> N[NameNode / HDFS]
  N --- D[DataNode / archivos]
  A --> R[ResourceManager / YARN]
  R --- M[NodeManager / procesos MapReduce]
  M --> D
```

## Archivos

| Ruta | Función |
|---|---|
| `services/app.py` | Gateway, catálogo y pedidos, con ROLE distinto y procesos separados |
| `analytics/server.py` | API asíncrona que envía trabajos a YARN |
| `analytics/mapper.py`, `reducer.py` | Cálculo de unidades e ingresos |
| `infra/Dockerfile` | Hadoop 3.4.2, Java 11 y Python, con verificación SHA-512 |
| `infra/entrypoint.sh` | Arranque de un solo demonio por servicio |
| `infra/conf/*.xml` | Configuración real de HDFS, YARN, MapReduce y colas |
| `compose.yaml` | Despliegue completo de ocho servicios con Docker Compose |
| `k8s/00-base.yaml` | Namespace, ConfigMaps de direcciones y Hadoop, y tres volúmenes persistentes |
| `k8s/10-workloads.yaml` | Ocho Deployments y sus Services |
| `scripts/*.ps1` | Preparación y comprobación con PowerShell |

Los `.yaml` de despliegue usan sintaxis JSON, admitida por YAML y Kubernetes. Cada documento Kubernetes está separado por `---`. Se pueden editar normalmente. En Compose los XML van dentro de la imagen: reconstruir `yk-hadoop:3.4.2` y recrear los servicios afectados al modificarlos. En Kubernetes, el ConfigMap `hadoop-config` monta los cinco XML y tiene prioridad sobre los de la imagen. Después de editar `infra/conf`, ejecutar `scripts/sync-hadoop-config.ps1` para actualizar el ConfigMap y reiniciar los pods. Los montajes `subPath` no actualizan los archivos en pods existentes.

## Requisitos para Windows

Recomendación de este laboratorio: Windows 11 x64, 16 GB de RAM o más, 4 CPU lógicas, 25 GB libres e Internet para las imágenes y Hadoop. Para Kubernetes, Minikube recibe 8 GB. En equipos limitados ejecutar Compose y Minikube por separado. El primer build descarga aproximadamente 1 GB de Hadoop, además de las imágenes base, y puede tardar varios minutos.

1. Habilitar virtualización en BIOS/UEFI si no aparece habilitada en Administrador de tareas.
2. PowerShell administrador: `wsl --install`, reiniciar si corresponde y ejecutar `wsl --update`.
3. Instalar Docker Desktop con WSL 2 y contenedores Linux. Abrir Docker Desktop y esperar al motor.
4. Verificar `docker version`, `docker info --format '{{.OSType}}'` y `docker run --rm hello-world`.
5. Instalar herramientas si faltan:

```powershell
winget install --exact --id Kubernetes.minikube
winget install --exact --id Kubernetes.kubectl
# Abrir otra consola después de instalar para actualizar PATH.
minikube version
kubectl version --client
```

No es necesario habilitar el Kubernetes integrado de Docker Desktop. Todos los comandos siguientes se ejecutan desde la carpeta `proyecto-v2`. Los scripts requieren que la política local permita su ejecución. Si están bloqueados, copiar sus comandos por separado sin cambiar las políticas del equipo.

## Opción A: todos los servicios en Docker Compose

```powershell
.\scripts\start-compose.ps1
docker compose ps
docker compose logs --tail=40
.\scripts\check-demo.ps1
```

El script comprueba la API, crea dos pedidos, toma los totales actuales, envía el informe y espera SUCCEEDED. Compara los resultados reales con todos los pedidos existentes, por lo que puede repetirse sin limpiar datos. No crear pedidos desde otra consola durante esa comprobación.

Direcciones: API `http://localhost:18080`, ResourceManager `http://localhost:18088`, NameNode `http://localhost:19870`. Se publican solo en 127.0.0.1. Algunos enlaces internos de Hadoop contienen nombres de contenedor y no abren desde Windows: usar CLI o las páginas principales publicadas.

### Flujo manual con PowerShell

```powershell
Invoke-RestMethod http://localhost:18080/products
$pedido=@{product_id='tea';quantity=2}|ConvertTo-Json
Invoke-RestMethod http://localhost:18080/orders -Method Post `
  -ContentType 'application/json' -Body $pedido
Invoke-RestMethod http://localhost:18080/orders
$job=Invoke-RestMethod http://localhost:18080/reports -Method Post `
  -ContentType 'application/json' -Body '{}'
Invoke-RestMethod "http://localhost:18080/reports/$($job.id)"
# Repetir la consulta hasta SUCCEEDED o FAILED.
```

Con datos inicialmente vacíos, la prueba automática crea té 2 unidades por 700 céntimos y café 1 unidad por 500 céntimos. En nuevas ejecuciones los pedidos se acumulan. La API devuelve `quantity` y `revenue_cents`, sin decimales flotantes. El máximo de un pedido es 100 unidades. No hay moneda real ni pagos.

## Comprobación específica de Apache YARN

```powershell
docker compose exec analytics yarn node -list -all
docker compose exec analytics yarn queue -status default
docker compose exec analytics yarn application -list -appStates ALL
docker compose exec analytics hdfs dfsadmin -report
docker compose exec analytics hdfs dfs -ls -R /reports
$applicationId=Read-Host 'ID application_... del informe'
docker compose exec analytics yarn application -status $applicationId
docker compose exec analytics yarn logs -applicationId $applicationId
Invoke-RestMethod http://localhost:18088/ws/v1/cluster/metrics
```

Éxito: un nodo RUNNING, un DataNode vivo, nombre de aplicación `ventas-...`, estado FINISHED y Final-State SUCCEEDED. El `application_id` también aparece en la consulta del informe, junto con su salida HDFS. Los registros agregados pueden tardar en aparecer. Un contenedor Running o una API saludable por sí solos no prueban que MapReduce funcione: comprobar el resultado del informe y el estado de YARN.

No se incluye JobHistoryServer. El enlace de historial de una aplicación finalizada puede apuntar a un servicio no levantado. Para esta demostración usar `yarn application -status`, `yarn logs` y la salida HDFS del informe.

Cancelación opcional: enviar un informe y, mientras su aplicación esté RUNNING, ejecutar `docker compose exec analytics yarn application -kill $applicationId`. El informe pasará a FAILED y YARN mostrará KILLED. Puede terminar demasiado rápido para cancelarlo. No introducir el ID de otro trabajo.

## Opción B: todo el proyecto dentro de Kubernetes

```powershell
# Primero detener Compose para liberar memoria, conservando sus volúmenes.
docker compose stop
.\scripts\start-k8s.ps1
kubectl --context=yk-demo -n yk-demo get pods,svc,pvc
```

En una segunda consola, dejar el acceso abierto:

```powershell
kubectl --context=yk-demo -n yk-demo port-forward svc/gateway 18080:8080
```

En la primera consola ejecutar `.\scripts\check-demo.ps1`. Este mismo test verifica ahora el recorrido completo en Kubernetes. Para observar interfaces, abrir otras consolas:

```powershell
kubectl --context=yk-demo -n yk-demo port-forward svc/resourcemanager 18088:8088
kubectl --context=yk-demo -n yk-demo port-forward svc/namenode 19870:9870
```

El perfil y contexto `yk-demo` están aislados de los otros perfiles. `--keep-context` conserva el contexto seleccionado y todos los comandos nombran el del laboratorio. Si kubectl no es compatible con el API server, sustituir `kubectl --context=yk-demo` por `minikube -p yk-demo kubectl --`.

El script de preparación usa el cliente compatible proporcionado por Minikube. Para usarlo también en los ejemplos manuales de la misma consola, se puede definir `function kubectl { & minikube -p yk-demo kubectl -- @args }`. Esa función solo afecta la sesión PowerShell actual.

### Escalado y recuperación

```powershell
kubectl --context=yk-demo -n yk-demo scale deployment/catalog --replicas=3
kubectl --context=yk-demo -n yk-demo rollout status deployment/catalog
kubectl --context=yk-demo -n yk-demo get pods -l app=catalog -o wide
$victim=kubectl --context=yk-demo -n yk-demo get pods -l app=catalog `
  -o jsonpath='{.items[0].metadata.name}'
kubectl --context=yk-demo -n yk-demo delete pod $victim
kubectl --context=yk-demo -n yk-demo get pods -l app=catalog -w
# Ctrl+C después de observar tres réplicas listas.
```

Guardar nombres antes y después: el ReplicaSet crea un reemplazo con otro nombre. Port-forward puede terminar cuando desaparece el pod elegido; relanzarlo si ocurre. Port-forward conecta a una instancia y no demuestra reparto entre todos los pods.

### Actualización y fallo controlado

```powershell
docker build -t yk-app:v2 --build-arg APP_VERSION=v2 ./services
minikube -p yk-demo image load yk-app:v2
kubectl --context=yk-demo -n yk-demo set image deployment/catalog catalog=yk-app:v2
kubectl --context=yk-demo -n yk-demo rollout status deployment/catalog
kubectl --context=yk-demo -n yk-demo exec deploy/catalog -- python -c `
  "import os; print(os.environ.get('APP_VERSION'))"
kubectl --context=yk-demo -n yk-demo set image deployment/catalog catalog=yk-app:no-existe
kubectl --context=yk-demo -n yk-demo rollout status deployment/catalog --timeout=45s
# El timeout es esperado. Examinar get pods y describe del pod nuevo.
kubectl --context=yk-demo -n yk-demo get events --sort-by=.metadata.creationTimestamp
kubectl --context=yk-demo -n yk-demo rollout undo deployment/catalog
kubectl --context=yk-demo -n yk-demo rollout status deployment/catalog
```

El rollback vuelve a v2, la revisión anterior al fallo. Aplicar de nuevo los manifiestos restaura v1 y dos réplicas de catálogo. Los servicios con estado usan una réplica y estrategia Recreate para no ejecutar escritores simultáneos sobre los volúmenes. No escalar pedidos ni los demonios Hadoop con estos manifiestos.

### Consultas YARN desde Kubernetes

```powershell
kubectl --context=yk-demo -n yk-demo exec deploy/analytics -- yarn node -list
kubectl --context=yk-demo -n yk-demo exec deploy/analytics -- yarn application -list -appStates ALL
kubectl --context=yk-demo -n yk-demo exec deploy/analytics -- yarn queue -status default
kubectl --context=yk-demo -n yk-demo logs deploy/analytics --tail=30
kubectl --context=yk-demo -n yk-demo describe pod
```

Los Services de Hadoop son headless: sus nombres resuelven al pod directamente. Esto permite los puertos dinámicos de los procesos ApplicationMaster y el intercambio interno. No hay balanceo entre varios NodeManagers en este diseño.

El DataNode incluye un initContainer sin privilegios que crea un subdirectorio propio dentro del volumen. Ese directorio se monta con `subPath` para que Hadoop pueda ajustar sus permisos sin intentar modificar la raíz del volumen, que pertenece al provisionador.

Se desactiva `dfs.namenode.datanode.registration.ip-hostname-check` porque esta red privada de pods no garantiza nombres DNS inversos para sus IP. La decisión simplifica el laboratorio y no sustituye un diseño de red y autenticación para producción.

## Problemas y límites conocidos del diseño

- Laboratorio de un nodo Minikube y un NodeManager YARN, sin alta disponibilidad, TLS ni Kerberos. No publicar en una red compartida ni usar datos reales.
- SQLite sirve para demostrar persistencia con una réplica. Una aplicación de producción necesita diseñar su base de datos, migraciones y copias de seguridad.
- Catálogo en código y pedidos sin autenticación, pagos, stock, idempotencia ni reintentos de POST. Repetir un POST crea otro pedido.
- Informes usa un hilo y un máximo de un cálculo simultáneo. Su registro de trabajos y metadatos está en memoria: reiniciar analytics pierde las consultas HTTP anteriores, aunque la salida permanezca en HDFS. El timeout del cliente no garantiza cancelar la aplicación YARN.
- YARN tiene 2048 MB y 2 vcores asignados al único NodeManager. Las comprobaciones pmem/vmem están desactivadas para simplificar el entorno. Docker/Kubernetes limitan el proceso completo. No es una configuración de aislamiento productivo.
- Las sondas de Hadoop en Kubernetes verifican puertos, no consistencia completa. `/ready` de analytics comprueba un nodo YARN RUNNING y acceso a HDFS. El test de informe verifica la integración.
- Los volúmenes de Minikube son almacenamiento local del perfil. Borrar el perfil pierde sus datos. No equivalen a almacenamiento replicado.

## Diagnóstico

Compose: `docker compose ps`, `docker compose logs --tail=80 nombre`, `docker compose exec analytics yarn node -list -all`.

Kubernetes: `get pods`, `describe pod NOMBRE`, `logs NOMBRE --previous`, `get pvc`, todos con `--context=yk-demo -n yk-demo`. Pending suele requerir revisar recursos o PVC. ImagePullBackOff requiere etiqueta correcta y `minikube image load`. Si analytics devuelve 503, revisar HDFS y el registro de NodeManager. Si un trabajo queda ACCEPTED, revisar cola y capacidad del AM.

## Pruebas de desarrollo

Con Python 3 instalado, ejecutar `python tests/test_services.py`. No requiere paquetes adicionales. Comprueba los precios del catálogo, escritura/lectura de pedidos, entradas inválidas, errores de dependencias y el cálculo mapper/reducer. Estas cinco pruebas locales complementan `scripts/check-demo.ps1`, que verifica el recorrido real de contenedores, HDFS y YARN.

## Cierre

`docker compose stop` conserva contenedores y datos. `docker compose down` elimina contenedores y conserva volúmenes. **`docker compose down -v` elimina también los pedidos y HDFS**, ejecutar solo si se desea reiniciar el laboratorio vacío.

`minikube -p yk-demo stop` conserva el perfil. **`minikube delete -p yk-demo` elimina el clúster y sus volúmenes locales**. No usar comandos globales de limpieza de Docker o de otros perfiles.

## Guion de exposición y evidencias

1. Dos minutos: mostrar componentes y diferenciar servicios HTTP de demonios Hadoop.
2. Tres minutos: catálogo, creación de pedidos y persistencia.
3. Cuatro minutos: enviar informe, observar el ApplicationMaster en ResourceManager y comparar totales.
4. Cuatro minutos: escalar catálogo, reemplazar un pod y consultar eventos.
5. Tres minutos: imagen errónea y rollback.
6. Mostrar los XML y manifiestos de la presentación y relacionarlos con el resultado observado.

Capturas: ocho servicios saludables, pedidos, resultado `evidence/ultimo-informe.json`, YARN SUCCEEDED, pods antes/después, error de imagen y recuperación. Revisar `VALIDACION.txt` para distinguir pruebas ejecutadas y pendientes.

## Referencias oficiales

- https://hadoop.apache.org/docs/r3.4.2/hadoop-yarn/hadoop-yarn-site/YARN.html
- https://hadoop.apache.org/docs/r3.4.2/hadoop-streaming/HadoopStreaming.html
- https://hadoop.apache.org/docs/r3.4.2/hadoop-yarn/hadoop-yarn-site/CapacityScheduler.html
- https://kubernetes.io/docs/concepts/overview/components/
- https://kubernetes.io/docs/concepts/workloads/controllers/deployment/
- https://kubernetes.io/docs/concepts/services-networking/service/
- https://minikube.sigs.k8s.io/docs/start/
- https://docs.docker.com/desktop/setup/install/windows-install/
