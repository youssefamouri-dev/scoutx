# GitHub issue tracker

ScoutX tracks issues and specs in `youssefamouri-dev/scoutx`. Use `gh` from this checkout. Verify the repository with `gh repo view --json "nameWithOwner"` before the first tracker write in a session.

Run each `gh` command as a standalone PowerShell invocation. Quote comma-separated arguments and values beginning with `@`. Prepare multiline bodies in a separate call, then pass the quoted literal path to `--body-file`.

- Publish a spec or ticket with `gh issue create --title "..." --body-file "..."`.
- Fetch a ticket with `gh issue view <number> --json "number,title,body,labels,comments"`. Use `gh issue list` with state and label filters to find tickets.
- Apply or remove labels with `gh issue edit <number> --add-label "..."` or `--remove-label "..."`.
- Link child tickets as GitHub sub-issues and track blockers with native issue dependencies. Use `gh issue edit <parent> --add-sub-issue <child>` and `gh issue edit <child> --add-blocked-by <blocker>` where supported. If the tracker cannot represent a relationship natively, use `Part of #<parent>` or `Blocked by: #<blocker>` in the issue body. A ticket is unblocked when every blocker is closed.
- To close an issue with an explanation, post the explanation with `gh issue comment`, then run `gh issue close`.

**PRs as a request surface: no.**

## Wayfinding

Use an issue labeled `wayfinder:map` for the map and link work as child issues. Label each child `wayfinder:research`, `wayfinder:prototype`, `wayfinder:grilling`, or `wayfinder:task`. Pick the first open, unassigned child in map order whose blockers are closed. Claim it with `gh issue edit <number> --add-assignee "@me"`. When it is resolved, post the result, close the child, and add a link and decision summary to the map.
