# Postmortem: Inference Worker Replica Oscillation

## Incident Summary

| Field | Value |
|-------|-------|
| Date | 2025-03-14 |
| Service | inference-worker |
| Environment | production |
| Duration | 4 hours |
| Severity | P2 |

## What Happened

The `inference-worker` Deployment in the `ml-serving` namespace oscillated between **2 and 20 replicas** for approximately four hours during peak inference traffic. Autoscaling events fired every 2–3 minutes, causing pod churn, increased cold-start latency, and elevated error rates on the inference API.

## Timeline

- **14:00** — Bursts begin pushing the raw queue depth metric above 100 messages
- **14:15** — Replicas scale from 2 to 20 within 10 minutes (100 messages at 5 per replica)
- **14:30** — Queue appears empty; scale-down begins
- **14:45** — Replicas drop to 2; queue depth spikes again within 60 seconds
- **15:00–18:00** — Oscillation pattern repeats every 15–20 minutes

## Root Cause

Two configuration issues combined to cause oscillation:

1. **Unstable queue-depth metric** — The `inference_queue_depth` Prometheus metric was raw (no smoothing). The trigger `threshold` was 5 messages per replica, so brief bursts above 100 messages requested the maximum of 20 replicas, even though sustained queue depth rarely exceeded 30 (6 replicas).

2. **Short scale-down stabilization period** — `scaleDown.stabilizationWindowSeconds` was set to **60 seconds**. Scale-down recommendations were applied almost immediately after the queue appeared empty, but delayed metric reporting meant work was still arriving.

## Contributing Factors

- Prometheus scrape interval of 30s introduced additional metric lag
- Minimum replica count of 2 was correct but insufficient stabilization prevented holding capacity during metric delay windows
- No moving-average recording rule existed for queue depth

## Remediation Applied

1. Created Prometheus recording rule `inference_queue_depth:avg5m` for smoothed queue depth
2. Updated ScaledObject to use smoothed metric as trigger
3. Increased `scaleDown.stabilizationWindowSeconds` from 60s to **300s**
4. Raised the trigger `threshold` from 5 to 8 messages per replica based on baseline analysis

## Lessons Learned

- Always smooth bursty custom metrics before using them as KEDA triggers
- Scale-down stabilization should account for metric collection delay plus processing latency
- Monitor ScaledObject event frequency as an early warning for oscillation

## Evidence

- KEDA ScaledObject events showed 47 scale actions in 4 hours
- Grafana dashboard confirmed metric spikes correlated with scale-up events
- After remediation, replica count stabilized between 4–8 during similar traffic
