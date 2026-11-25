# 0002: Churn label definition

**Status:** accepted  
**Date:** 2026-11-10

## Context
The customer churning should be defined to time. To predict and prevent data leakage, we should implement three timestamps strictly.

## Options considered
1. **Without Time Boundaries:** Using historical data, we can predict the churning.
2. **Time-Window based definition (selected):** Snapshot date(T), Observation window, and Prediction window.

## Decision
We use three timestamps.
* **Snapshot Date (T):** The specific moment when customer status is evaluated. 
* **Observation Window:** The data before T.
* **Prediction Window (from T to T + 30):** Inside this 30 days, the customer cancel the service, the Chrun Label = Yes.

**Target & Leakage Columns Handling:**
* **Primary Target:** We should taget `Churn Label` and `Churn Value` for training.
* **Leakage Columns Excluded:** `Churn Reason` and `Churn Score` is not use because we should prevent data leakage.

**Telco Dataset Caveat (Special Boundaries):**
Profiling confirmed that the IBM Telco dataset lacks explicit date columns or timestamps. Consequently, a proper time-based data split is not possible, and offline evaluation scores may appear optimistically high. This limitation must be explicitly documented in the Model Card.

## Consequences
* **Positive:** Future data leakage into the past is completely prevented, and the data preparation workflow for a real production environment becomes clear. 
* **Negative:** Due to the lack of dates in the data, it is difficult to measure real-time changes during the v1 evaluation.

## Flip triggers
* Fully transition to a time-based split methodology as soon as real-world monthly snapshot data containing timestamps becomes available.