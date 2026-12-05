# Economy audit (before the level-system rework)

*2026-12-05, baseline commit `1e39b24`. Numbers below come from the code and from
`sim/` runs with 20 seeds. Each bot gets the same simulated intern clicking twice per second.*

## 1. Resources

| Resource | Produced by | Spent on | Affects |
|---|---|---|---|
| Budget (€) | clicks; tuition `students × 0.08/s`; offices, exam factories, secretaries…; events | every purchase; event responses | everything |
| Knowledge (KP) | students `× 0.04/s`; classrooms, libraries, labs, staff | faculties and some research (cost has a KP part) | faculties and research only. **Weak sink:** late saves hold millions of unused KP (for example 6.8M KP vs €1.7M) |
| Reputation | libraries, lecture halls, campuses, some staff; Arts; events | nothing (never spent) | student attraction (`0.25 + 0.04 × rep` per second); rank requirements |
| Students | attraction, capped by **seats** | nothing | tuition and KP; rank requirements |
| Happiness | **does not exist** | – | – |

Findings:
* KP has too few sinks in the late game.
* Reputation is a requirement and an attraction driver, not a currency (that is fine).
* Seats are the real bottleneck for ranks: Rector needs 8,000 students.
* There is no Happiness value, although the brief lists it.

## 2. Items: formulas and where they live

* **Cost:** `ExponentialCost.total_cost` in `app/game/economy.py`. The price of level L→L+1 is
  `base × growth^L`. Bulk purchases use the exact geometric sum, `max_affordable` solves it.
  Defaults: growth 1.15 for buildings and staff, 4.0 for faculties (max level 5), and a flat
  price for research (bought once).
* **Production:** `MilestoneProduction.output_factor` gives `level × 2^(milestones reached)` at
  10/25/50/100/150/200/300/400. Faculties and research use `LinearProduction`.
* **Global multipliers:** `ProductionCalculator.report` in `app/game/production.py`. Order:
  1. Item bonuses (`item:`).
  2. Tag bonuses.
  3. Resource × "all" multipliers (`BonusTable`).
  4. Event modifiers, applied as Decorator objects.
* **Unlocks (data):** `required_rank` + `requires` (prerequisite item) in
  `app/game/catalog_data.py`, checked by the validation chain in `app/game/validation.py`.
* **Ranks:** `Requirement(students, reputation)` in `app/game/progression.py`.
* **Event magnitudes:** `app/game/event_data.py`, expressed as data (seconds of income, fractions
  and modifiers).
* **Globals:** `app/game/balance.py` (tuition, attraction, click, offline cap).

The generated table of every item is at the end of this file.

## 3. The "x23" count

The count **already is a level**. It is stored as the integer `player_items.level`, held in
`GameState.items[item_id]`, sent as `ItemView.level`, and read by the frontend in `world.js`
(the `×n` label), `ui.js` (cards) and `game.js` (the shop signature). Converting "count N" to
"level N" therefore needs **no data change**, only presentation and semantics.

## 4. Economy logic in the frontend

None. The browser does two things only:
* It interpolates the displayed numbers between polls (`value + rate × dt`).
* It compares the interpolated wallet with **server-computed** `next_cost` to grey out buttons.

The server stays authoritative for every price, rate and purchase.

## 5. Pacing today (median game-minutes, 20 seeds, 4 bots)

| | random | greedy-cheapest | coffee-first | research-rush | Target (v2) |
|---|---|---|---|---|---|
| First purchase | ≤ 1 (decision step); about 5 s for a human (€10 start, €15 classroom, +€1 per click) | | | | < 15 s |
| First faculty | 24 | 30 | 41 | 17.5 | – |
| Department Coordinator | 6 | 3 | 3 | 3 | 3–5 |
| Dean | 22 | 14 | 21 | 16 | 12–20 |
| Vice-Rector | 49.5 | 44 | 53.5 | 47 | **30–45** |
| Rector | 84.5 | 99.5 | 109 | 98.5 | **60–90** |
| University Emperor | 148.5 | 188.5 | 197 | 155.5 | 120–180 |
| Dead zones (> 5 min with nothing to buy) | 0 | 0 | 0 | 0 | none > 3 min |

The mid and late game (Vice-Rector, Rector) is 10–25% slower than the targets.

## 6. AI Rector contract (observation v1) and its consumers

* Observation: `app/ai/observation.py` produces `rank`, `resources`, `per_second`,
  `active_events`, `pending_choice` and `legal_actions[{id, what, cost, projected}]`.
* Action ids (`app/game/actions.py`): `build:`, `hire:`, `faculty:`, `research:`, `event:`
  and `wait`.
* Consumers:
  * The engine: `GameEngine.legal_actions` and `apply`.
  * The AI: `RolloutPlanner`, `PlannerRector` templates, `OllamaRector` prompt and schema,
    `GuardedRector`, `RectorService` (target extraction), `rector.js` (icons).
  * The simulator: `sim/strategies.py` (all bots), `sim/runner.py` (purchase counting).
  * Tests: `tests/unit/test_agent_api.py`, `test_ai.py`, `test_sim.py`, `test_api.py`.

## 7. Out-of-scope code

There is no free tile placement, land buying or "supercomputer" building anywhere in the code.
The HPC Lab is a UI tab only. Nothing needs to be removed.

## Decisions for the rework

* **balance_v1** = the current numbers exactly, including today's ×2 milestones (removing
  them would *not* reproduce current behaviour).
* **balance_v2** adds three things:
  * **Staff upkeep**: €/s per level, which gives Budget a real sink.
  * **Happiness**: a derived 0.5–1.5 multiplier, not a stored resource. Coffee raises it,
    active crises lower it, and it multiplies KP and student attraction.
  * Tuned numbers for the mid and late game.
* Currency stays `float` (changing to integer cents would touch every layer). Payments are
  rounded to cents, so balances never drift into fractions of a cent.

## Appendix: every item (balance_v1 = current numbers)

| Item | Category | Base cost | Growth | Production / level | Seats | Bonuses | Max | Unlock |
|---|---|---|---|---|---|---|---|---|
| small_classroom | building | €15 | ×1.15 | KP 0.3 (×2 milestones) | 8 | - | - | student representative |
| coffee_machine | building | €75 | ×1.3 | - | - | All production +2% | 25 | student representative |
| admin_office | building | €150 | ×1.15 | € 1.2 (×2 milestones) | - | - | - | student representative |
| library | building | €900 | ×1.15 | KP 4, rep 0.05 (×2 milestones) | 20 | - | - | student representative |
| exam_factory | building | €3,500 | ×1.15 | € 9 (×2 milestones) | - | - | - | department coordinator |
| computer_lab | building | €10,000 | ×1.15 | KP 22 (×2 milestones) | 30 | - | - | department coordinator |
| lecture_hall | building | €30,000 | ×1.15 | rep 0.5 (×2 milestones) | 150 | - | - | dean |
| auto_grading | building | €150,000 | ×1.15 | € 45 (×2 milestones) | - | Staff output +3% | - | dean |
| international_campus | building | €900,000 | ×1.15 | rep 4 (×2 milestones) | 1200 | Student attraction +10% | - | vice rector |
| ai_research_center | building | €8,000,000 | ×1.15 | KP 900 (×2 milestones) | - | - | - | vice rector |
| rectors_office | building | €400,000,000 | ×1.15 | - | - | All production +25% | 5 | rector |
| mega_dome | building | €2,500,000,000 | ×1.15 | rep 60 (×2 milestones) | 15000 | - | - | rector |
| teaching_assistant | staff | €20 | ×1.15 | € 0.1, KP 0.2 (×2 milestones) | - | - | - | student representative |
| lecturer | staff | €110 | ×1.15 | KP 1, rep 0.02 (×2 milestones) | - | - | - | student representative |
| secretary | staff | €600 | ×1.15 | € 3 (×2 milestones) | - | - | - | student representative |
| professor | staff | €4,500 | ×1.15 | KP 12, rep 0.15 (×2 milestones) | - | - | - | department coordinator |
| it_admin | staff | €16,000 | ×1.15 | KP 5 (×2 milestones) | - | Computer lab output +15% | - | department coordinator |
| erasmus_coordinator | staff | €70,000 | ×1.15 | rep 0.6 (×2 milestones) | - | Student attraction +8% | - | dean |
| vice_dean | staff | €280,000 | ×1.15 | € 120 (×2 milestones) | - | - | - | dean |
| ai_professor | staff | €20,000,000 | ×1.15 | KP 1500 (×2 milestones) | - | - | - | vice rector |
| fist | faculty | €6,000 + 600 KP | ×4.0 | - | 60 | Computer lab output +25%; AI output +25%; Knowledge production +5% | 5 | department coordinator |
| economics | faculty | €9,000 + 400 KP | ×4.0 | - | 60 | Budget production +20% | 5 | department coordinator |
| applied_sciences | faculty | €25,000 + 2,500 KP | ×4.0 | - | 60 | Knowledge production +20% | 5 | dean |
| arts | faculty | €35,000 + 2,000 KP | ×4.0 | rep 1.5 | 60 | Reputation gain +20% | 5 | dean |
| international_relations | faculty | €1,000,000 + 150,000 KP | ×4.0 | - | 500 | Student attraction +25% | 5 | vice rector |
| rubber_stamp | research | €200 + 40 KP | flat | - | - | Click power x2 | 1 | student representative |
| triplicate_forms | research | €2,500 + 400 KP | flat | - | - | Admin Office output x2 | 1 | student representative + rubber_stamp |
| digital_signature | research | €30,000 + 5,000 KP | flat | - | - | Clicks also earn 5% of your €/s | 1 | department coordinator + triplicate_forms |
| meeting_about_meetings | research | €3,000,000 + 500,000 KP | flat | - | - | Vice Dean output x2; Secretary output x2 | 1 | dean + digital_signature |
| double_espresso | research | €600 + 100 KP | flat | - | - | Coffee Machine output x2 | 1 | student representative |
| free_refills | research | €12,000 + 2,500 KP | flat | - | - | Staff output x1.5 | 1 | student representative + double_espresso |
| caffeine_iv | research | €5,000,000 + 1,000,000 KP | flat | - | - | All production x1.25 | 1 | vice rector + free_refills |
| office_hours | research | €350 + 80 KP | flat | - | - | Lecturer output x2; Teaching Assistant output x2 | 1 | student representative |
| peer_review | research | €18,000 + 3,000 KP | flat | - | - | Professor output x2 | 1 | department coordinator + office_hours |
| exam_retake_season | research | €60,000 + 8,000 KP | flat | - | - | Exam Factory output x3 | 1 | department coordinator + peer_review |
| tenure_track | research | €30,000,000 + 5,000,000 KP | flat | - | - | Staff output x2 | 1 | vice rector + exam_retake_season |
| campus_wifi | research | €6,000 + 1,000 KP | flat | - | - | Computer lab output x1.5 | 1 | department coordinator |
| moodle_plugin | research | €45,000 + 10,000 KP | flat | - | - | Knowledge production +25% | 1 | department coordinator + campus_wifi |
| plagiarism_theater | research | €250,000 + 50,000 KP | flat | - | - | Reputation gain +50% | 1 | dean + moodle_plugin |
| quantum_attendance | research | €60,000,000 + 20,000,000 KP | flat | - | - | Student attraction +100%; AI output x2 | 1 | vice rector + plagiarism_theater |
| open_day_pizza | research | €1,000 + 150 KP | flat | - | - | Student attraction +50% | 1 | student representative |
| viral_reels | research | €25,000 + 4,000 KP | flat | - | - | Reputation gain +30%; Student attraction +30% | 1 | department coordinator + open_day_pizza |
| glossy_brochure | research | €8,000,000 + 1,500,000 KP | flat | - | - | Reputation gain x2 | 1 | dean + viral_reels |
