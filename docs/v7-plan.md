# v7 plan (draft of 2026-11-30)

Work for after Design Day (2026-12-03). Code is frozen from 2026-12-01 until Design Day, so nothing here starts
before 12/4. The guide's rules ([v4-implementation-guide.md](v4-implementation-guide.md) section 2) apply
unchanged. New task IDs are `Y1`...; earlier IDs are kept.

## 1. Interface redesign (decided by Z on 2026-11-30)

Source: the design canvas "PACT UI redesign concepts", row "Version 4: the PACT app itself, polished" (Z's
private canvas on claude.ai; export the frames as PNG from it for reviews). Same pages, same features and the
same words as today; only the look changes. Brand: the app's teal (`--primary`) plus the pamphlet's amber
(`#F2A541`) as the one accent.

Z chose to do all of it after Design Day, the low-risk part included, so the demo build stays as tested.

### 1a. Low-risk polish (styles only, no new text)

| ID | Task | Done when |
|---|---|---|
| Y1 | **Student chat polish**: model badge with a shield icon ("Local model" / "Cloud model"); routing steps as a row of small cards, the privacy check in amber when it changed the route; numbered source cards; the composer as a raised rounded card with a round send button; tutor avatar | frontend tests pass; screenshots en/fr, light/dark, desktop and 390 px |
| Y2 | **Sidebar polish**: course picker with a coloured course badge; "New chat" as the primary button; a small tinted icon per menu item; unread count on Announcements | same |
| Y3 | **Class overview polish**: stat cards with tinted icons, a bar under "Answered by the local model"; "hidden" shown as a lock badge "Hidden · under 5" (same rule, clearer); the hard-topics card in amber with its draft button | same; no change to what is hidden (the API still decides, rule 3) |
| Y4 | **Login card polish** (keeps `AuthLayout`): shadow and larger radius, larger primary button, a line with a lock icon under the card using existing translated text | Join page checked too; login tests unchanged |

### 1b. Larger changes

| ID | Task | Risks to handle | Done when |
|---|---|---|---|
| Y5 | **Split login page**: brand panel on the left (logo, one line, three points with icons), the login card on the right | `AuthLayout` is shared with the **Join** page (students enter with an invitation code there): change both or give login its own layout without duplicating code; **5 frontend test files** check the login page (accessibility, French, tab title, quality walk) and the h1 moves; new left-panel text needs **French** (often 20–30% longer, half the width); on a **phone** the panel must not push the form below the first screen; the new privacy claims must match the privacy notice and the pamphlet, never claim more than the system does | Join and login both work; tests updated; en/fr screenshots at desktop and 390 px; claims checked against `PrivacyNotice` |
| Y6 | **AI assistant form**: draft kinds as selectable cards instead of a drop-down; "Material to use" as chips; model choice as two cards with their explanation; draft list with coloured status badges | The design shows quiz and knowledge-item drafts among the kinds, which today live on the Quizzes and Course content pages: decide whether to move them or keep the cards to the four tier 1 kinds; keyboard and screen-reader use of radio cards | decision recorded; tests for the form updated |
| Y7 | **Design tokens**: the amber accent and the tinted icon colours as CSS variables (light and dark), so Y1 to Y6 use tokens, not hex values | dark mode contrast (4.5:1 for text) | tokens in `index.css`; contrast checked |

Order: Y7 first, then Y1 to Y4 (one PR each or Y1+Y2 together), then Y5 and Y6. Each PR: `npm run build && npm
test`, screenshots attached, no API change (if one is needed, the OpenAPI step of AGENTS.md).

## 2. Carried over from v6

Still open in [v6-plan.md](v6-plan.md); listed here so v7 is the one list after Design Day:

| ID | Task | Where |
|---|---|---|
| X8 | Drafts may write new examples and exercises; facts stay from the material | v6 section 2 (design agreed by Z first) |
| X10b | Privacy rules for biomedical engineering text | v6 section 1a |
| V23 | Individual view by the student's choice | v6 section 5 (Prof. Abbas agrees first) |
| V19 | Routing heads for ECE and CS | v6 section 5 |
| S13 | One onboarding and diagnostic per course | v6 section 5 |
| V10 to V12 | Production on Prof. Abbas's AWS, the domain, the local model | v6 section 3 |
| — | Final report (about 12/20) and the handover to the client | v6 section 6 |
