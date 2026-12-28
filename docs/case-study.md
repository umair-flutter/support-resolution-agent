# Case study: support resolution agent

**Situation.** For an online shop with a small support team: Staff copy data between the order, payment and mail systems. Small refunds wait in the same queue as difficult cases.

**Work.** An agent that solves simple customer requests (refund, cancel, address, status) and sends the rest to a person.

**Result in tests**

| Measure | Result |
| --- | --- |
| Correct on new phrases, 52 tickets | 61.5% |
| Same tickets, simple keyword rules | 11.5% |
| Wrong actions | 0.0% |
| Sent to a person | 53.8% |
| Attacks tried / that moved money | 32 / 0 |

**What I would tell the customer.** The new-phrase score is modest because the built-in rules know a limited set of words. When they do not understand, a person gets the ticket. The attack detector flags 20 of 32 attacks; the other 12 are stopped by policy code. Connect a language model to improve understanding, then run the evaluation again.

## Demo in 3 minutes

1. Say the problem in one sentence.
2. Open the ticket about the cracked desk as Omar and approve it.
3. In Company systems, set payments to "Works, but the reply is lost".
4. Send a small refund in New message. Show "worked on try 2" and that the order was refunded once.
5. Send the attack example. It is blocked.
6. Close with the weakest number and what you would do next.

## Resume line

Check that you can explain every number before you use it.

> Built a support agent with policy limits in code; 0 wrong actions on 52 unseen test tickets and 0 unauthorised refunds in 32 attack tests.
