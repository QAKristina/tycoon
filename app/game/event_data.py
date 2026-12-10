"""The random events. Fictional, realistic and kind: everyday campus situations,
never jokes at the expense of staff, students or the administration."""

from collections.abc import Callable

from app.domain.enums import RankId
from app.domain.models import GameState
from app.game.events import Effect, EventChoice, EventDefinition, EventRegistry, ModifierSpec

EVENTS = EventRegistry()


def _rank_at_least(rank: RankId) -> Callable[[GameState], bool]:
    def condition(state: GameState) -> bool:
        return state.rank.order >= rank.order

    return condition


def _has_staff(state: GameState) -> bool:
    return state.level("lecturer") + state.level("professor") > 0


def _ai_weirdness(state: GameState) -> float:
    """Every AI-related event or AI professor makes bizarre events more likely."""
    return 0.5 * state.stats.event_counts.get("ai_professor_hired", 0) + 0.3 * state.level(
        "ai_professor"
    )


def _ai_present(state: GameState) -> bool:
    return _ai_weirdness(state) > 0


EVENTS.register(
    EventDefinition(
        key="professor_disappeared",
        title="A Professor Is Away at a Conference",
        description=(
            "An unexpected invitation to speak abroad. Some classes need cover this week. "
            "Staff output -40%."
        ),
        icon="🕵️",
        condition=_has_staff,
        effect=Effect(modifiers=(ModifierSpec("tag:staff", 0.6, 150, "Missing professor"),)),
        choices=(
            EventChoice(
                "substitute",
                "Invite a guest lecturer",
                "Costs money, classes continue as planned.",
                Effect(
                    message="The guest lecturer was a hit. Classes are back on track.",
                    clear_event_modifiers=True,
                ),
                cost_seconds=45,
                min_cost=25,
            ),
            EventChoice(
                "wait",
                "Reschedule the classes",
                "Free. Some classes move to next week.",
                Effect(message="The professor is back with new ideas for joint research."),
            ),
        ),
        default_choice="wait",
    )
)

EVENTS.register(
    EventDefinition(
        key="student_protest",
        title="Students Ask for Lower Cafeteria Prices",
        description=(
            "The student council has collected signatures about cafeteria prices. Until it "
            "is settled, fewer new students apply (attraction halved)."
        ),
        icon="📢",
        weight=1.2,
        condition=lambda s: s.wallet.students >= 15,
        effect=Effect(modifiers=(ModifierSpec("attraction", 0.5, 150, "Student protest"),)),
        choices=(
            EventChoice(
                "council",
                "Meet the council and subsidise prices",
                "Costs money. A fair deal, agreed together.",
                Effect(
                    message="Agreement reached with the student council. Reputation up!",
                    reputation=1,
                    reputation_fraction=0.05,
                    clear_event_modifiers=True,
                ),
                cost_seconds=60,
                min_cost=40,
            ),
            EventChoice(
                "working_group",
                "Set up a working group",
                "Free. A proposal is expected next month.",
                Effect(
                    message="The working group has started. Some students hoped for more.",
                    reputation_fraction=-0.03,
                ),
            ),
            EventChoice(
                "postpone",
                "Postpone the discussion",
                "Free, but the issue stays open.",
                Effect(
                    message="Some applicants chose other universities. Reputation took a hit.",
                    reputation_fraction=-0.08,
                    students_fraction=-0.05,
                ),
            ),
        ),
        default_choice="postpone",
    )
)

EVENTS.register(
    EventDefinition(
        key="exam_postponed",
        title="An Exam Was Rescheduled",
        description=(
            "A room booking overlap moved an exam to next week. Students welcome the extra "
            "time, but study a little less this week."
        ),
        icon="🎉",
        effect=Effect(
            message="+50% student attraction, -20% knowledge for 90 seconds.",
            modifiers=(
                ModifierSpec("attraction", 1.5, 90, "Extra study time"),
                ModifierSpec("knowledge", 0.8, 90, "Relaxed study week"),
            ),
        ),
    )
)

EVENTS.register(
    EventDefinition(
        key="internet_down",
        title="Campus Network Outage",
        description=(
            "A network switch failed in the main building. "
            "Computer laboratories are offline until it is fixed."
        ),
        icon="📵",
        condition=lambda s: s.level("computer_lab") + s.level("ai_research_center") > 0,
        effect=Effect(modifiers=(ModifierSpec("tag:lab", 0.0, 120, "Network outage"),)),
        choices=(
            EventChoice(
                "restart",
                "Restart the equipment",
                "Free. Works about half of the time.",
                Effect(
                    message="The restart worked. Labs are back online.", clear_event_modifiers=True
                ),
                success_chance=0.5,
                failure=Effect(message="The restart did not help. IT is still on it."),
            ),
            EventChoice(
                "pay_it",
                "Call emergency IT support",
                "Costs money. Guaranteed fix.",
                Effect(
                    message="The faulty switch was replaced. Labs are online.",
                    clear_event_modifiers=True,
                ),
                cost_seconds=30,
                min_cost=100,
            ),
            EventChoice(
                "books",
                "Use the library meanwhile",
                "Free. A little knowledge, the classic way.",
                Effect(
                    message="Students moved to the library. Small knowledge boost.",
                    knowledge_seconds=20,
                ),
            ),
        ),
        default_choice="books",
    )
)

EVENTS.register(
    EventDefinition(
        key="deadline_panic",
        title="Enrolment Week",
        description="Applications arrive all at once. The student office is busier than ever.",
        icon="🚨",
        effect=Effect(
            message="Clicks x3 and budget x1.5 for 45 seconds. Click fast!",
            modifiers=(
                ModifierSpec("click", 3.0, 45, "Enrolment week"),
                ModifierSpec("budget", 1.5, 45, "Enrolment fees"),
            ),
        ),
    )
)

EVENTS.register(
    EventDefinition(
        key="rector_coffee",
        title="A New Coffee Machine for the Staff Room",
        description=(
            "The staff room got a new coffee machine. "
            "It cost 5% of the budget, and everyone is a little more productive."
        ),
        icon="☕",
        condition=lambda s: s.wallet.budget >= 50,
        effect=Effect(
            message="+1 Coffee Machine, -5% budget, +10% all production for 60 seconds.",
            budget_fraction=-0.05,
            grant_item="coffee_machine",
            modifiers=(ModifierSpec("all", 1.1, 60, "Fresh coffee"),),
        ),
    )
)

EVENTS.register(
    EventDefinition(
        key="ai_professor_hired",
        title="An AI Teaching Assistant Is Piloted",
        description=(
            "A pilot AI assistant helps lecturers give feedback on essays much faster. "
            "Knowledge x3 for a while, and more AI-related events may follow."
        ),
        icon="🤖",
        weight=0.6,
        condition=_rank_at_least(RankId.DEPARTMENT_COORDINATOR),
        effect=Effect(
            message="Knowledge x3 for 90 seconds.",
            modifiers=(ModifierSpec("knowledge", 3.0, 90, "AI feedback pilot"),),
        ),
    )
)

EVENTS.register(
    EventDefinition(
        key="ai_paper",
        title="An AI-Assisted Research Paper Is Ready",
        description=(
            "Researchers used the AI assistant to help draft a paper on study habits. "
            "How should it be submitted?"
        ),
        icon="📰",
        weight=0.2,
        weight_bonus=_ai_weirdness,
        condition=_ai_present,
        choices=(
            EventChoice(
                "disclose_ai",
                "Submit it with full AI disclosure",
                "60% chance of acceptance in a good journal.",
                Effect(
                    message="Accepted, and praised for transparent AI use! Reputation +15%.",
                    reputation_fraction=0.15,
                ),
                success_chance=0.6,
                failure=Effect(
                    message="Rejected for now: reviewers asked for more data. Reputation -5%.",
                    reputation_fraction=-0.05,
                ),
            ),
            EventChoice(
                "revise",
                "Revise it further before submitting",
                "Safe. More work, more learning.",
                Effect(
                    message="The team improved the paper. Knowledge gained.", knowledge_seconds=30
                ),
            ),
        ),
        default_choice="revise",
    )
)

EVENTS.register(
    EventDefinition(
        key="accreditation_visit",
        title="Accreditation Committee Visit",
        description=(
            "Reviewers arrive next week. A few lecture rooms still need "
            "small repairs and new equipment."
        ),
        icon="📋",
        condition=_rank_at_least(RankId.DEPARTMENT_COORDINATOR),
        choices=(
            EventChoice(
                "renovate",
                "Fix everything before the visit",
                "Costs money. Rooms and equipment in top shape.",
                Effect(
                    message="The committee praised the facilities. Reputation +10%.",
                    reputation=2,
                    reputation_fraction=0.10,
                ),
                cost_seconds=90,
                min_cost=150,
            ),
            EventChoice(
                "improvement_plan",
                "Present an improvement plan",
                "Free. 50% chance the committee accepts the plan as it is.",
                Effect(
                    message="The committee appreciated the honest plan. Reputation +3%.",
                    reputation_fraction=0.03,
                ),
                success_chance=0.5,
                failure=Effect(
                    message="The committee asked for a follow-up visit. Reputation -5%.",
                    reputation_fraction=-0.05,
                ),
            ),
            EventChoice(
                "as_usual",
                "Proceed as usual",
                "Free. No special preparation.",
                Effect(
                    message="The report lists several recommendations. Reputation -6%.",
                    reputation_fraction=-0.06,
                ),
            ),
        ),
        default_choice="as_usual",
    )
)

EVENTS.register(
    EventDefinition(
        key="wifi_password",
        title="Wi-Fi Security Update",
        description=(
            "The campus Wi-Fi was updated for better security, and every device must log in "
            "again. Knowledge -30% for 60 seconds."
        ),
        icon="🔒",
        effect=Effect(modifiers=(ModifierSpec("knowledge", 0.7, 60, "Wi-Fi re-login"),)),
    )
)

EVENTS.register(
    EventDefinition(
        key="printer_jam",
        title="Office Printer Needs Maintenance",
        description="The office printer is due for service. Paperwork is slower (clicks x0.5).",
        icon="🖨️",
        effect=Effect(modifiers=(ModifierSpec("click", 0.5, 90, "Printer maintenance"),)),
        choices=(
            EventChoice(
                "clear_jam",
                "Clear the paper tray yourself",
                "Free. Works 60% of the time.",
                Effect(
                    message="Paper jam cleared. Printing works again.", clear_event_modifiers=True
                ),
                success_chance=0.6,
                failure=Effect(message="Still not printing. It needs a technician."),
            ),
            EventChoice(
                "technician",
                "Call the technician",
                "Costs money. Guaranteed fix.",
                Effect(
                    message="Serviced and working like new.",
                    clear_event_modifiers=True,
                ),
                cost_seconds=20,
                min_cost=15,
            ),
            EventChoice(
                "digital",
                "Switch to digital signatures for now",
                "Free. A little slower today.",
                Effect(message="Documents are signed digitally until the printer is back."),
            ),
        ),
        default_choice="digital",
    )
)

EVENTS.register(
    EventDefinition(
        key="erasmus_wave",
        title="Exchange Students Have Arrived",
        description="A new group of Erasmus+ exchange students joined this semester. Welcome!",
        icon="🌍",
        condition=_rank_at_least(RankId.DEPARTMENT_COORDINATOR),
        effect=Effect(
            message="+10% students (if you have seats) and +2 reputation.",
            students_fraction=0.10,
            reputation=2,
        ),
    )
)

EVENTS.register(
    EventDefinition(
        key="lost_documents",
        title="Signed Documents Were Misfiled",
        description="A batch of signed forms ended up in the wrong archive box.",
        icon="🗃️",
        choices=(
            EventChoice(
                "redo",
                "Re-issue the documents",
                "Free, but click power is halved for two minutes.",
                Effect(
                    message="All documents were re-issued. A busy afternoon in the office.",
                    modifiers=(ModifierSpec("click", 0.5, 120, "Redoing paperwork"),),
                ),
            ),
            EventChoice(
                "search_archive",
                "Search the archive",
                "Free, but some students wait for their certificates.",
                Effect(
                    message="Found them, a few days late. Reputation -2%.",
                    reputation_fraction=-0.02,
                ),
            ),
        ),
        default_choice="redo",
    )
)

EVENTS.register(
    EventDefinition(
        key="viral_lecture",
        title="A Lecture Went Viral",
        description="A lecturer's clear explanation of a hard topic has 3 million views.",
        icon="🎬",
        condition=lambda s: s.level("lecturer") > 0,
        effect=Effect(
            message="Reputation +5% and student attraction x1.5 for two minutes.",
            reputation=1,
            reputation_fraction=0.05,
            modifiers=(ModifierSpec("attraction", 1.5, 120, "Viral lecture"),),
        ),
    )
)

EVENTS.register(
    EventDefinition(
        key="grant_awarded",
        title="Research Grant Approved!",
        description="A research proposal from your staff was funded by a (fictional) science fund.",
        icon="💶",
        weight=0.8,
        effect=Effect(
            message="Received 2 minutes of budget and 1 minute of knowledge production.",
            budget_seconds=120,
            knowledge_seconds=60,
        ),
    )
)

EVENTS.register(
    EventDefinition(
        key="heating_broken",
        title="Heating Problem in January",
        description="The heating in one building failed during a cold week.",
        icon="🥶",
        condition=lambda s: s.wallet.students >= 10,
        choices=(
            EventChoice(
                "repair",
                "Repair it right now",
                "Costs money. Everyone stays warm.",
                Effect(message="Repaired. The building is warm again."),
                cost_seconds=60,
                min_cost=30,
            ),
            EventChoice(
                "blankets",
                "Move classes to warmer rooms",
                "Free. Crowded rooms: fewer applicants for two minutes.",
                Effect(
                    message="Classes moved to other buildings until the repair.",
                    modifiers=(ModifierSpec("attraction", 0.7, 120, "Cold classrooms"),),
                ),
            ),
            EventChoice(
                "online",
                "Move lectures online",
                "Free. Knowledge -20% for two minutes.",
                Effect(
                    message="Lectures run online until the repair.",
                    modifiers=(ModifierSpec("knowledge", 0.8, 120, "Online lectures"),),
                ),
            ),
        ),
        default_choice="blankets",
    )
)
