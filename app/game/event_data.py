"""The actual random events. Fictional, humorous, and hopefully relatable."""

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
        title="A Professor Has Disappeared",
        description=(
            "Last seen heading to a 'quick' conference abroad. Office hours are cancelled "
            "until further notice. Staff output -40%."
        ),
        icon="🕵️",
        condition=_has_staff,
        effect=Effect(modifiers=(ModifierSpec("tag:staff", 0.6, 150, "Missing professor"),)),
        choices=(
            EventChoice(
                "substitute",
                "Hire a substitute",
                "Costs money, restores staff productivity immediately.",
                Effect(
                    message="The substitute reads the old slides out loud. Nobody notices.",
                    clear_event_modifiers=True,
                ),
                cost_seconds=45,
                min_cost=25,
            ),
            EventChoice(
                "wait",
                "Wait it out",
                "They will be back. Probably.",
                Effect(message="The professor returns with a tan and three 'research ideas'."),
            ),
        ),
        default_choice="wait",
    )
)

EVENTS.register(
    EventDefinition(
        key="student_protest",
        title="Students Started a Protest",
        description=(
            "The cafeteria raised the price of coffee by 10 cents. Banners have been painted. "
            "Student attraction is halved while the protest lasts."
        ),
        icon="📢",
        weight=1.2,
        condition=lambda s: s.wallet.students >= 15,
        effect=Effect(modifiers=(ModifierSpec("attraction", 0.5, 150, "Student protest"),)),
        choices=(
            EventChoice(
                "pizza",
                "Free pizza for everyone",
                "Expensive, but nobody protests with a mouth full of pizza.",
                Effect(
                    message="The protest became a pizza party. Reputation up!",
                    reputation=1,
                    reputation_fraction=0.05,
                    clear_event_modifiers=True,
                ),
                cost_seconds=60,
                min_cost=40,
            ),
            EventChoice(
                "committee",
                "Form a committee to discuss it",
                "Free. The committee will report back in 2031.",
                Effect(
                    message="The committee formed a sub-committee. Students are unimpressed.",
                    reputation_fraction=-0.03,
                ),
            ),
            EventChoice(
                "ignore",
                "Pretend nothing is happening",
                "Close the blinds and approve more documents.",
                Effect(
                    message="Some students transferred out of spite. Reputation took a hit.",
                    reputation_fraction=-0.08,
                    students_fraction=-0.05,
                ),
            ),
        ),
        default_choice="ignore",
    )
)

EVENTS.register(
    EventDefinition(
        key="exam_postponed",
        title="The Exam Was Postponed!",
        description=(
            "Due to 'technical reasons' the exam moved to next week. Students celebrate and "
            "applications rise, but nobody is studying anymore."
        ),
        icon="🎉",
        effect=Effect(
            message="Happiness +50% attraction, -20% knowledge for 90 seconds.",
            modifiers=(
                ModifierSpec("attraction", 1.5, 90, "Postponed exam joy"),
                ModifierSpec("knowledge", 0.8, 90, "Nobody is studying"),
            ),
        ),
    )
)

EVENTS.register(
    EventDefinition(
        key="internet_down",
        title="The Internet Stopped Working",
        description=(
            "Somebody unplugged the router to charge their phone. "
            "Computer laboratories produce nothing."
        ),
        icon="📵",
        condition=lambda s: s.level("computer_lab") + s.level("ai_research_center") > 0,
        effect=Effect(modifiers=(ModifierSpec("tag:lab", 0.0, 120, "No internet"),)),
        choices=(
            EventChoice(
                "restart",
                "Turn it off and on again",
                "Free. Works about half of the time.",
                Effect(
                    message="It worked! The IT department is shocked.", clear_event_modifiers=True
                ),
                success_chance=0.5,
                failure=Effect(message="It did not work. It never works."),
            ),
            EventChoice(
                "pay_it",
                "Pay for emergency IT support",
                "Guaranteed fix. Comes with a 40-minute lecture about cables.",
                Effect(
                    message="The cable is back in the router. Labs are online.",
                    clear_event_modifiers=True,
                ),
                cost_seconds=30,
                min_cost=100,
            ),
            EventChoice(
                "books",
                "Read actual books instead",
                "Free. Gain a little knowledge the old-fashioned way.",
                Effect(
                    message="Someone found the library. Small knowledge boost.",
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
        title="Everyone Remembered the Deadline",
        description="It was yesterday. Administrative activity has reached critical mass.",
        icon="🚨",
        effect=Effect(
            message="Clicks x3 and budget x1.5 for 45 seconds. Click fast!",
            modifiers=(
                ModifierSpec("click", 3.0, 45, "Deadline panic"),
                ModifierSpec("budget", 1.5, 45, "Late fees"),
            ),
        ),
    )
)

EVENTS.register(
    EventDefinition(
        key="rector_coffee",
        title="The Rector Bought Another Coffee Machine",
        description=(
            "It has 47 buttons. Nobody knows what button 23 does. "
            "It cost 5% of the budget, but productivity is up."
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
        title="An AI Professor Was Hired (Temporarily)",
        description=(
            "It graded 4,000 essays in a minute and gave everyone a 9.7. Knowledge x3 for a "
            "while... and bizarre events are now more likely."
        ),
        icon="🤖",
        weight=0.6,
        condition=_rank_at_least(RankId.DEPARTMENT_COORDINATOR),
        effect=Effect(
            message="Knowledge x3 for 90 seconds.",
            modifiers=(ModifierSpec("knowledge", 3.0, 90, "AI grading spree"),),
        ),
    )
)

EVENTS.register(
    EventDefinition(
        key="ai_paper",
        title="The AI Published a Paper Co-Authored by the Coffee Machine",
        description=(
            "Title: 'On the Thermodynamics of Espresso-Driven Pedagogy'. "
            "It is somehow being cited already."
        ),
        icon="📰",
        weight=0.2,
        weight_bonus=_ai_weirdness,
        condition=_ai_present,
        choices=(
            EventChoice(
                "take_credit",
                "Take credit for it",
                "60% chance of a big reputation boost, 40% chance reviewers notice the stains.",
                Effect(
                    message="Featured on the cover of a journal! Reputation +15%.",
                    reputation_fraction=0.15,
                ),
                success_chance=0.6,
                failure=Effect(
                    message="Reviewers noticed the coffee stains. Reputation -5%.",
                    reputation_fraction=-0.05,
                ),
            ),
            EventChoice(
                "retract",
                "Retract it politely",
                "Safe. The coffee machine is disappointed.",
                Effect(message="Retracted. You learned something anyway.", knowledge_seconds=30),
            ),
        ),
        default_choice="retract",
    )
)

EVENTS.register(
    EventDefinition(
        key="accreditation_visit",
        title="Accreditation Committee Visit",
        description=(
            "Inspectors arrive in 10 minutes. The projector in room 3 has been "
            "'temporarily' broken since 2019."
        ),
        icon="📋",
        condition=_rank_at_least(RankId.DEPARTMENT_COORDINATOR),
        choices=(
            EventChoice(
                "renovate",
                "Emergency renovation",
                "Paint everything. Even the things that should not be painted.",
                Effect(
                    message="The inspectors loved the fresh paint smell. Reputation +10%.",
                    reputation=2,
                    reputation_fraction=0.10,
                ),
                cost_seconds=90,
                min_cost=150,
            ),
            EventChoice(
                "poster",
                "Hide the broken stuff behind a poster",
                "Free. 50% chance nobody looks behind the poster.",
                Effect(
                    message="Nobody looked behind the poster. Reputation +3%.",
                    reputation_fraction=0.03,
                ),
                success_chance=0.5,
                failure=Effect(
                    message="An inspector looked behind the poster. Reputation -10%.",
                    reputation_fraction=-0.10,
                ),
            ),
            EventChoice(
                "hope",
                "Hope for the best",
                "A classic strategy.",
                Effect(
                    message="The report says 'room for improvement'. Reputation -6%.",
                    reputation_fraction=-0.06,
                ),
            ),
        ),
        default_choice="hope",
    )
)

EVENTS.register(
    EventDefinition(
        key="wifi_password",
        title="The Wi-Fi Password Was Changed",
        description=(
            "The new password is on a sticky note in an office that is always locked. "
            "Knowledge -30% for 60 seconds."
        ),
        icon="🔒",
        effect=Effect(modifiers=(ModifierSpec("knowledge", 0.7, 60, "No Wi-Fi password"),)),
    )
)

EVENTS.register(
    EventDefinition(
        key="printer_jam",
        title="The Printer Is Jammed (Again)",
        description="It is not out of paper. It is out of patience. Click power halved.",
        icon="🖨️",
        effect=Effect(modifiers=(ModifierSpec("click", 0.5, 90, "Jammed printer"),)),
        choices=(
            EventChoice(
                "kick",
                "Kick it",
                "Free. Works 60% of the time, every time.",
                Effect(message="A perfect kick. The printer purrs.", clear_event_modifiers=True),
                success_chance=0.6,
                failure=Effect(message="The printer is now jammed AND offended."),
            ),
            EventChoice(
                "technician",
                "Call the printer technician",
                "Guaranteed fix, eventually.",
                Effect(
                    message="Fixed. The technician also fixed your posture.",
                    clear_event_modifiers=True,
                ),
                cost_seconds=20,
                min_cost=15,
            ),
            EventChoice(
                "by_hand",
                "Approve documents by hand",
                "Free. Slow. Character building.",
                Effect(message="Your handwriting is now legally a font."),
            ),
        ),
        default_choice="by_hand",
    )
)

EVENTS.register(
    EventDefinition(
        key="erasmus_wave",
        title="Erasmus Students Have Arrived",
        description="They brought enthusiasm, accents and zero idea where the classrooms are.",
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
        title="Someone Lost the Stamped Documents",
        description="All 300 copies. In triplicate. The originals were the copies.",
        icon="🗃️",
        choices=(
            EventChoice(
                "redo",
                "Redo all the paperwork",
                "Free, but click power is halved for two minutes.",
                Effect(
                    message="The paperwork is redone. Your stamp hand needs a vacation.",
                    modifiers=(ModifierSpec("click", 0.5, 120, "Redoing paperwork"),),
                ),
            ),
            EventChoice(
                "blame_intern",
                "Blame the intern",
                "Free. There is no intern. People will notice.",
                Effect(
                    message="The intern did not exist. Reputation -2%.", reputation_fraction=-0.02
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
        description="A lecturer's chalk-throwing technique has 3 million views.",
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
        description="After 214 pages of forms, the Ministry of Fictional Funding said yes.",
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
        title="The Heating Broke in January",
        description="Students are taking notes in gloves. The ink froze.",
        icon="🥶",
        condition=lambda s: s.wallet.students >= 10,
        choices=(
            EventChoice(
                "repair",
                "Repair it right now",
                "Costs money. Everyone stays warm and happy.",
                Effect(message="Warm again. Someone already complains it's too hot."),
                cost_seconds=60,
                min_cost=30,
            ),
            EventChoice(
                "blankets",
                "Hand out blankets",
                "Free. Fewer students want to enroll for two minutes.",
                Effect(
                    message="Lectures now look like a sleepover.",
                    modifiers=(ModifierSpec("attraction", 0.7, 120, "Cold classrooms"),),
                ),
            ),
            EventChoice(
                "online",
                "Move lectures online",
                "Free. Cameras off, knowledge -20% for two minutes.",
                Effect(
                    message="Every lecture now starts with 'can you hear me?'.",
                    modifiers=(ModifierSpec("knowledge", 0.8, 120, "Online lectures"),),
                ),
            ),
        ),
        default_choice="blankets",
    )
)
