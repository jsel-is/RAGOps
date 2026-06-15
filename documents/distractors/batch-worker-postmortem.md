# Batch Worker Postmortem: CPU Saturation

> Synthetic distractor document for retrieval evaluation.

## Incident Summary

| Service | batch-worker |
| Duration | 2 hours |

## Root Cause

CPU saturation caused HPA to scale replicas from 2 to 20. Not related to KEDA queue metrics.

## Remediation

Increased CPU limits and adjusted HPA target to 65%.
