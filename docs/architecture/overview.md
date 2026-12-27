# Architecture

One React site, one FastAPI application, one worker and one PostgreSQL 16 database.

```
Browser (React, service worker, IndexedDB score queue)
   | /api
FastAPI  ->  services check a permission, write data, audit row and outbox row in one transaction
   |                                      |
PostgreSQL  <---------------------  Worker: delivers notices, marks overdue items, sends due reminders
   |
Local Ollama model (recap wording only; optional)
```

## Modules (`backend/app/modules`)
| Area | Modules |
|---|---|
| Access | identity, authorization, groups, trips, audit, notifications, operations |
| Decide | decisions, preferences, commerce (mock inventory) |
| Commit and Pay | planning, finance |
| Play | golf (courses, handicaps, rounds, scores), games (pure scoring rules) |
| Close and Remember | memories, ai (recap wording) |

## Rules the design protects
- **Money.** Obligations are built from append-only entries. Balances, overdue and exposed amounts are calculated on every read (`finance/ledger.py`) and never stored. Splits use whole cents and always add up.
- **Changes to what people owe.** The organizer previews a change, gets an `effect_id`, and can approve only that exact preview. If anything changed meanwhile, approval is refused.
- **Votes.** Each ballot records the option versions it saw. An option added later is never counted against an old ballot.
- **Scores.** The phone saves each score in IndexedDB before showing it as saved, then sends it with its own ID. Events are append-only and the result does not depend on arrival order. Two different entries become a conflict that a person settles.
- **Rules of play.** Each hole keeps the ruleset version that applied when it was played.
- **History.** Database triggers refuse update, delete and truncate on history tables. Audit events form a hash chain per trip.
- **AI.** The model receives numbered facts and may only group them. The code inserts the facts word for word and removes any generated line that contains a name, number or result. An organizer approves before golfers see it. A plain template is used if the model is unavailable.

## Mock and manual parts
| Part | Now | Needed for production |
|---|---|---|
| Email | Mock: text files in `MAIL_DIR` | An email provider |
| GolfTrip packages | Mock, labelled, nothing bookable | An inventory integration |
| Course data | Typed in, marked as sample data | A licensed source |
| Handicaps | Typed in with source and reason | An authorized source |
| Payments | Recorded after being made elsewhere, by design | No change planned |

## Trip workflow
```
Draft -> Planning -> Confirmed -> In progress -> Completed -> Closed
              \__________________ Cancelled
Decide:   options -> open vote -> (late option: reopen, extend or justify) -> close -> decision record
Money:    cost -> preview split -> approve -> obligations -> payment record -> confirm or dispute -> reconcile -> close
Play:     course, handicaps, rules -> round live -> score events (offline) -> conflicts settled -> final results
Remember: archive -> recap draft -> organizer approval -> next trip
```
The `workspace` module holds trip assumptions, documents, notification settings, game definitions and group history.
