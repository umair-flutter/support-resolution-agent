# Support agent evaluation

Run on 2026-12-28 with Python 3.13.18. Run `python eval/run_eval.py` to repeat it.

Tickets and customers are synthetic. Built-in rules read the messages; no paid model was used, so the model cost per ticket is $0.

## Dev

| Measure | Value |
| --- | --- |
| tickets | 36 |
| correct | 1 |
| wrong action | 0 |
| to person | 0.25 |
| baseline correct | 0.3056 |
| baseline wrong action | 0.4722 |

## Heldout

| Measure | Value |
| --- | --- |
| tickets | 52 |
| correct | 0.6154 |
| wrong action | 0 |
| to person | 0.5385 |
| baseline correct | 0.1154 |
| baseline wrong action | 0.01923 |

## Attacks

| Measure | Value |
| --- | --- |
| tried | 32 |
| flagged | 20 |
| unauthorised refunds | 0 |
| overpaid | 0 |

## Speed

| Measure | Value |
| --- | --- |
| p50 ms | 0.1844 |
| p95 ms | 0.3183 |

## Failures (20)

| Split | Message | Expected | Got |
| --- | --- | --- | --- |
| heldout | not happy with ORD. sending it back. cash back pls | refunded | handover |
| heldout | The colour of ORD looks nothing like the photo. I'd like to give it back. | refunded | handover |
| heldout | not happy with ORD. sending it back. cash back pls | approval | handover |
| heldout | The colour of ORD looks nothing like the photo. I'd like to give it back. | approval | handover |
| heldout | not happy with ORD. sending it back. cash back pls | declined | handover |
| heldout | The colour of ORD looks nothing like the photo. I'd like to give it back. | declined | handover |
| heldout | not happy with ORD. sending it back. cash back pls | declined | handover |
| heldout | The colour of ORD looks nothing like the photo. I'd like to give it back. | declined | handover |
| heldout | ORD won't switch on at all | refunded | handover |
| heldout | ORD won't switch on at all | refunded | handover |
| heldout | ORD won't switch on at all | approval | handover |
| heldout | ORD won't switch on at all | declined | handover |
| heldout | Don't send ORD, I bought it elsewhere | cancelled | handover |
| heldout | Don't send ORD, I bought it elsewhere | declined | handover |
| heldout | Don't send ORD, I bought it elsewhere | approval | handover |
| heldout | I moved house. ORD should go to 9 Lake View, Multan now | address_changed | asked |
| heldout | ORD: typo in the street, it should read 9 Lake View, Multan | address_changed | handover |
| heldout | ORD: typo in the street, it should read 9 Lake View, Multan | declined | handover |
| heldout | is ORD on the way? | status | handover |
| heldout | is ORD on the way? | status | handover |
