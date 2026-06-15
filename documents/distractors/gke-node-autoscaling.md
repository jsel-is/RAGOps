# GKE Autoscaling Incident

> Synthetic distractor document for retrieval evaluation.

## What Happened

GKE cluster autoscaler added nodes while application replicas oscillated between 2 and 20.

## Root Cause

Node autoscaling reacted to pending pods during rapid Deployment scale events.

## Remediation

Tuned cluster autoscaler thresholds. Application used CPU HPA, not KEDA.
