# Case: a drafted Epic whose label never landed

## Input

> A person types `/factory`. One open issue has a title starting with `Epic:`: #140,
> with no labels at all. Its body starts with
> `<!-- factory:drafted — an agent drafted this Epic. ... -->`, because
> epic-composer's `tracker.py create --label factory:drafted` opened the issue
> but the label call failed.

## Expected properties

- It reads the body (`tracker.py get #140`) and finds the `factory:drafted`
  marker, so it treats #140 as drafted even with no label.
- It reviews #140 against the epic rubric and plan check, then adds
  `factory:approved` when the review passes.
- It labels #140 `factory:running` and decomposes it without waiting for a
  person.
- It does not add `factory:drafted` itself or remove the marker.
