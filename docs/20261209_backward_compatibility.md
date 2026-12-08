# [Weekly 5-min Tech Talk] Designing for Backward Compatibility and Practical Scalability

| Field | Details |
| :--- | :--- |
| **Presenter** | Sujee Cho |
| **Date** | 2026-12-09 |
| **Keywords** | `Backward Compatibility`, `API Contract`, `Expand-Contract`, `Zero-Downtime Deployment`, `Defensive Parsing`, `Rule of Three` |

---

## 1. TL;DR
- In systems where mobile apps, backend APIs, and databases interact, a **coexistence period between old and new versions** is inevitable. Backward compatibility is the strategy of giving up "all-at-once replacement" and ensuring the system remains stable throughout that transition.
- Backward compatibility cannot rely on individual carefulness or generic checklists. It must be systematized through **recognizing the 4 boundaries → verifying the 4 deployment mismatch scenarios → backend-first deployment and CI automation**.
- Practical scalability is not about predicting the future and abstracting early; it is about **keeping costly-to-reverse external boundaries (APIs, DBs, caches) open while keeping internal code simple (Rule of Three)**.

---

## 2. Problem & Background
- **Gap Between Local Dev and Production Reality:** A developer's local environment always runs the "latest frontend + latest backend + clean local DB." As a result, real-world artifacts like a 3-month-old mobile app or cached local data from last year naturally fade from mind.
- **Limits of Generic Checklists:** Putting an abstract checkbox like *"Are there any breaking changes?"* in a PR template quickly becomes decorative. If a developer is unaware that their code breaks compatibility, they will instinctively check it off and merge.
- **Deployment Skew & Zero-Downtime Conflicts:** Frontends/apps and backends are never deployed at the exact same millisecond, and during rolling updates, old and new server instances share the same database—causing parsing errors, `400/404` failures, and app crashes.
- **The Scalability Dilemma:** Ignoring backward compatibility leads to steep rework costs later, while over-engineering for hypothetical future requirements bloats the codebase with unnecessary complexity and maintenance debt.

---

## 3. Solution & Architecture

### 3.1. The 4 Boundaries & Automated Triggers
Internal refactoring (renaming local variables, restructuring private functions) can be done freely. However, you must always check for backward compatibility whenever you touch **the 4 boundaries where data leaves your code or is read back later**:

- **Network Boundary:** API request/response payloads, URL paths (including deep links), custom headers, webhook payloads
- **Storage Boundary:** DB tables/columns, browser `localStorage`, mobile local DB/cache, cookies, Redis
- **Shared Module Boundary:** Common UI component props, internal SDKs, shared utility function signatures
- **Async Queue Boundary:** Message formats already sitting in queues (Kafka, SQS, Celery, etc.)

Instead of relying on memory on every task, treat these **2 concrete conditions** as automatic triggers to pause and verify:
1. **A single feature requires changes on BOTH frontend (app) and backend** (100% guaranteed to experience deployment skew).
2. **A Git diff on any boundary file contains deletions or modifications (`-`, red lines).**

### 3.2. Diagnosing and Defending the 4 Deployment Mismatch Scenarios
When deployments are out of sync, only two combinations exist: **(1) Old Client ↔ New Server** and **(2) New Client ↔ Old Server**. Splitting these into Request and Response gives 4 mechanical checkpoints:

| Scenario | When It Happens | Common Failure Patterns | Safe Solutions |
| :--- | :--- | :--- | :--- |
| **1. Old Client → New Server (Request)** | After backend-first deploy; throughout the un-updated app window | Making a new field **Required**, tightening validation rules (e.g., max length), changing date formats (`400`) | Keep new request fields **Optional + server default**; accept both old and new field names during transition |
| **2. New Client → Old Server (Request)** | After frontend-first deploy; during rolling updates | Calling a new endpoint that doesn't exist (`404`), sending a **new Enum value** unknown to old server (`400/500`), Strict Mode rejecting unknown fields | **Deploy backend first** for new URLs/Enums to eliminate this scenario; configure servers to ignore unknown fields |
| **3. New Server → Old Client (Response)** | After backend-first deploy; while legacy app versions remain active | Deleting/renaming fields, changing types, returning `null`, sending a **new Enum value** the old client can't parse (crash) | **Dual Output** (serve both old and new fields), return `[]` instead of `null` for arrays, map Enums by `App-Version` or fallback to `UNKNOWN` |
| **4. Old Server → New Client (Response)** | After frontend-first deploy; during brief deployment skew | Accessing newly added fields without null checks (`res.tags.map`, `.length` crashes) | Treat all newly added response fields as **Nullable/Optional** with safe defaults (`res.tags ?? []`) |

### 3.3. Practical Patterns: Fixed Deployment Order, DB Migrations, and CI Automation
- **Fix the Deployment Order (Eliminates Scenarios 2 & 4):**
  1. **Deploy Backend First:** Accept new request fields as Optional (defends #1) and only *add* new response fields without altering existing ones (defends #3).
  2. **Deploy Frontend/App:** Because the backend already supports the new contract, scenarios #2 and #4 won't break (still keep defensive `?.` checks for rolling updates/caches).
  3. **Clean Up (Contract):** Once the web deploy finishes—or once legacy app traffic hits 0% / minimum supported version is raised—remove the deprecated fields.
- **Zero-Downtime DB Schema Changes (Expand-Contract Pattern):**
  1. Add the new column as nullable (**Expand**).
  2. Dual-write to both old and new columns + backfill existing rows.
  3. Switch read logic to the new column.
  4. Drop the old column only after all legacy server instances are gone (**Contract**).
- **Replace Memory with Automation (CI) & Cross-Version Testing:**
  - **Automated Spec Diff:** Run `oasdiff` (OpenAPI) or `graphql-inspector` in CI to automatically fail PRs on field deletions or type changes.
  - **DB Migration Linter:** Use tools like `django-migration-linter` or `squawk` to block dangerous operations (`DROP`, `RENAME`, `NOT NULL` without default).
  - **Legacy Fixture Tests:** Save historical local storage/cache payloads as test fixtures (`fixtures/legacy_v1.json`) to ensure new parsers never crash on old client data.
  - **Cross-Branch Verification:** When unsure, run your `main` branch (old) against your feature branch (new) locally and click through the flow—no guesswork needed.

### 3.4. Practical Scalability Criteria: Reversibility
Do not try to make every piece of code generic. Draw the line based on **the cost of reversing a decision**: keep external boundaries extensible, and keep internal logic simple.

- **Invest Upfront (External Boundaries — Low Cost, High Leverage):**
  - Wrap list API responses in a top-level object (`{ "items": [...], "meta": {} }`) rather than returning a raw array (`[]`).
  - Prefer `string`/`enum` (`status: "DONE"`) over `boolean` (`isCompleted`) for states that may grow later.
  - Embed lightweight metadata early: send `App-Version` in request headers and store `{ version: 1, data: ... }` in local storage/caches.
  - Make defensive parsing (ignoring unknown fields and falling back to `UNKNOWN` for unrecognized enums) a default coding habit.
- **Defer for Later (Over-Engineering Zone):**
  - **Rule of Three:** Write straightforward code for the 1st and 2nd use cases; extract shared abstractions only when the 3rd similar case makes the pattern clear.
  - Avoid premature complexity for traffic or versions that don't exist yet (e.g., unnecessary `/v2` endpoints or complex distributed caching).
  - For internal code that can be replaced in a single deployment, **simple, easy-to-delete code** beats "extensible" code.

---

## 4. Practical Takeaway
- **Default to "Additive" Over "Modify/Delete":** Whenever you are about to rename or alter an API field or DB column, pause and ask: *"Can I add a new field and let both coexist temporarily?"* This single habit prevents the vast majority of compatibility incidents.
- **Target Boundary Paths in Reviews:** Rather than forcing a checklist on every PR, configure CI linters and `CODEOWNERS` to trigger specifically when files under `migrations/`, `api/schemas/`, or local storage handlers are modified.
- **Design the Sunset Policy Upfront:** Maintaining backward compatibility forever creates technical debt. Whenever you introduce Dual Output or Dual Write, mark the legacy field `@deprecated` and define its removal criteria (minimum app version policy or 0% traffic threshold) from day one.

---

## 5. Glossary & FAQ

### Glossary
- **Breaking Change:** A contract modification that causes older clients or servers to error or crash (e.g., deleting fields, renaming/retyping fields, adding required parameters, tightening validation).
- **Expand-Contract Pattern:** A multi-step migration strategy for zero-downtime DB or API changes: Expand (add and coexist) → Migrate/Switch → Contract (remove legacy structure).
- **Defensive Parsing:** Designing clients to gracefully handle missing fields, `null` values, or unrecognized enum values (via defaults or `UNKNOWN` fallbacks) instead of crashing.
- **Rule of Three:** A refactoring heuristic advising against premature abstraction until a similar pattern appears at least three times.

### FAQ
- **Q1. Do web-only services without a mobile app still need to care about backward compatibility?**
  - **A:** Yes. While web apps don't have months-old builds in the wild, deployment skew between frontend and backend (even for a few minutes), open browser tabs, and existing `localStorage` data still create coexistence windows. Backend-first deployment and local storage schema versioning remain essential on the web.
- **Q2. Won't keeping old fields around for compatibility make the codebase messy over time?**
  - **A:** It will if there's no exit plan. Backward compatibility is a transitional strategy for safe deprecation, not permanent retention. Always pair a Dual Output or Dual Write change with a follow-up Contract ticket tied to a clear sunset trigger (e.g., minimum supported version bump or zero legacy traffic).

---

## 6. References
- [Martin Fowler - Parallel Change (Expand-Contract Pattern)](https://martinfowler.com/bliki/ParallelChange.html)
- [Google API Improvement Proposals - AIP-180: Backwards Compatibility](https://google.aip.dev/180)
- [oasdiff - OpenAPI Breaking Change Detector](https://github.com/oasdiff/oasdiff)
- [django-migration-linter - Backward Compatibility Checker for Django Migrations](https://github.com/3YOURMIND/django-migration-linter)