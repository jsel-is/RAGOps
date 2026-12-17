# Inference Worker Service Documentation

## Overview

The **inference-worker** service processes ML inference requests from a Redis-backed job queue. It runs on Kubernetes and scales via KEDA based on queue depth.

## Architecture

```
API Gateway → Redis Queue → inference-worker (KEDA-scaled) → Model Server
                                    ↓
                              Prometheus metrics
```

## Components

| Component | Description |
|-----------|-------------|
| inference-worker | Deployment processing queue jobs |
| inference-queue | Redis list holding pending inference requests |
| model-server | Sidecar serving the ML model |
| keda-scaler | KEDA ScaledObject managing replica count |

## Queue-Based Processing

Workers poll the `inference_queue` Redis list. Each job contains a request ID and input payload. Processing time varies from 200ms to 2s depending on model batch size.

Normal operating queue depth: **10–30** messages.
Alert threshold: queue depth > 100 for 5 minutes.

## KEDA Scaling Configuration

The ScaledObject triggers on the smoothed `inference_queue_depth:avg5m` Prometheus metric (raw `inference_queue_depth` before remediation):

- **Minimum replicas:** 2 (ensures baseline capacity and HA)
- **Maximum replicas:** 20
- **Trigger threshold:** 8 messages per replica (after remediation; was 5)
- **Polling interval:** 30s
- **Scale-down stabilization:** 300s

## Prometheus Monitoring

Key metrics:

| Metric | Description |
|--------|-------------|
| `inference_queue_depth` | Current Redis queue length |
| `inference_queue_depth:avg5m` | 5-minute smoothed queue depth |
| `inference_processing_duration_seconds` | Per-request processing latency |
| `inference_worker_replicas` | Current Deployment replica count |

Alerts:

- `HighQueueDepth` — queue depth > 100 for 5m
- `InferenceWorkerOscillation` — > 10 scale events in 30m

## Deployment Manifest

`spec.replicas` only sets the initial size. The minimum is enforced by `minReplicaCount` in the ScaledObject, and the HPA that KEDA creates manages the replica count after that:

```yaml
spec:
  replicas: 2  # initial size only
```

## Operational Notes

- Cold starts add ~15s when new pods join during scale-up
- Model weights are loaded from a shared PVC on pod startup
- Scale events are logged by the KEDA operator and visible in `kubectl describe scaledobject`

## Dependencies

- Redis (queue)
- Prometheus (metrics)
- KEDA operator (autoscaling)
- Model artifact PVC
