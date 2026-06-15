# Redis Queue Monitoring

> Synthetic distractor document for retrieval evaluation.

## Overview

Monitor Redis list length for job queues using custom exporters.

## Metrics

`redis_list_length` tracks pending jobs. Smooth metrics before using as scaling triggers.

## Alerts

Alert when list length exceeds 500 for 10 minutes.
