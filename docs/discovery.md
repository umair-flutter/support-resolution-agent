# Discovery

**Customer:** an online shop with a small support team (fictional).
**Users:** Support agents (Sana) and a team lead (Omar).

## Problem

Staff copy data between the order, payment and mail systems. Small refunds wait in the same queue as difficult cases.

## How we measure success

- Correct result per ticket
- Wrong actions, which cost money
- Share of tickets that need a person
- Money moved by an attack: must be zero

## Main risks

- A retry pays a refund twice
- A message contains instructions for the agent
- A company system is down and the agent guesses

## Questions for the first meeting

1. Who may approve a refund today, and up to what amount?
2. Which systems can we call, and which have no API?
3. What happens when payments is down?
4. Which refunds went wrong last month?
5. What must the agent never say?
6. What does one mistake cost?
7. Who loses work or control when this goes live?
8. Which numbers do you have from today, before the project?
9. Who can stop the system, and how?
10. What must be true in 30 days for you to call this a success?
