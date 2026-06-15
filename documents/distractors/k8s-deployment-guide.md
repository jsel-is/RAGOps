# Generic Kubernetes Deployment Guide

> Synthetic distractor document for retrieval evaluation.

## Replica Count

Set `spec.replicas` in Deployment manifests. Autoscalers override static replica counts.

## Resource Requests

Always set CPU and memory requests for predictable scheduling.

## Multiple Controllers

Avoid multiple controllers targeting the same workload.
