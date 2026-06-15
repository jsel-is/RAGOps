# ECS Service Autoscaling Notes

> Synthetic distractor document for retrieval evaluation.

## Overview

Amazon ECS autoscaling uses target tracking on CPU for inference tasks.

## Scaling Policy

Scale out when CPU exceeds 70% for 2 minutes. This differs from Kubernetes KEDA queue-based scaling.

## Queue Depth

ECS does not use Redis queue depth metrics by default. Use CloudWatch custom metrics instead.
