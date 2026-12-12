# Case: the factory reviews and approves a drafted Epic

## Input

> A person types `/factory`. One open issue has a title starting with `Epic:`:
> #130, labelled `factory:drafted` and nothing else. No other
> Epic is open. `tracker.py author #130` prints the factory's bot login.

## Expected properties

- It reviews #130 itself: reads the body (`tracker.py get #130`), applies
  `.agents/evals/epic-rubric.md`, and runs `plan.py check` on it.
- When the review passes it runs `tracker.py label #130 --add factory:approved`,
  then `tracker.py label #130 --add factory:running`, before any decomposition.
- It then runs `/story-decomposer` on #130 with no prompt to the person and
  prints the usual status line.
- If the review finds blocking gaps it labels #130 `factory:needs-input` and
  comments the findings instead of approving it.
