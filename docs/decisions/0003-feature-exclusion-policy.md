# 0003: Protected attributes policy

**Status:** accepted  
**Date:** 2026-11-10  

## Context
Machine learning models can inherit or reinforce societal biases if sensitive attributes are used directly in predictions, raising legal and fairness concerns.

## Options considered
1. **Use all attributes freely:** Include gender and age directly in training. (Risks algorithmic bias and unfair discrimination).
2. **Exclude sensitive attributes from model inputs (Selected):** Remove them from features while retaining them in storage for post-hoc fairness and equity audits.

## Decision
We have decided to divide the 33 columns into specific categories and exclude them from model predictions. The following table shows how each column was excluded or categorized, along with evidence-based rationale:

| Column Name | Group / Category | Evidence / Observation | Reason / Rationale | Flip Trigger |
| :--- | :--- | :--- | :--- | :--- |
| `gender`, `senior_citizen` | `audit_slices` | Protected attributes | Excluded from inputs to prevent algorithmic bias; retained for post-hoc fairness parity audits. | Legal mandate requiring demographic-based pricing. |
| `customer_id` | `identifier` | Unique key (`\d{4}-[A-Z]{5}`) | Retained for outputs, logs, and audit joins; never a model input to prevent memorization. | N/A |
| `churn_score` | `dropped (leakage)` | Single-feature AUC 0.94 | Vendor model output; effectively a direct copy of the target label. | N/A |
| `cltv` | `dropped (suspect)` | Single-feature AUC 0.42 (0.58 eq.) | Vendor-computed with unknown provenance; weak signal, excluded for v1 purity. | Derivation documented as using only pre-T fields. |
| `churn_reason` | `dropped (leakage)` | Populated only post-churn | Recorded exclusively after churn occurs; absolute target leakage. | N/A |
| `churn_value` | `dropped (target_copy)` | Identical to `churn_label` | Redundant numeric mirror of the primary target. | N/A |
| `city`, `zip_code`, `latitude`, `longitude` | `dropped (location)` | High cardinality (e.g., Zip: 1,652) | Data minimisation and proxy risk; prevents spatial overfitting. | Regional compliance requirement. |
| `count`, `country`, `state` | `dropped (constant)` | 1 distinct value (Zero variance) | Adds no predictive variance to the model. | Multi-country expansion. |

## Consequences
* **Positive:** Reduces legal risk and bias, ensuring ethical AI practices.
* **Negative:** Might miss minor demographic interactions that could marginally boost statistical accuracy.

## Flip triggers
* A formal legal or compliance mandate requiring demographic-based personalized pricing or retention incentives.