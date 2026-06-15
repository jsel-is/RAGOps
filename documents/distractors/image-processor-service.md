# Image Processing Inference Service

> Synthetic distractor document for retrieval evaluation.

## Overview

The image-processor service handles resize jobs from an SQS queue. Uses KEDA on AWS, not Redis.

## KEDA Scaling

Minimum replicas: 1. Maximum replicas: 10. Trigger: SQS queue length.

## Queue Depth

Normal queue depth: 5–15 messages. Different from inference-worker Redis queue.
