# ScoutX implementation map

Use this map with the [first-delivery spec][spec]. GitHub records the current ticket status and blockers. The project lead owns shared configuration, Supabase migrations and permissions, and any optional deployment.

## Work in parallel

| When | Project lead | Teammate |
| --- | --- | --- |
| Start | Complete [#2 Local setup and Supabase ownership][2], then [#3 FastAPI session verification][3]. | Review the catalog and collection acceptance criteria. Feature implementation opens up after #3. |
| After #3 | Implement [#7 Browser sign-in and sign-out][7]. | Start [#4 Catalog search and baseline forecast API][4]. [#6 Private collection API][6] can start independently with a seeded forecast. Prioritize #4 to unlock search and manual forecasts. |
| After #4 | Implement [#5 Manual forecast API][5]. Finish #7 if it is still open. | Once #7 is complete, implement [#8 Player search and selection UI][8]. Use any time waiting for #7 to work on #6. |
| After #8 | Implement [#9 Shared forecast result UI][9]. Then implement [#10 Manual entry UI][10] when #5 is done and [#11 Save and reopen UI][11] when #6 is done. Prioritize #11 when both are ready so the teammate can start #12 while you finish #10. | Finish #6 if needed. After #11, implement [#12 Rename, remove, and delete controls][12]. |
| After #10 and #12 | Run [#13 Two-account privacy check and demo rehearsal][13]. | Join the rehearsal as the second account if available. |

## Dependency graph

Arrows run from the ticket that must finish to the ticket it unlocks. Each box names its implementation owner.

```mermaid
flowchart LR
    S2["#2 Lead · Setup"] --> B3["#3 Lead · API auth"]
    B3 --> B4["#4 Teammate · Catalog API"]
    B3 --> B6["#6 Teammate · Collection API"]
    B3 --> F7["#7 Lead · Sign-in UI"]
    B4 --> B5["#5 Lead · Manual forecast API"]
    B4 --> F8["#8 Teammate · Search UI"]
    F7 --> F8
    F8 --> F9["#9 Lead · Forecast result UI"]
    F9 --> F10["#10 Lead · Manual entry UI"]
    B5 --> F10
    F9 --> F11["#11 Lead · Save and reopen UI"]
    B6 --> F11
    F11 --> F12["#12 Teammate · Collection controls"]
    F10 --> I13["#13 Lead · Privacy check and demo"]
    F12 --> I13
```

## Handoffs

| From → to | Leave in the ticket before handing off |
| --- | --- |
| [#2][2] and [#3][3] → feature work | Local startup instructions, configuration variable names, migration instructions, and one working authenticated API request. Share credentials separately from issue comments. |
| [#4][4] → [#5][5], [#8][8], [#9][9] | Example search and forecast requests and responses. Include the selected player ID, persisted forecast ID, snapshot stats, EUR values, and dates. |
| [#8][8] → [#9][9] | How the forecast UI receives the selected player ID and one catalog player to use for a browser check. |
| [#5][5] and [#9][9] → [#10][10] | A working manual request, a validation error example, and how to hand the result to the shared view. |
| [#6][6] and [#9][9] → [#11][11] → [#12][12] | Collection API examples and the forecast ID from the shared result view. Once #11 lands, show where the collection view can add rename, delete, and remove actions. |

Start a fresh coding session and a separate branch for each ticket. Give the session the issue, its acceptance criteria, and the relevant handoff. Before closing a ticket, merge the implementation and record the check that passed. If two branches touch the same shared UI or API code, agree who will update that code and share the interface before either branch changes it.

For [#13][13], run both forecast flows locally, save and reopen after refresh, and check through FastAPI and the Supabase Data API that account B cannot read, modify, or link account A’s private records. The local demo is the delivery target. Optional deployment can follow if time allows.

[spec]: https://github.com/youssefamouri-dev/scoutx/issues/1
[2]: https://github.com/youssefamouri-dev/scoutx/issues/2
[3]: https://github.com/youssefamouri-dev/scoutx/issues/3
[4]: https://github.com/youssefamouri-dev/scoutx/issues/4
[5]: https://github.com/youssefamouri-dev/scoutx/issues/5
[6]: https://github.com/youssefamouri-dev/scoutx/issues/6
[7]: https://github.com/youssefamouri-dev/scoutx/issues/7
[8]: https://github.com/youssefamouri-dev/scoutx/issues/8
[9]: https://github.com/youssefamouri-dev/scoutx/issues/9
[10]: https://github.com/youssefamouri-dev/scoutx/issues/10
[11]: https://github.com/youssefamouri-dev/scoutx/issues/11
[12]: https://github.com/youssefamouri-dev/scoutx/issues/12
[13]: https://github.com/youssefamouri-dev/scoutx/issues/13
