"""Generates the presentation: Library lending system (design patterns).

Follows the layout of the reference deck (eyebrow label + accent bar + large
title + cards with a coloured left border + code blocks + footer), on a light
palette.
"""

from __future__ import annotations

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

import os

# The finished file goes into the project root.
OUT = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "..",
    "Library_Lending_System.pptx",
)

# ----------------------------------------------------------------------
# Palette
# ----------------------------------------------------------------------
INK = RGBColor(0x1B, 0x2A, 0x28)      # body text
MUTED = RGBColor(0x55, 0x6B, 0x67)    # secondary text
TEAL = RGBColor(0x0F, 0x76, 0x6E)     # Strategy
BLUE = RGBColor(0x1D, 0x4E, 0x89)     # State
AMBER = RGBColor(0xB4, 0x53, 0x09)    # Observer
GRAY = RGBColor(0x7A, 0x8C, 0x89)     # neutral
CARD = RGBColor(0xF1, 0xF5, 0xF4)     # card background
CODEBG = RGBColor(0x16, 0x30, 0x2C)   # code block background
CODEFG = RGBColor(0xE8, 0xF0, 0xEE)   # code block text
CODEC = RGBColor(0x8F, 0xB8, 0xAE)    # code block comment
RULE = RGBColor(0xD9, 0xE2, 0xE0)     # rules and arrows
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

FONT = "Calibri"
MONO = "Courier New"

SLIDE_W = 13.333
SLIDE_H = 7.5
MARGIN = 0.6
CONTENT_W = SLIDE_W - 2 * MARGIN       # 12.133

FOOTER_LEFT = "LIBRARY LENDING SYSTEM  /  PYTHON · SQLITE · STRATEGY · STATE · OBSERVER"
TOTAL_PAGES = 7

prs = Presentation()
prs.slide_width = Inches(SLIDE_W)
prs.slide_height = Inches(SLIDE_H)
BLANK = prs.slide_layouts[6]


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------
def set_spacing(run, hundredths: int) -> None:
    """Letter spacing - python-pptx does not expose it."""
    run.font._rPr.set("spc", str(hundredths))


def rect(slide, x, y, w, h, fill, shape=MSO_SHAPE.RECTANGLE):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    s.fill.solid()
    s.fill.fore_color.rgb = fill
    s.line.fill.background()
    s.shadow.inherit = False
    if s.has_text_frame:
        s.text_frame.word_wrap = True
    return s


def textbox(slide, x, y, w, h, paragraphs, anchor=MSO_ANCHOR.TOP):
    """paragraphs: list of dicts {text, size, color, bold, align, space_after, font, spacing}"""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0

    for index, spec in enumerate(paragraphs):
        p = tf.paragraphs[0] if index == 0 else tf.add_paragraph()
        p.alignment = spec.get("align", PP_ALIGN.LEFT)
        if spec.get("space_after") is not None:
            p.space_after = Pt(spec["space_after"])
        if spec.get("line_spacing") is not None:
            p.line_spacing = spec["line_spacing"]
        run = p.add_run()
        run.text = spec["text"]
        run.font.size = Pt(spec.get("size", 14))
        run.font.bold = spec.get("bold", False)
        run.font.color.rgb = spec.get("color", INK)
        run.font.name = spec.get("font", FONT)
        if spec.get("spacing"):
            set_spacing(run, spec["spacing"])
    return tb


def card(slide, x, y, w, h, accent, heading, lines, heading_size=15, body_size=13.5):
    """Card on a light background with a coloured left border."""
    rect(slide, x, y, w, h, CARD)
    rect(slide, x, y, 0.055, h, accent)

    pad = 0.26
    paragraphs = []
    if heading:
        paragraphs.append(
            {
                "text": heading,
                "size": heading_size,
                "bold": True,
                "color": accent,
                "space_after": 7,
            }
        )
    for i, line in enumerate(lines):
        if isinstance(line, tuple):
            text, bold = line
        else:
            text, bold = line, False
        paragraphs.append(
            {
                "text": text,
                "size": body_size,
                "bold": bold,
                "color": INK if bold else MUTED,
                "space_after": 4 if i < len(lines) - 1 else 0,
                "line_spacing": 1.05,
            }
        )
    textbox(slide, x + 0.055 + pad, y + 0.2, w - 0.055 - 2 * pad, h - 0.4, paragraphs)


def code_block(slide, x, y, w, h, lines, size=12):
    """Dark code block - this provides the contrast on a light page."""
    rect(slide, x, y, w, h, CODEBG)
    paragraphs = []
    for i, line in enumerate(lines):
        is_comment = line.strip().startswith("#")
        paragraphs.append(
            {
                "text": line if line else " ",
                "size": size,
                "color": CODEC if is_comment else CODEFG,
                "font": MONO,
                "space_after": 0,
                "line_spacing": 1.12,
            }
        )
    textbox(slide, x + 0.24, y + 0.2, w - 0.48, h - 0.4, paragraphs)


def base_slide(page: int, eyebrow: str, title: str, lead: str | None = None):
    slide = prs.slides.add_slide(BLANK)

    # accent bar + eyebrow label
    rect(slide, MARGIN, 0.56, 0.42, 0.075, TEAL)
    textbox(
        slide,
        MARGIN + 0.58,
        0.44,
        9.0,
        0.3,
        [{"text": eyebrow, "size": 11, "bold": True, "color": TEAL, "spacing": 120}],
    )

    # title
    textbox(
        slide,
        MARGIN,
        0.82,
        CONTENT_W,
        0.78,
        [{"text": title, "size": 34, "bold": True, "color": INK}],
    )

    if lead:
        textbox(
            slide,
            MARGIN,
            1.66,
            CONTENT_W,
            0.44,
            [{"text": lead, "size": 14, "color": MUTED}],
        )

    footer(slide, page)
    return slide


def footer(slide, page: int) -> None:
    rect(slide, MARGIN, 6.92, CONTENT_W, 0.012, RULE)
    textbox(
        slide,
        MARGIN,
        7.06,
        9.5,
        0.26,
        [{"text": FOOTER_LEFT, "size": 9, "color": GRAY, "spacing": 60}],
    )
    textbox(
        slide,
        11.1,
        7.06,
        1.63,
        0.26,
        [
            {
                "text": f"{page:02d} / {TOTAL_PAGES:02d}",
                "size": 9,
                "color": GRAY,
                "align": PP_ALIGN.RIGHT,
            }
        ],
    )


def code_ref(slide, accent, text: str) -> None:
    """Where the pattern lives in the code - same spot on every pattern slide."""
    rect(slide, MARGIN, 6.63, 0.035, 0.22, accent)
    textbox(
        slide,
        MARGIN + 0.16,
        6.63,
        CONTENT_W - 0.16,
        0.22,
        [{"text": text, "size": 10.5, "color": MUTED, "font": MONO}],
    )


def notes(slide, text: str) -> None:
    slide.notes_slide.notes_text_frame.text = text


# ======================================================================
# Slide 1 - Project goal
# ======================================================================
s = prs.slides.add_slide(BLANK)
rect(s, MARGIN, 0.56, 0.42, 0.075, TEAL)
textbox(
    s,
    MARGIN + 0.58,
    0.44,
    9.0,
    0.3,
    [{"text": "PROJECT GOAL", "size": 11, "bold": True, "color": TEAL, "spacing": 120}],
)
textbox(
    s,
    MARGIN,
    1.05,
    CONTENT_W,
    0.95,
    [{"text": "Library lending system", "size": 44, "bold": True,
      "color": INK, "align": PP_ALIGN.CENTER}],
)
textbox(
    s,
    MARGIN,
    2.02,
    CONTENT_W,
    0.4,
    [{"text": "Author: [Name], [Student ID]", "size": 18, "bold": True,
      "color": MUTED, "align": PP_ALIGN.CENTER}],
)
textbox(
    s,
    MARGIN,
    2.72,
    CONTENT_W,
    0.36,
    [{"text": "A console Python application with an SQLite database and a layered architecture",
      "size": 14, "color": MUTED, "align": PP_ALIGN.CENTER}],
)
textbox(
    s,
    MARGIN,
    3.24,
    CONTENT_W,
    0.42,
    [{"text": "Reserve  →  Borrow  →  Extend  →  End of day  →  Return (with fee)",
      "size": 17, "bold": True, "color": INK, "align": PP_ALIGN.CENTER}],
)

card_w = (CONTENT_W - 2 * 0.35) / 3
for i, (accent, name, desc) in enumerate(
    [
        (TEAL, "Strategy", "A different circulation rule and a different fee algorithm per media type."),
        (BLUE, "State", "Five item states, each allowing a different set of actions."),
        (AMBER, "Observer", "Three independent side processes triggered by one event."),
    ]
):
    card(
        s,
        MARGIN + i * (card_w + 0.35),
        4.15,
        card_w,
        1.85,
        accent,
        name,
        [desc],
        heading_size=18,
        body_size=13.5,
    )
footer(s, 1)
notes(
    s,
    "The lending records of a small library. The domain is deliberately small, but it has "
    "three independent axes of change - which is exactly what justifies the three patterns.",
)

# ======================================================================
# Slide 2 - Architecture
# ======================================================================
s = base_slide(
    2,
    "ARCHITECTURE",
    "Layered structure with inward dependencies",
    "The domain layer knows neither the database nor the console, so it is testable on its own.",
)

layers = [
    (GRAY, "presentation", "cli.py, demo.py  —  argument parsing, output formatting"),
    (AMBER, "application", "circulation_service.py, events.py, observers.py  —  OBSERVER"),
    (TEAL, "domain", "states.py (STATE), policies.py (STRATEGY), context.py, models.py"),
    (BLUE, "persistence", "repository.py, database.py, schema.sql  —  SQLite data access"),
]
ly = 2.22
for i, (accent, name, desc) in enumerate(layers):
    y = ly + i * 1.09
    rect(s, MARGIN, y, 7.1, 0.82, CARD)
    rect(s, MARGIN, y, 0.055, 0.82, accent)
    textbox(
        s,
        MARGIN + 0.3,
        y + 0.14,
        6.6,
        0.6,
        [
            {"text": name, "size": 15, "bold": True, "color": accent, "space_after": 2},
            {"text": desc, "size": 12.5, "color": MUTED},
        ],
    )
    if i < len(layers) - 1:
        textbox(
            s,
            MARGIN,
            y + 0.84,
            0.9,
            0.24,
            [{"text": "↓", "size": 13, "bold": True, "color": RULE,
              "align": PP_ALIGN.CENTER}],
        )

card(
    s,
    8.0,
    2.22,
    4.73,
    1.91,
    TEAL,
    "Direction of dependencies",
    [
        "Every layer points inwards, towards the domain. "
        "The business rules therefore do not depend on SQLite."
    ],
)
card(
    s,
    8.0,
    4.4,
    4.73,
    1.91,
    BLUE,
    "No Singleton",
    [
        "Assembly happens in one place, in container.py. "
        "Every class receives its dependencies in its constructor, "
        "which is why the tests run against an in-memory database."
    ],
)
notes(
    s,
    "Writes always go through the service (that is where transaction handling lives), while "
    "read-only listings are requested by the CLI straight from the repository - an empty "
    "pass-through layer would add nothing.",
)

# ======================================================================
# Slide 3 - Strategy
# ======================================================================
s = base_slide(
    3,
    "01 / STRATEGY",
    "A different rule per media type (Strategy)",
    "The service only knows the CirculationPolicy interface; a lookup provides the rule for the type.",
)
card(
    s,
    MARGIN,
    2.26,
    5.6,
    2.12,
    TEAL,
    "Roles in the code",
    [
        ("Context:  CirculationContext", True),
        ("Interface:  CirculationPolicy", True),
        ("Algorithms:  BookPolicy, DvdPolicy,", True),
        ("MagazinePolicy", True),
    ],
)
code_block(
    s,
    6.5,
    2.26,
    6.23,
    2.12,
    [
        "# DvdPolicy: capped formula",
        "def late_fee(self, days_late: int) -> int:",
        "    return min(days_late * self.DAILY_FEE,",
        "               self.FEE_CAP)",
    ],
)
card(
    s,
    MARGIN,
    4.6,
    5.6,
    1.95,
    TEAL,
    "What this buys us",
    [
        "A new media type means one new class. The service "
        "and the state machine stay untouched.",
    ],
)
card(
    s,
    6.5,
    4.6,
    6.23,
    1.95,
    TEAL,
    "",
    [
        ("Book:  21 days, 50 / day, linear", True),
        ("DVD:  7 days, 200 / day, but max. 3000", True),
        ("Magazine:  cannot be borrowed", True),
        ("19 days late on a DVD: 3000 (because of the cap)", False),
    ],
    body_size=14,
)
code_ref(
    s,
    TEAL,
    "library/domain/policies.py:40  (CirculationPolicy)  "
    "—  algorithms: 70, 84, 99  ·  selection: policy_for():120",
)
notes(
    s,
    "Without the pattern an if media_type == DVD chain would sit in at least three places: "
    "due date calculation, extension check, fee calculation. "
    "The membership discount is deliberately not here: it depends on the member, not the type. "
    "The marker in the code is at policies.py line 24.",
)

# ======================================================================
# Slide 4 - State
# ======================================================================
s = base_slide(
    4,
    "02 / STATE",
    "A different action set per state (State)",
    "An item can be in five states, and each state allows a different set of actions.",
)

chips = [
    (TEAL, "Available", "AvailableState"),
    (BLUE, "Reserved", "ReservedState"),
    (BLUE, "On loan", "BorrowedState"),
    (AMBER, "Overdue", "OverdueState"),
    (GRAY, "Lost", "LostState"),
]
chip_w = 2.15
chip_gap = (CONTENT_W - 5 * chip_w) / 4
cy = 2.26
for i, (accent, label, cls) in enumerate(chips):
    x = MARGIN + i * (chip_w + chip_gap)
    rect(s, x, cy, chip_w, 0.95, CARD)
    rect(s, x, cy, chip_w, 0.055, accent)
    textbox(
        s,
        x + 0.2,
        cy + 0.23,
        chip_w - 0.4,
        0.6,
        [
            {"text": label, "size": 14, "bold": True, "color": accent, "space_after": 2},
            {"text": cls, "size": 10.5, "color": MUTED},
        ],
    )
    if i < len(chips) - 1:
        textbox(
            s,
            x + chip_w,
            cy + 0.33,
            chip_gap,
            0.3,
            [{"text": "→", "size": 14, "bold": True, "color": RULE,
              "align": PP_ALIGN.CENTER}],
        )

textbox(
    s,
    MARGIN,
    3.46,
    CONTENT_W,
    0.62,
    [
        {
            "text": "The ItemState base class rejects every action; the states override only what they allow. "
            "Anything a state does not override is automatically forbidden – a branch cannot be forgotten.",
            "size": 13.5,
            "color": MUTED,
            "line_spacing": 1.15,
        }
    ],
)
code_block(
    s,
    MARGIN,
    4.3,
    5.86,
    2.25,
    [
        "class ItemState(ABC):",
        "    # default: everything forbidden",
        "    def extend(self, ctx):",
        '        self._reject("extend")',
    ],
)
code_block(
    s,
    6.87,
    4.3,
    5.86,
    2.25,
    [
        "class OverdueState(ItemState):",
        "    # no extend() - the base class",
        "    # rejects it. An overdue loan",
        "    # cannot be extended.",
        "    def return_item(self, ctx): ...",
    ],
)
code_ref(
    s,
    BLUE,
    "library/domain/states.py:53  (ItemState)  —  states: 118, 139, 159, 193, 216  "
    "·  context: domain/context.py",
)
notes(
    s,
    "7 actions x 5 states = 35 cases. Without the pattern this would be scattered across "
    "nested if-chains. The LostState terminal state can be expressed as an empty class. "
    "tests/test_states.py walks the full transition matrix. "
    "The marker in the code is at states.py line 32.",
)

# ======================================================================
# Slide 5 - Observer
# ======================================================================
s = base_slide(
    5,
    "03 / OBSERVER",
    "One event, three independent reactions (Observer)",
    "CirculationService only knows the publisher; it does not even know how many are listening.",
)
card(
    s,
    MARGIN,
    2.26,
    5.6,
    2.0,
    AMBER,
    "Subscription",
    [
        "container.py registers the three subscribers. "
        "None of them is part of lending: without any subscribers "
        "lending works exactly the same."
    ],
)
code_block(
    s,
    6.5,
    2.26,
    6.23,
    2.0,
    [
        "# CirculationEventPublisher",
        "def publish(self, event):",
        "    for observer in self._observers:",
        "        try:",
        "            observer.handle(event)",
        "        except Exception: ...",
    ],
    size=11.5,
)

obs_w = (CONTENT_W - 2 * 0.35) / 3
for i, (accent, name, desc) in enumerate(
    [
        (TEAL, "AuditLogObserver", "Writes every transition into the activity_log table."),
        (BLUE, "NotificationObserver", "Notifies the member – with its own decision logic, not for every event."),
        (AMBER, "StatisticsObserver", "Maintains aggregated counters in the counters table."),
    ]
):
    card(s, MARGIN + i * (obs_w + 0.35), 4.48, obs_w, 2.05, accent, name, [desc],
         heading_size=14)
code_ref(
    s,
    AMBER,
    "library/application/events.py:91, 103, 121  ·  observers.py:17, 49, 86  "
    "·  wiring: container.py:51",
)
notes(
    s,
    "Without the pattern the service would have to know the logger, the notifier and the "
    "statistics. A failing subscriber must not break a loan that was already carried out, "
    "which is why each one gets its own try/except. "
    "The marker in the code is at events.py line 73.",
)

# ======================================================================
# Slide 6 - The three patterns together
# ======================================================================
s = base_slide(
    6,
    "THE THREE PATTERNS TOGETHER",
    "The journey of one DVD through the program",
    "Example: The Matrix (DVD), Peter Hale (adult member), borrowed 2026-11-02, end of day 2026-12-05.",
)
steps = [
    (
        TEAL,
        "1",
        "Loan, due date, extension",
        "DvdPolicy → 7 days, due 2026-11-09. After one extension 2026-11-16 (max. 1x).",
        "Strategy",
    ),
    (
        BLUE,
        "2",
        "End of day and a rejected extension",
        "BorrowedState → OverdueState. The overdue state does not know the extend() action.",
        "State",
    ),
    (
        AMBER,
        "3",
        "Fee calculation and side processes",
        "19 days × 200 = 3800 → cap: 3000. Log, notification and statistics are updated.",
        "Observer",
    ),
]
sy = 2.3
for i, (accent, num, title, desc, pattern) in enumerate(steps):
    y = sy + i * 1.53
    rect(s, MARGIN, y, CONTENT_W, 1.25, CARD)
    rect(s, MARGIN, y, 0.055, 1.25, accent)
    textbox(
        s,
        MARGIN + 0.32,
        y + 0.22,
        0.6,
        0.8,
        [{"text": num, "size": 30, "bold": True, "color": accent}],
    )
    textbox(
        s,
        MARGIN + 1.05,
        y + 0.26,
        8.2,
        0.8,
        [
            {"text": title, "size": 16, "bold": True, "color": INK, "space_after": 4},
            {"text": desc, "size": 13, "color": MUTED},
        ],
    )
    textbox(
        s,
        10.0,
        y + 0.28,
        2.45,
        0.4,
        [{"text": pattern, "size": 14, "bold": True, "color": accent,
          "align": PP_ALIGN.RIGHT}],
    )
notes(
    s,
    "This slide ties the three together: Strategy provides the due date and the fee, State "
    "decides what is permitted, and Observer handles the side processes. "
    "The demo (python main.py demo) plays exactly this scenario.",
)

# ======================================================================
# Slide 7 - Rejected patterns
# ======================================================================
s = base_slide(
    7,
    "DELIBERATE DECISIONS",
    "What was intentionally left out",
    "The yardstick: a pattern is justified when there are at least two or three real variants behind it.",
)
rejected = [
    (
        GRAY,
        "Singleton",
        "For the database connection. It would introduce global state and a hidden "
        "dependency – the connection is handed over by the entry point.",
    ),
    (
        GRAY,
        "Factory Method",
        "For the state and rule objects. There is no polymorphic creation: stateless "
        "instances sit in a lookup table.",
    ),
    (
        GRAY,
        "Template Method",
        "For the skeleton of the use cases. The shared _execute() is not based on "
        "inheritance, there is no overridable step.",
    ),
    (
        GRAY,
        "Decorator",
        "For the membership discount. The single multiplier is described by an enum; a "
        "decorator would just wrap that one multiplication.",
    ),
]
for i, (accent, name, desc) in enumerate(rejected):
    x = MARGIN + (i % 2) * (5.85 + 0.42)
    y = 2.26 + (i // 2) * 2.05
    card(s, x, y, 5.85, 1.9, accent, name, [desc], heading_size=15, body_size=13)

textbox(
    s,
    MARGIN,
    6.36,
    CONTENT_W,
    0.5,
    [
        {
            "text": "Repository is an architectural pattern (PoEAA), not one of the three GoF patterns claimed here – the layering is what requires it.",
            "size": 11,
            "color": GRAY,
            "space_after": 3,
        },
        {
            "text": 'The patterns are marked in the code with one uniform tag:  grep -rn "DESIGN PATTERN" library      ·      Full description: PATTERNS.md      ·      66 automated tests, no external dependencies.',
            "size": 11,
            "color": GRAY,
        },
    ],
)
notes(
    s,
    "This slide answers the 'no superfluous pattern in the code' requirement. "
    "Command was also considered for undoing actions, but there is no business need: "
    "library actions are corrected with an opposite action, and the log records everything.",
)

prs.save(OUT)
print(f"Done: {OUT}  ({len(prs.slides.__iter__.__self__._sldIdLst)} slides)")
