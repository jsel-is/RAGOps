# CPU-Based HPA Runbook

> Synthetic distractor document for retrieval evaluation.

## Overview

Horizontal Pod Autoscaler on CPU utilization for generic workloads.

## Replica Oscillation

CPU-based HPA may oscillate when requests are not set. Increase stabilization window on the HPA object.

## Threshold Configuration

Target CPU utilization: 80%. Not applicable to queue-depth KEDA triggers.
