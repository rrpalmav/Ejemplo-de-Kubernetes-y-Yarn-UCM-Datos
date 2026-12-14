#!/usr/bin/env bash
set -euo pipefail
export HADOOP_HEAPSIZE=256
case "${ROLE:-}" in
  namenode)
    if [ ! -f /data/nn/current/VERSION ]; then hdfs namenode -format -nonInteractive; fi
    exec hdfs namenode ;;
  datanode) exec hdfs datanode ;;
  resourcemanager) exec yarn resourcemanager ;;
  nodemanager) exec yarn nodemanager ;;
  analytics) exec python3 /app/server.py ;;
  *) echo 'ROLE invalido' >&2; exit 2 ;;
esac
