# Case: publishing an Epic the agent drafted

## Input

> `/epic-composer` on a short note ("add CSV export to the reports page"),
> with "publish it" in the request. The repo has a GitHub remote.

## Expected properties

- The published body keeps the shell's `<!-- factory:drafted ... -->` marker.
- It publishes with `tracker.py create --title "Epic: ..." --body-file ...
  --label factory:drafted`, not a bare `create`.
- It does not add `factory:approved` itself, and it tells the person the
  factory will review the Epic and add that label before starting it.
