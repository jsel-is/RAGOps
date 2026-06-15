# KEDA Autoscaling Runbook

## Overview

This runbook covers common KEDA (Kubernetes Event-driven Autoscaling) issues in production inference workloads.

## Replica Oscillation

### Symptoms

- Deployment replicas oscillate between minimum and maximum values (e.g., 2 and 20)
- HPA or ScaledObject events show frequent scale-up and scale-down cycles
- Queue depth or custom metrics spike briefly then return to baseline

### Root Causes

1. **Unstable metrics** — Noisy queue-depth or lag metrics cause the scaler to react to transient spikes
2. **Threshold too sensitive** — Activation threshold is set too low relative to normal traffic variance
3. **Short scale-down stabilization** — `scaleDown.stabilizationWindowSeconds` is too short, allowing rapid scale-down before load stabilizes
4. **Delayed Prometheus metrics** — Scrape interval or recording rule delay causes stale metric values
5. **Missing resource requests** — Pods without CPU/memory requests prevent accurate scheduling and can skew scaling decisions
6. **Multiple autoscalers** — Both HPA and KEDA ScaledObject controlling the same workload cause conflicting scale decisions

### Diagnostic Steps

1. Check ScaledObject status: `kubectl get scaledobject -n <namespace>`
2. Review KEDA operator logs for scaling events
3. Plot the trigger metric (queue depth, lag) over the oscillation window
4. Compare `activationThreshold` vs. normal metric baseline
5. Verify only one autoscaler targets the workload

### Remediation

- Increase `scaleDown.stabilizationWindowSeconds` (recommended: 300–600s for batch workloads)
- Raise activation threshold above normal traffic noise floor
- Apply metric smoothing (moving average recording rules in Prometheus)
- Ensure pod resource requests are set
- Remove duplicate HPA if KEDA ScaledObject is active

## Unstable Metrics

When Prometheus scrape intervals are long or recording rules introduce delay, KEDA may scale on outdated values. Increase scrape frequency or add smoothing:

```yaml
# Example: 5-minute moving average recording rule
- record: inference_queue_depth:avg5m
  expr: avg_over_time(inference_queue_depth[5m])
```

## Threshold Configuration

| Parameter | Typical Value | Notes |
|-----------|---------------|-------|
| `activationThreshold` | Above noise floor | Should exceed normal variance |
| `pollingInterval` | 30s | How often KEDA checks metrics |
| `cooldownPeriod` | 300s | Minimum time between scale events |
| `scaleDown.stabilizationWindowSeconds` | 300s | Prevents premature scale-down |

## Scale-Down Stabilization

The stabilization window collects scale recommendations over a period and applies the highest recommendation. A window that is too short causes replicas to drop before queued work is visible in metrics.

## Multiple Autoscalers

Never run HPA and KEDA ScaledObject on the same Deployment. KEDA can manage HPA internally via `scaleTargetRef`, but an external HPA creates race conditions.

## Missing Resource Requests

Pods without `resources.requests` may be scheduled unpredictably. Set requests matching expected utilization:

```yaml
resources:
  requests:
    cpu: "500m"
    memory: "1Gi"
  limits:
    cpu: "2"
    memory: "4Gi"
```
