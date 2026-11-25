# 0001: Problem framing
Status: accepted
Date: 2026-11-10

## Content
In our retention system, it is not enough to guess only a customer's churn probability.
From this, we should maximixe the net profit by giving offers to the customers.
And also, we have to divide our resources perfectly because we have the limited agents.  

## Options considered
1. **Plain Classification:** In traditional ML model, we get threshold as 0.5 without using 
financial math functions. Here, the money and the profit are not considered.
2. **Survival Analysis:** To find the day customer will churn. (In out Telco dataset there is no attribute for that and that dataset is not good for V1).
3. **Uplift Modelling:** Becuase of that offer, the amount of customers change their behaviour. 
4. **Segmentation:** To get decisions, we can divide the customers for categories.
5. **Expected Value(EV) ranking (selected):** Categorize and take actions for customers according to the net profit.

## Decision
We use **Expected Net Profit (EV = p . s . V - c)** to the take actions and categorize customers. In this we consider the profit, the money for the offer, and agent capacity limit.

## Consequences
* **Positive:** The business can get real net profits instead of giving offers to wrong customers.
* **Negative:** The things like Save Rate(s) can't be guessed and we have to guess it by different scenarios. (e.g., 0.15, 0.30, 0.50)

## Flip triggers
* **Changing to Uplift Modelling:** When we get the real customer data, we can change to uplift modelling.
* **Changing to Survival Analysis:** If we get a dataset which has real dates and timestamps, we can use methods like Survival Analysis.