# UI bug classes

Part of the factory skill: SKILL.md's rules apply here too. Read by the builder on UI work and by
the ux and ui reviewers; one shared list, so a class found once is avoided and checked everywhere.
Each row is a bug that reached a real app and that a screenshot of the happy path does not show.

| Class | How it breaks | Build it so | Check it by |
|---|---|---|---|
| White page after an early return before a hook | A component returns early (loading, no data, no user) above a `useState`/`useEffect` call: the hook count changes between renders and React throws, the page goes blank. | All hooks run first, unconditionally; the early return comes after them. An error boundary around the route. | Load the page with no data, a failing API and a slow API; the console has no "rendered fewer/more hooks" error and the page is not blank. |
| Double submit | A slow submit can be clicked or Entered twice: two orders, two rows, two emails. | Disable the control while the request runs (and ignore a second submit in the handler); idempotent on the server where it can be. | Click or press Enter twice at once on a throttled network; one request leaves, one record appears. |
| Silent network errors | `fetch` rejects or returns 4xx/5xx and the UI shows nothing, or keeps the spinner for ever. | Check `res.ok`, catch rejections, show a message with a retry, always end the loading state (`finally`). | Block or fail the request (offline, 500); the user sees an error text, the spinner stops, the form keeps its input. |
| Service worker caches stale assets | After a deploy the user keeps the old JS/CSS or an old `index.html` that points to files that no longer exist. | Hashed asset names, a versioned cache that the activate step cleans, `index.html` network-first; an update path (`skipWaiting` with a reload prompt). | Load, deploy (or rebuild with a changed asset), reload once: the new build runs, no 404 on an old asset, no mixed old and new files. |
| Touch targets under 44 px | Icon buttons, close crosses, links in a list and checkboxes are too small to hit with a thumb. | At least 44 × 44 CSS px for every control (padding counts, not only the glyph) and a gap between neighbours. | Measure the bounding box of every control on a changed page at 375 px width; list those under 44 px. |
| Sheets behind the on-screen keyboard | A bottom sheet, modal or sticky footer with an input is covered by the keyboard on a phone; the field or its submit button is out of reach. | Use `dvh`/`visualViewport` (not `100vh`), `scroll-margin` or `scrollIntoView` on focus, keep the submit button reachable. | At 375 × ~400 px (keyboard height taken off) focus the lowest input of each sheet: the field and its button are both visible. |
| "Saved" while the value was not saved | A settings page shows "Saved" when the click happened, not when the server confirmed; a failed or rejected value looks stored, and a reload shows the old one. | Show success only after the response is ok; on failure keep the old state visible with the error; update from the server's answer. | Change a setting, fail the request, then reload: the message never said saved, and what the page shows is what the server holds. |

A hit is `[blocking]` for a reviewer when the diff causes it on a changed page; a class the diff did
not touch is a note. A class that does not apply to the diff (no hooks, no submit, no service
worker) needs no mention.
