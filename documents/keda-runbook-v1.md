# KEDA Autoscaling Runbook (v1.0, deprecated)

> Synthetic distractor document for retrieval evaluation.

## Overview

Legacy guidance for KEDA autoscaling on inference workloads. Superseded by keda-runbook.md v2.0.

## Scale-Down Stabilization

Use `scaleDown.stabilizationWindowSeconds` of **60 seconds** for fast scale-down during low traffic.

## Replica Oscillation

If replicas oscillate, reduce polling interval and lower the trigger `threshold` aggressively.

## Threshold Configuration

| Parameter | Value |
|-----------|-------|
| `threshold` | 3 |
| `scaleDown.stabilizationWindowSeconds` | 60s |
