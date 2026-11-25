# Data Contract Specification

**Version:** 1.1.0  
**Target Dataset:** IBM Telco Customer Churn (`Telco_customer_churn.xlsx` — 33 Columns, 7,043 Rows)  
**Enforcement Modules:** `ingestion/contract.py` (Pandera) and `api/schemas.py` (Pydantic)  

---

## 1. Shared Feature Registry

The schema directly reflects the observed structure of the raw IBM Telco Excel dataset, covering all 33 columns.

| Column Name | Data Type | Allowed Values / Range | Pipeline Role | Rule Level |
| :--- | :--- | :--- | :--- | :--- |
| `CustomerID` | String | Format `\d{4}-[A-Z]{5}`, Unique | Identifier | Error |
| `Count` | Integer | Constant `1` | Metadata / Drop | Warning |
| `Country` | String | `United States` | Metadata / Drop | Warning |
| `State` | String | `California` | Metadata / Drop | Warning |
| `City` | String | Geographic text | Metadata / Drop | Error |
| `Zip Code` | Integer | 5-digit zip code | Metadata / Feature candidate | Error |
| `Lat Long` | String | Format `lat, long` | Metadata / Drop | Warning |
| `Latitude` | Float | Geographic latitude | Metadata / Feature candidate | Error |
| `Longitude` | Float | Geographic longitude | Metadata / Feature candidate | Error |
| `Gender` | String | `Male`, `Female` | Audit Only (Excluded from model) | Error |
| `Senior Citizen` | String | `Yes`, `No` | Audit Only (Excluded from model) | Error |
| `Partner` | String | `Yes`, `No` | Categorical Feature | Error |
| `Dependents` | String | `Yes`, `No` | Categorical Feature | Error |
| `Tenure Months` | Integer | `≥ 0` | Numerical Feature | Error |
| `Phone Service` | String | `Yes`, `No` | Categorical Feature | Error |
| `Multiple Lines` | String | `Yes`, `No`, `No phone service` | Categorical Feature | Error |
| `Internet Service` | String | `DSL`, `Fiber optic`, `No` | Categorical Feature | Error |
| `Online Security` | String | `Yes`, `No`, `No internet service` | Categorical Feature | Error |
| `Online Backup` | String | `Yes`, `No`, `No internet service` | Categorical Feature | Error |
| `Device Protection` | String | `Yes`, `No`, `No internet service` | Categorical Feature | Error |
| `Tech Support` | String | `Yes`, `No`, `No internet service` | Categorical Feature | Error |
| `Streaming TV` | String | `Yes`, `No`, `No internet service` | Categorical Feature | Error |
| `Streaming Movies` | String | `Yes`, `No`, `No internet service` | Categorical Feature | Error |
| `Contract` | String | `Month-to-month`, `One year`, `Two year` | Categorical Feature | Error |
| `Paperless Billing` | String | `Yes`, `No` | Categorical Feature | Error |
| `Payment Method` | String | `Electronic check`, `Mailed check`, `Bank transfer (automatic)`, `Credit card (automatic)` | Categorical Feature | Error |
| `Monthly Charges` | Float | `> 0.0` | Numerical Feature | Error |
| `Total Charges` | Object / Float | `≥ 0.0` (Coerced from object; 11 blank spaces expected when `Tenure Months == 0`) | Numerical Feature | Error / Coerce |
| `Churn Label` | String | `Yes`, `No` | Primary Target Label | Error |
| `Churn Value` | Integer | `0`, `1` | Binary Target Equivalent | Error |
| `Churn Score` | Integer | `0`–`100` | Synthetic Vendor Score (Drop) | Warning |
| `CLTV` | Integer | `> 0` | Customer Lifetime Value (Drop) | Warning |
| `Churn Reason` | String | Categorical text (Null if `Churn Label == "No"`) | Root-Cause Analysis (5,174 missing allowed) | Error |

---

## 2. Four-Layer Rule Hierarchy

### Layer 1: Structural Rules (Error)
* **Required Columns:** All 33 raw dataset columns must be present during initial ingestion.
* **Column Normalization:** Spaces in column names (`Tenure Months`, `Total Charges`, `Churn Label`, etc.) must be handled or mapped cleanly in feature engineering.
* **Data Type Coercion:** `Total Charges` arrives as an `object` dtype due to whitespace characters (`" "`). It must be explicitly parsed to a float, converting non-numeric strings to `0.0` when `Tenure Months == 0`.

### Layer 2: Domain Rules (Error)
* **Non-negative Tenure:** `Tenure Months` must be an integer $\ge 0$.
* **Positive Monthly Charges:** `Monthly Charges` must be strictly $> 0.0$.
* **Strict Category Match:** Standard categorical features must match allowed value sets exactly.
* **Unseen Categories:** Unseen categories trigger an **API 422 Unprocessable Entity** error or place batch scoring rows into quarantine. **Silent mapping to "unknown" is forbidden.**

### Layer 3: Cross-Field Logic Rules (Error / Warning)
* **Internet Add-on Consistency (Error):** If `Internet Service == "No"`, then `Online Security`, `Online Backup`, `Device Protection`, `Tech Support`, `Streaming TV`, and `Streaming Movies` must strictly equal `"No internet service"`.
* **Phone Service Consistency (Error):** If `Phone Service == "No"`, then `Multiple Lines` must equal `"No phone service"`.
* **Zero-Tenure Total Charges (Error):** `Total Charges` blank/non-numeric strings are accepted only when `Tenure Months == 0` (coerced to `0.0`). Exactly 11 such rows exist in this dataset.
* **Churn Reason Null Consistency (Error):** `Churn Reason` must be missing/null if `Churn Label == "No"`, and populated if `Churn Label == "Yes"`.
* **Charge Imbalance Drift (Warning):** If `Total Charges` deviates significantly from `Tenure Months × Monthly Charges`, issue a warning to log historical price plan changes.

### Layer 4: Dataset-Level Health Checks (Error / Warning)
* **ID Uniqueness (Error):** `CustomerID` must be 100% unique (0 duplicates allowed across all 7,043 rows).
* **Minimum Volume (Error):** Ingestion files must contain at least 100 rows.
* **Label Ratio Band (Warning):** Target `Churn Label` distribution must stay within **10% to 50%** (Observed baseline: ~26.54% Churn).
* **Missing Value Policy (Error):** `Churn Reason` is the **only** column permitted to have missing values (exactly 5,174 nulls corresponding to non-churned customers). Missing values in any other column raise an immediate data quality error.

---

## 3. Data Repairs & Governance Policies

1. **Explicit Coercion Logging:** The 11 blank/space values in `Total Charges` corresponding to 0-tenure accounts are coerced to `0.0` and logged in the ingestion report.
2. **Protected Attributes:** `Gender` and `Senior Citizen` are flagged as `audit_only`. They are excluded from direct model input features to avoid algorithmic bias, but retained in storage for post-hoc fairness audits.
3. **Vendor Field Removal:** Synthetic fields (`Churn Score`, `CLTV`, `Count`) and target-leakage metadata (`Churn Reason`, `Churn Value`) are decoupled from feature inputs prior to model training.
4. **Domain vs. Observed Limits:** Hard validation limits are based on domain boundaries (`Tenure Months >= 0`), not dataset max bounds (e.g., capping tenure at 72), allowing clean execution when customer tenures surpass 72 months.