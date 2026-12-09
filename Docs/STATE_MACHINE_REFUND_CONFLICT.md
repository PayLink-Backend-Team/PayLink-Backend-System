# Specification Conflict Analysis: Payment State Machine vs. FR-27 Manual Refund

## 1. The Conflict
There is an explicit specification conflict between **Section 2.5 (Payment Life Cycle)** and **Section 3.2 (FR-27)** in the PayLink Student Brief:

- **Section 2.5 (Payment Life Cycle):**  
  States: *"Completed, Rejected and Refunded are final."*  
  The transition table defines `Failed -> Refunded` (via hold release), and defines **no outgoing transitions from `Completed`**.
- **Section 3.2 (FR-27 — Could):**  
  States: *"A customer can request a refund of a completed payment; support approves it."*

## 2. Why Silent Bypass Is Unsafe
Setting `payment.status = "REFUNDED"` directly in `support_ops/router.py` without invoking `PaymentStateMachine` silently bypasses state-machine invariants, making it harder to audit or prevent invalid transitions (e.g., refunding an `UNKNOWN` or `REJECTED` payment).

## 3. Consistent Resolution Adopted
To honor both Section 2.5 (strict state-machine enforcement for automated payment processing) and FR-27 (support-approved post-completion dispute refunds):
1. Automated payment transitions (`transition_to`) continue to treat `COMPLETED`, `REJECTED`, and `REFUNDED` as terminal.
2. `PaymentStateMachine` exposes an explicit, privileged method `approve_manual_refund()` that **only** permits `COMPLETED -> REFUNDED` when triggered by an authorized `SUPPORT_MANUAL_REFUND` action, and rejects all other source states with `IllegalStateTransitionError`.
3. `support_ops/router.py` calls `PaymentStateMachine(PaymentStatus(payment.status)).approve_manual_refund()`, ensuring every status change passes through the State Machine and records `PaymentStatusHistory`, `LedgerEntry`, and `AuditLog` in a single atomic transaction.
