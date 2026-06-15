# ML Training Worker Service

> Synthetic distractor document for retrieval evaluation.

## Overview

training-worker processes GPU training jobs from a PostgreSQL job table.

## Scaling

Scaled manually by operators. No KEDA ScaledObject configured.

## Queue Depth

Not applicable — batch scheduling uses cron triggers.
