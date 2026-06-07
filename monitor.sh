#!/usr/bin/env bash
# monitor.sh - live GPU telemetry for the demo. Run on the Spark in a second terminal
# while Ask London answers, so "pushing the box" is visible (util, memory, power, temp).
exec watch -n 1 "nvidia-smi --query-gpu=utilization.gpu,memory.used,memory.total,power.draw,temperature.gpu \
  --format=csv,noheader,nounits | awk -F', ' '{printf \"GPU %3s%%   mem %6s / %6s MiB   power %5sW   temp %sC\n\", \$1,\$2,\$3,\$4,\$5}'"
