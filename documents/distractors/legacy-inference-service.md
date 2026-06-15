# Legacy Inference Service (deprecated)

> Synthetic distractor document for retrieval evaluation.

## Overview

Legacy inference-api service replaced by inference-worker. Used HTTP autoscaling hooks.

## KEDA Scaling

Minimum replicas: 1. Maximum replicas: 8. Trigger: HTTP request rate.

## Queue Depth

Did not use Redis queue depth. Deprecated in 2024.
