"""Game content: every building, staff member, faculty and research upgrade.

This is plain data. ``ItemFactory`` turns each dict into a typed ``CatalogItem``.
All numbers are fictional balancing values, not real university data.

Bonus tuples are ``(target, amount, mode)``; see ``BonusSpec`` for the targets.
"""

from typing import Any

from app.game.economy import ExponentialCost

DC = "department_coordinator"
DEAN = "dean"
VR = "vice_rector"
RECTOR = "rector"

BUILDINGS: list[dict[str, Any]] = [
    {
        "id": "small_classroom",
        "name": "Small Classroom",
        "icon": "🏫",
        "description": "Twelve chairs, eleven of which wobble. The projector works on Tuesdays.",
        "cost": {"budget": 15},
        "production": {"knowledge": 0.3},
        "capacity": 8,
    },
    {
        "id": "coffee_machine",
        "name": "Coffee Machine",
        "icon": "☕",
        "description": "The true engine of academia. Accepts coins, returns hope.",
        "cost": {"budget": 75},
        "bonuses": [("all", 0.02, "add")],
        "tags": ["coffee"],
        "max_level": 25,
        "cost_strategy": ExponentialCost(1.3),  # caffeine gets expensive fast
    },
    {
        "id": "admin_office",
        "name": "Administration Office",
        "icon": "🗂️",
        "description": "Processes forms about processing forms. Open 10:00-10:15.",
        "cost": {"budget": 150},
        "production": {"budget": 1.2},
    },
    {
        "id": "library",
        "name": "Library",
        "icon": "📚",
        "description": "Quiet zone. Mostly used for charging phones and napping.",
        "cost": {"budget": 900},
        "production": {"knowledge": 4, "reputation": 0.05},
        "capacity": 20,
    },
    {
        "id": "exam_factory",
        "name": "Examination Factory",
        "icon": "📝",
        "description": "Retake fees are the most renewable resource known to science.",
        "cost": {"budget": 3_500},
        "production": {"budget": 9},
        "required_rank": DC,
    },
    {
        "id": "computer_lab",
        "name": "Computer Laboratory",
        "icon": "💻",
        "description": "Thirty computers. Twenty-nine need an update. One has Minesweeper.",
        "cost": {"budget": 10_000},
        "production": {"knowledge": 22},
        "capacity": 30,
        "tags": ["lab"],
        "required_rank": DC,
    },
    {
        "id": "lecture_hall",
        "name": "Grand Lecture Hall",
        "icon": "🏛️",
        "description": "The acoustics are perfect - for the people talking in the back row.",
        "cost": {"budget": 30_000},
        "production": {"reputation": 0.5},
        "capacity": 150,
        "required_rank": DEAN,
    },
    {
        "id": "auto_grading",
        "name": "Automatic Grading System",
        "icon": "🤖",
        "description": "Grades exams by weight. Heavier exams get better grades.",
        "cost": {"budget": 150_000},
        "production": {"budget": 45},
        "bonuses": [("tag:staff", 0.03, "add")],
        "required_rank": DEAN,
    },
    {
        "id": "international_campus",
        "name": "International Campus",
        "icon": "🌍",
        "description": "Same university, but with a fancier coffee menu and more flags.",
        "cost": {"budget": 900_000},  # was 1.5M; lowered after the HPC balance sweep
        "production": {"reputation": 4},
        "capacity": 1_200,
        "bonuses": [("attraction", 0.10, "add")],
        "required_rank": VR,
    },
    {
        "id": "ai_research_center",
        "name": "AI Research Center",
        "icon": "🧠",
        "description": "Researches AI. The AI researches the researchers. Everyone publishes.",
        "cost": {"budget": 8_000_000},
        "production": {"knowledge": 900},
        "tags": ["lab", "ai"],
        "required_rank": VR,
    },
    {
        "id": "rectors_office",
        "name": "Rector's Office",
        "icon": "👑",
        "description": "Comes with a chair that spins dramatically when visitors enter.",
        "cost": {"budget": 400_000_000},
        "bonuses": [("all", 0.25, "add")],
        "max_level": 5,
        "required_rank": RECTOR,
    },
    {
        "id": "mega_dome",
        "name": "Campus Mega-Dome",
        "icon": "🏟️",
        "description": "Fits 15,000 students. Wi-Fi reaches 12 of them.",
        "cost": {"budget": 2_500_000_000},
        "production": {"reputation": 60},
        "capacity": 15_000,
        "required_rank": RECTOR,
    },
]

STAFF: list[dict[str, Any]] = [
    {
        "id": "teaching_assistant",
        "name": "Teaching Assistant",
        "icon": "🧑‍🏫",
        "description": "Runs on instant noodles, hope and a 0.2 FTE contract.",
        "cost": {"budget": 20},
        "production": {"knowledge": 0.2, "budget": 0.1},
    },
    {
        "id": "lecturer",
        "name": "Lecturer",
        "icon": "👩‍🏫",
        "description": "Has the same slides since 2009. They are still good, actually.",
        "cost": {"budget": 110},
        "production": {"knowledge": 1.0, "reputation": 0.02},
    },
    {
        "id": "secretary",
        "name": "Faculty Secretary",
        "icon": "🗃️",
        "description": "Knows where every stamp is. Will not tell you.",
        "cost": {"budget": 600},
        "production": {"budget": 3},
        "click_power": 1,
    },
    {
        "id": "professor",
        "name": "Professor",
        "icon": "🎓",
        "description": "Answers every question with 'it depends'. Is always right.",
        "cost": {"budget": 4_500},
        "production": {"knowledge": 12, "reputation": 0.15},
        "required_rank": DC,
    },
    {
        "id": "it_admin",
        "name": "IT Administrator",
        "icon": "🛠️",
        "description": "Did you try turning the university off and on again?",
        "cost": {"budget": 16_000},
        "production": {"knowledge": 5},
        "bonuses": [("tag:lab", 0.15, "add")],
        "required_rank": DC,
    },
    {
        "id": "erasmus_coordinator",
        "name": "Erasmus Coordinator",
        "icon": "✈️",
        "description": "Speaks seven languages, all of them fluently in 'paperwork'.",
        "cost": {"budget": 70_000},
        "production": {"reputation": 0.6},
        "bonuses": [("attraction", 0.08, "add")],
        "required_rank": DEAN,
    },
    {
        "id": "vice_dean",
        "name": "Vice-Dean for Meetings",
        "icon": "📅",
        "description": "Schedules a meeting to plan the agenda of the next meeting.",
        "cost": {"budget": 280_000},
        "production": {"budget": 120},
        "click_power": 10,
        "required_rank": DEAN,
    },
    {
        "id": "ai_professor",
        "name": "AI Professor (Beta)",
        "icon": "🦾",
        "description": "Never sleeps, never forgets, occasionally hallucinates a new theorem.",
        "cost": {"budget": 20_000_000},
        "production": {"knowledge": 1_500},
        "tags": ["ai"],
        "required_rank": VR,
    },
]

FACULTIES: list[dict[str, Any]] = [
    {
        "id": "fist",
        "name": "Faculty of Information Systems and Technologies",
        "icon": "💾",
        "description": "Where every problem is solved by adding another framework.",
        "cost": {"budget": 6_000, "knowledge": 600},
        "capacity": 60,
        "bonuses": [("tag:lab", 0.25, "add"), ("tag:ai", 0.25, "add"), ("knowledge", 0.05, "add")],
        "required_rank": DC,
    },
    {
        "id": "economics",
        "name": "Faculty of Economics",
        "icon": "📈",
        "description": "Predicted 9 of the last 3 budget crises.",
        "cost": {"budget": 9_000, "knowledge": 400},
        "capacity": 60,
        "bonuses": [("budget", 0.20, "add")],
        "required_rank": DC,
    },
    {
        "id": "applied_sciences",
        "name": "Faculty of Applied Sciences",
        "icon": "🔬",
        "description": "Applies science. Occasionally to the coffee machine.",
        "cost": {"budget": 25_000, "knowledge": 2_500},
        "capacity": 60,
        "bonuses": [("knowledge", 0.20, "add")],
        "required_rank": DEAN,
    },
    {
        "id": "arts",
        "name": "Faculty of Arts",
        "icon": "🎨",
        "description": "Turned the broken projector into an award-winning installation.",
        "cost": {"budget": 35_000, "knowledge": 2_000},
        "production": {"reputation": 1.5},
        "capacity": 60,
        "bonuses": [("reputation", 0.20, "add")],
        "required_rank": DEAN,
    },
    {
        "id": "international_relations",
        "name": "Faculty of International Relations",
        "icon": "🤝",
        "description": "Negotiated a peace treaty between the cafeteria and the library.",
        "cost": {"budget": 1_000_000, "knowledge": 150_000},
        "capacity": 500,
        "bonuses": [("attraction", 0.25, "add")],
        "required_rank": VR,
    },
]


def _research(
    branch: str, items: list[tuple[str, str, str, str, int, int, list[Any], str | None]]
) -> list[dict[str, Any]]:
    """Build a linear research branch: each upgrade requires the previous one."""
    specs: list[dict[str, Any]] = []
    previous: str | None = None
    for item_id, name, icon, description, budget, knowledge, bonuses, rank in items:
        spec: dict[str, Any] = {
            "id": item_id,
            "name": name,
            "icon": icon,
            "description": description,
            "cost": {"budget": budget, "knowledge": knowledge},
            "bonuses": bonuses,
            "branch": branch,
            "requires": previous,
        }
        if rank:
            spec["required_rank"] = rank
        specs.append(spec)
        previous = item_id
    return specs


RESEARCH: list[dict[str, Any]] = [
    *_research(
        "Bureaucracy",
        [
            (
                "rubber_stamp",
                "Rubber Stamp 2.0",
                "🖋️",
                "Now stamps twice as hard. Documents fear it.",
                200,
                40,
                [("click", 2, "mul")],
                None,
            ),
            (
                "triplicate_forms",
                "Forms in Triplicate",
                "📑",
                "Every form now has two backup forms. Administration offices thrive.",
                2_500,
                400,
                [("item:admin_office", 2, "mul")],
                None,
            ),
            (
                "digital_signature",
                "Digital Signature (Print Required)",
                "🖨️",
                "Sign digitally, print it, scan it, sign again. Clicks earn a share of €/s.",
                30_000,
                5_000,
                [("click_income", 0.05, "add")],
                DC,
            ),
            (
                "meeting_about_meetings",
                "Meeting About Meetings",
                "🗓️",
                "A breakthrough in meta-administration.",
                3_000_000,
                500_000,
                [("item:vice_dean", 2, "mul"), ("item:secretary", 2, "mul")],
                DEAN,
            ),
        ],
    ),
    *_research(
        "Caffeine",
        [
            (
                "double_espresso",
                "Double Espresso",
                "☕",
                "Coffee machines now dispense twice the motivation.",
                600,
                100,
                [("item:coffee_machine", 2, "mul")],
                None,
            ),
            (
                "free_refills",
                "Unlimited Refill Policy",
                "♾️",
                "Staff productivity skyrockets. So does staff heart rate.",
                12_000,
                2_500,
                [("tag:staff", 1.5, "mul")],
                None,
            ),
            (
                "caffeine_iv",
                "Caffeine IV Drip",
                "💉",
                "Medically questionable. Academically unbeatable.",
                5_000_000,
                1_000_000,
                [("all", 1.25, "mul")],
                VR,
            ),
        ],
    ),
    *_research(
        "Teaching",
        [
            (
                "office_hours",
                "Office Hours (Actually Attended)",
                "🚪",
                "A student showed up. Lecturers and TAs are so inspired they double output.",
                350,
                80,
                [("item:lecturer", 2, "mul"), ("item:teaching_assistant", 2, "mul")],
                None,
            ),
            (
                "peer_review",
                "Peer Review Speedrun",
                "⏱️",
                "Reviewer #2 has been replaced with a friendly golden retriever.",
                18_000,
                3_000,
                [("item:professor", 2, "mul")],
                DC,
            ),
            (
                "exam_retake_season",
                "Eternal Retake Season",
                "🔁",
                "Every month is exam period now. Examination factories x3.",
                60_000,
                8_000,
                [("item:exam_factory", 3, "mul")],
                DC,
            ),
            (
                "tenure_track",
                "Infinite Tenure Track",
                "🛤️",
                "Nobody ever leaves. Nobody can leave. Staff output x2.",
                30_000_000,
                5_000_000,
                [("tag:staff", 2, "mul")],
                VR,
            ),
        ],
    ),
    *_research(
        "Technology",
        [
            (
                "campus_wifi",
                "Wi-Fi That Reaches the Back Row",
                "📶",
                "A modern miracle. Computer labs +50%.",
                6_000,
                1_000,
                [("tag:lab", 1.5, "mul")],
                DC,
            ),
            (
                "moodle_plugin",
                "LMS Plugin Nobody Asked For",
                "🧩",
                "It sends 40 notifications per assignment. Knowledge +25%.",
                45_000,
                10_000,
                [("knowledge", 0.25, "add")],
                DC,
            ),
            (
                "plagiarism_theater",
                "AI Plagiarism Detector Theater",
                "🕵️",
                "Flags everything, including itself. Reputation +50%.",
                250_000,
                50_000,
                [("reputation", 0.5, "add")],
                DEAN,
            ),
            (
                "quantum_attendance",
                "Quantum Attendance Tracking",
                "⚛️",
                "Students are both present and absent until observed.",
                60_000_000,
                20_000_000,
                [("attraction", 1.0, "add"), ("tag:ai", 2, "mul")],
                VR,
            ),
        ],
    ),
    *_research(
        "Marketing",
        [
            (
                "open_day_pizza",
                "Open Day With Free Pizza",
                "🍕",
                "Attendance up 400%. Pizza budget up 4000%. Student attraction +50%.",
                1_000,
                150,
                [("attraction", 0.5, "add")],
                None,
            ),
            (
                "viral_reels",
                "Viral Campus Reels",
                "📱",
                "A dean dancing to a trending song. Reputation and attraction +30%.",
                25_000,
                4_000,
                [("reputation", 0.3, "add"), ("attraction", 0.3, "add")],
                DC,
            ),
            (
                "glossy_brochure",
                "Glossy Ranking Brochure",
                "🏅",
                "Ranked #1 in the category we invented. Reputation x2.",
                8_000_000,
                1_500_000,
                [("reputation", 2, "mul")],
                DEAN,
            ),
        ],
    ),
]

ALL_ITEMS: list[dict[str, Any]] = [
    *({**b, "category": "building"} for b in BUILDINGS),
    *({**s, "category": "staff"} for s in STAFF),
    *({**f, "category": "faculty"} for f in FACULTIES),
    *({**r, "category": "research"} for r in RESEARCH),
]
