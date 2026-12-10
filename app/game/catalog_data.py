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
        "description": "Twelve chairs and a projector. Where every big story starts.",
        "cost": {"budget": 15},
        "production": {"knowledge": 0.3},
        "capacity": 8,
    },
    {
        "id": "coffee_machine",
        "name": "Coffee Machine",
        "icon": "☕",
        "description": "The heart of every campus. Fuel for lectures and late-night studying.",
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
        "description": "Keeps the university running: enrolments, schedules and certificates.",
        "cost": {"budget": 150},
        "production": {"budget": 1.2},
    },
    {
        "id": "library",
        "name": "Library",
        "icon": "📚",
        "description": "A quiet place to read, study and meet project teams.",
        "cost": {"budget": 900},
        "production": {"knowledge": 4, "reputation": 0.05},
        "capacity": 20,
    },
    {
        "id": "exam_factory",
        "name": "Examination Centre",
        "icon": "📝",
        "description": "Organises exams for every faculty, fairly and on time.",
        "cost": {"budget": 3_500},
        "production": {"budget": 9},
        "required_rank": DC,
    },
    {
        "id": "computer_lab",
        "name": "Computer Laboratory",
        "icon": "💻",
        "description": "Thirty modern computers for programming and design classes.",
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
        "description": "Room for big lectures, guest talks and graduation ceremonies.",
        "cost": {"budget": 30_000},
        "production": {"reputation": 0.5},
        "capacity": 150,
        "required_rank": DEAN,
    },
    {
        "id": "auto_grading",
        "name": "Digital Assessment System",
        "icon": "🤖",
        "description": "Scores online quizzes instantly, so staff have more time for feedback.",
        "cost": {"budget": 150_000},
        "production": {"budget": 45},
        "bonuses": [("tag:staff", 0.03, "add")],
        "required_rank": DEAN,
    },
    {
        "id": "international_campus",
        "name": "International Campus",
        "icon": "🌍",
        "description": "A second campus that welcomes students from around the world.",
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
        "description": "Where researchers explore how AI can support teaching and learning.",
        "cost": {"budget": 8_000_000},
        "production": {"knowledge": 900},
        "tags": ["lab", "ai"],
        "required_rank": VR,
    },
    {
        "id": "rectors_office",
        "name": "Rector's Office",
        "icon": "👑",
        "description": "Where the long-term plans for the university take shape.",
        "cost": {"budget": 400_000_000},
        "bonuses": [("all", 0.25, "add")],
        "max_level": 5,
        "required_rank": RECTOR,
    },
    {
        "id": "mega_dome",
        "name": "Campus Mega-Dome",
        "icon": "🏟️",
        "description": "Fits 15,000 students, with Wi-Fi in every row (we checked).",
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
        "description": "Helps with labs and tutorials, and remembers being a student.",
        "cost": {"budget": 20},
        "production": {"knowledge": 0.2, "budget": 0.1},
    },
    {
        "id": "lecturer",
        "name": "Lecturer",
        "icon": "👩‍🏫",
        "description": "Turns hard topics into clear, memorable lectures.",
        "cost": {"budget": 110},
        "production": {"knowledge": 1.0, "reputation": 0.02},
    },
    {
        "id": "secretary",
        "name": "Faculty Secretary",
        "icon": "🗃️",
        "description": "Knows every procedure and helps everyone find their way.",
        "cost": {"budget": 600},
        "production": {"budget": 3},
        "click_power": 1,
    },
    {
        "id": "professor",
        "name": "Professor",
        "icon": "🎓",
        "description": "Leads research and mentors the next generation.",
        "cost": {"budget": 4_500},
        "production": {"knowledge": 12, "reputation": 0.15},
        "required_rank": DC,
    },
    {
        "id": "it_admin",
        "name": "IT Administrator",
        "icon": "🛠️",
        "description": "Keeps every network, laptop and projector running.",
        "cost": {"budget": 16_000},
        "production": {"knowledge": 5},
        "bonuses": [("tag:lab", 0.15, "add")],
        "required_rank": DC,
    },
    {
        "id": "erasmus_coordinator",
        "name": "Erasmus Coordinator",
        "icon": "✈️",
        "description": "Connects the university with partner universities across Europe.",
        "cost": {"budget": 70_000},
        "production": {"reputation": 0.6},
        "bonuses": [("attraction", 0.08, "add")],
        "required_rank": DEAN,
    },
    {
        "id": "vice_dean",
        "name": "Vice-Dean",
        "icon": "📅",
        "description": "Coordinates the faculties so everyone pulls in the same direction.",
        "cost": {"budget": 280_000},
        "production": {"budget": 120},
        "click_power": 10,
        "required_rank": DEAN,
    },
    {
        "id": "ai_professor",
        "name": "AI Professor (Beta)",
        "icon": "🦾",
        "description": "Answers students' questions 24/7, with a human checking its work.",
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
        "description": "Software, data and AI: from the first program to the final project.",
        "cost": {"budget": 6_000, "knowledge": 600},
        "capacity": 60,
        "bonuses": [("tag:lab", 0.25, "add"), ("tag:ai", 0.25, "add"), ("knowledge", 0.05, "add")],
        "required_rank": DC,
    },
    {
        "id": "economics",
        "name": "Faculty of Economics",
        "icon": "📈",
        "description": "Teaches how budgets, markets and businesses really work.",
        "cost": {"budget": 9_000, "knowledge": 400},
        "capacity": 60,
        "bonuses": [("budget", 0.20, "add")],
        "required_rank": DC,
    },
    {
        "id": "applied_sciences",
        "name": "Faculty of Applied Sciences",
        "icon": "🔬",
        "description": "Turns research into practical solutions for everyday problems.",
        "cost": {"budget": 25_000, "knowledge": 2_500},
        "capacity": 60,
        "bonuses": [("knowledge", 0.20, "add")],
        "required_rank": DEAN,
    },
    {
        "id": "arts",
        "name": "Faculty of Arts",
        "icon": "🎨",
        "description": "Design, media and creativity, with exhibitions open to everyone.",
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
        "description": "Builds bridges between people, cultures and institutions.",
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
        "Administration",
        [
            (
                "rubber_stamp",
                "Faster Approvals",
                "🖋️",
                "Streamlined approval steps: every click does twice as much.",
                200,
                40,
                [("click", 2, "mul")],
                None,
            ),
            (
                "triplicate_forms",
                "Standard Form Templates",
                "📑",
                "Clear templates for every request. Administration offices work better.",
                2_500,
                400,
                [("item:admin_office", 2, "mul")],
                None,
            ),
            (
                "digital_signature",
                "Digital Signatures",
                "🖨️",
                "Sign once, online. Clicks earn a share of €/s.",
                30_000,
                5_000,
                [("click_income", 0.05, "add")],
                DC,
            ),
            (
                "meeting_about_meetings",
                "Shared Planning Calendar",
                "🗓️",
                "Everyone sees the same schedule. Fewer clashes, faster decisions.",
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
                "Free coffee for staff. Productivity goes up.",
                12_000,
                2_500,
                [("tag:staff", 1.5, "mul")],
                None,
            ),
            (
                "caffeine_iv",
                "Barista Training",
                "💉",
                "Every cup is now excellent. So is the mood.",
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
                "Popular Office Hours",
                "🚪",
                "Students drop by with questions. Lecturers and TAs double their output.",
                350,
                80,
                [("item:lecturer", 2, "mul"), ("item:teaching_assistant", 2, "mul")],
                None,
            ),
            (
                "peer_review",
                "Faster Peer Review",
                "⏱️",
                "Clear guidelines help reviewers respond quickly and kindly.",
                18_000,
                3_000,
                [("item:professor", 2, "mul")],
                DC,
            ),
            (
                "exam_retake_season",
                "Flexible Exam Periods",
                "🔁",
                "More exam dates during the year. Examination centres x3.",
                60_000,
                8_000,
                [("item:exam_factory", 3, "mul")],
                DC,
            ),
            (
                "tenure_track",
                "Career Development Programme",
                "🛤️",
                "Staff grow together with the university. Staff output x2.",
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
                "Learning Platform Upgrade",
                "🧩",
                "Courses, quizzes and materials in one place. Knowledge +25%.",
                45_000,
                10_000,
                [("knowledge", 0.25, "add")],
                DC,
            ),
            (
                "plagiarism_theater",
                "Academic Integrity Tools",
                "🕵️",
                "Helps students cite sources correctly. Reputation +50%.",
                250_000,
                50_000,
                [("reputation", 0.5, "add")],
                DEAN,
            ),
            (
                "quantum_attendance",
                "Smart Attendance",
                "⚛️",
                "Attendance is recorded automatically with student cards.",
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
                "Open Day",
                "🍕",
                "Future students and families visit the campus. Student attraction +50%.",
                1_000,
                150,
                [("attraction", 0.5, "add")],
                None,
            ),
            (
                "viral_reels",
                "Campus Video Series",
                "📱",
                "Students share real campus life online. Reputation and attraction +30%.",
                25_000,
                4_000,
                [("reputation", 0.3, "add"), ("attraction", 0.3, "add")],
                DC,
            ),
            (
                "glossy_brochure",
                "Annual Quality Report",
                "🏅",
                "A transparent report on teaching and research. Reputation x2.",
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
