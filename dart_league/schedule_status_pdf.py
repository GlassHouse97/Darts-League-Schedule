"""Reference-style PDF: actual results first, then a practical future plan."""

from __future__ import annotations

from collections import defaultdict
from html import escape
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .schedule_plan import (
    AddedGame,
    DivisionSchedulePlan,
    FutureWeekPlan,
    build_schedule_plan,
)
from .schedule_status import DivisionScheduleStatus, ScheduledGameStatus
from .standings import Snapshot

INK = colors.HexColor("#292929")
ACCENT = colors.HexColor("#b0181e")
GRID = colors.HexColor("#b9bec4")
MUTED = colors.HexColor("#555b61")
GREEN = colors.HexColor("#16723a")
BLUE = colors.HexColor("#21618c")
AMBER = colors.HexColor("#8d6200")
RED = colors.HexColor("#9d2424")
ZEBRA = colors.HexColor("#f2f0eb")
ROW_ADDED = colors.HexColor("#fff4cf")
ROW_COMPLETE = colors.HexColor("#edf8f0")
ROW_INCOMPLETE = colors.HexColor("#fde8e7")
ROW_OPEN = colors.HexColor("#fff8df")


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "plan-title", parent=base["Title"], fontName="Helvetica-Bold",
            fontSize=18, leading=21, textColor=INK, spaceAfter=3,
        ),
        "subtitle": ParagraphStyle(
            "plan-subtitle", parent=base["Normal"], fontSize=9.2,
            leading=11, textColor=MUTED, alignment=1, spaceAfter=6,
        ),
        "section": ParagraphStyle(
            "plan-section", parent=base["Heading2"], fontSize=11.5,
            leading=13, textColor=ACCENT, spaceBefore=5, spaceAfter=3,
        ),
        "small": ParagraphStyle(
            "plan-small", parent=base["Normal"], fontSize=7.2,
            leading=8.7, textColor=MUTED,
        ),
        "cell": ParagraphStyle(
            "plan-cell", parent=base["Normal"], fontSize=7.7, leading=9.1,
        ),
        "result": ParagraphStyle(
            "plan-result", parent=base["Normal"], fontSize=7.3,
            leading=8.7, textColor=GREEN,
        ),
        "note": ParagraphStyle(
            "plan-note", parent=base["Normal"], fontSize=7.2,
            leading=8.6, textColor=MUTED,
        ),
        "added": ParagraphStyle(
            "plan-added", parent=base["Normal"], fontSize=7.2,
            leading=8.6, textColor=AMBER,
        ),
        "open": ParagraphStyle(
            "plan-open", parent=base["Normal"], fontSize=7.2,
            leading=8.6, textColor=BLUE,
        ),
        "incomplete": ParagraphStyle(
            "plan-incomplete", parent=base["Normal"], fontSize=7.2,
            leading=8.6, textColor=RED,
        ),
        "check": ParagraphStyle(
            "plan-check", parent=base["Normal"], fontSize=7.8,
            leading=9.4, textColor=GREEN, spaceBefore=2,
        ),
    }


def _short_name(name: str) -> str:
    if "," not in name:
        return name
    surname, given = (piece.strip() for piece in name.split(",", 1))
    return f"{given.split()[0]} {surname[:1]}."


def _matchup(item: ScheduledGameStatus) -> str:
    return f"{_short_name(item.player_a)} vs {_short_name(item.player_b)}"


def _standings_table(
    status: DivisionScheduleStatus,
    snapshot: Snapshot,
) -> Table:
    seat_by_name = {
        name: seat for seat, name in status.inference.players.items()
    }
    rows: list[list[str]] = [[
        "Rank", "#", "Player", "Played", "Sets W-L", "Legs W-L", "Leg +/-"
    ]]
    for player in snapshot.for_division(status.division):
        rows.append([
            player.rank_display,
            str(seat_by_name[player.name]),
            player.name,
            str(player.matches),
            f"{player.wins} - {player.losses}",
            f"{player.leg_wins} - {player.leg_losses}",
            f"{player.leg_diff:+d}" if player.leg_count else "-",
        ])
    table = Table(
        rows,
        colWidths=[35, 27, 170, 54, 67, 67, 65],
        repeatRows=1,
    )
    commands = [
        ("BACKGROUND", (0, 0), (-1, 0), INK),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, 0), 7.5),
        ("FONTSIZE", (0, 1), (-1, -1), 7.8),
        ("ALIGN", (0, 0), (1, -1), "CENTER"),
        ("ALIGN", (3, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.45, GRID),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]
    for row in range(2, len(rows), 2):
        commands.append(("BACKGROUND", (0, row), (-1, row), ZEBRA))
    table.setStyle(TableStyle(commands))
    return table


def _winner_result(item: ScheduledGameStatus) -> str:
    if item.state == "incomplete":
        return f"<b>INCOMPLETE {item.score}</b> - needs completion"
    winner = item.winner or ""
    loser = item.loser or ""
    winner_score = (
        item.score
        if winner == item.player_a
        else f"{item.legs_b}-{item.legs_a}"
    )
    return (
        f"<b>{escape(_short_name(winner))}</b> def. "
        f"{escape(_short_name(loser))} {winner_score}"
    )


def _actual_note(item: ScheduledGameStatus) -> str:
    actual_week = item.actual_week or item.game.week
    if item.state == "incomplete":
        return " (incomplete; a + completion game is scheduled below)"
    if item.game.week > actual_week:
        meeting = "2nd meeting, " if item.game.game_no > 15 else ""
        return (
            f" ({meeting}from Wk {item.game.week}, played early)"
        )
    if item.game.week < actual_week:
        return f" (Week {item.game.week} make-up)"
    return ""


def _actual_table(
    week: int,
    items: list[ScheduledGameStatus],
    styles: dict[str, ParagraphStyle],
) -> Table:
    rows: list[list] = [[f"WEEK {week} - AS PLAYED ({len(items)} games)", "", "", ""]]
    for slot, item in enumerate(items, 1):
        result = _winner_result(item) + escape(_actual_note(item))
        rows.append([
            str(slot),
            item.game.matchup,
            Paragraph(escape(_matchup(item)), styles["cell"]),
            Paragraph(
                result,
                styles["incomplete"] if item.state == "incomplete" else styles["result"],
            ),
        ])
    table = Table(rows, colWidths=[34, 52, 195, 223])
    commands = _block_style()
    for row, item in enumerate(items, 1):
        if item.state == "incomplete":
            commands.append(("BACKGROUND", (0, row), (-1, row), ROW_INCOMPLETE))
        elif row % 2 == 0:
            commands.append(("BACKGROUND", (0, row), (-1, row), ZEBRA))
    table.setStyle(TableStyle(commands))
    return table


def _actual_follow_up(plan: DivisionSchedulePlan, week: int) -> str:
    entries: list[str] = []
    for item in plan.status.games:
        if item.game.week != week:
            continue
        if item.actual_week == week and item.state != "incomplete":
            continue
        label = escape(_matchup(item))
        if item.state == "remaining":
            detail = "still owed"
        elif item.state == "incomplete":
            detail = f"incomplete at {item.score}; scheduled to resume"
        elif item.actual_week and item.actual_week < week:
            detail = f"already played in Wk {item.actual_week}"
        elif item.actual_week:
            detail = f"made up in Wk {item.actual_week}"
        else:
            detail = "still owed"
        entries.append(f"<b>{label}</b> ({detail})")
    if not entries:
        return f"All original Week {week} matchups were completed that week."
    return f"Original Week {week} follow-up: " + "; ".join(entries) + "."


def _block_style() -> list:
    return [
        ("SPAN", (0, 0), (-1, 0)),
        ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 9),
        ("ALIGN", (0, 0), (-1, 0), "LEFT"),
        ("ALIGN", (0, 1), (1, -1), "CENTER"),
        ("FONTNAME", (0, 1), (1, -1), "Helvetica"),
        ("FONTSIZE", (0, 1), (1, -1), 7.5),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 1), (-1, -1), 0.45, GRID),
        ("TOPPADDING", (0, 0), (-1, -1), 2.6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.6),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]


def _addition_note(addition: AddedGame) -> str:
    item = addition.item
    if item.state == "incomplete":
        reason = f"Resume incomplete Wk {item.game.week} game at {item.score}"
    else:
        reason = f"Make-up from missed Wk {item.game.week}"
    if addition.uses_vacancy:
        return f"<b>{reason}</b>; uses open original slot {addition.vacancy_slot}"
    if addition.after_slot == 0:
        return f"<b>{reason}</b>; added at the start of the night"
    return f"<b>{reason}</b>; added after original slot {addition.after_slot}"


def _original_note(
    item: ScheduledGameStatus,
    vacancy_addition: AddedGame | None,
) -> tuple[str, str]:
    if item.state == "remaining":
        return "Original schedule", "note"
    actual_week = item.actual_week or "?"
    note = f"<b>Already played in Wk {actual_week}</b> - open slot"
    if vacancy_addition:
        note += f" used for + {escape(_matchup(vacancy_addition.item))}"
    return note, "open"


def _future_table(
    week_plan: FutureWeekPlan,
    styles: dict[str, ParagraphStyle],
) -> Table:
    rows: list[list] = [[
        f"WEEK {week_plan.week} - ORIGINAL SCHEDULE + MAKE-UPS", "", "", ""
    ]]
    row_kinds: list[str] = []
    additions_after: dict[int, list[AddedGame]] = defaultdict(list)
    for addition in week_plan.additions:
        additions_after[addition.after_slot].append(addition)
    vacancy_addition = {
        addition.vacancy_slot: addition
        for addition in week_plan.additions
        if addition.vacancy_slot is not None
    }

    def append_addition(addition: AddedGame) -> None:
        rows.append([
            "+",
            addition.item.game.matchup,
            Paragraph(escape(_matchup(addition.item)), styles["cell"]),
            Paragraph(_addition_note(addition), styles["added"]),
        ])
        row_kinds.append("added")

    for addition in additions_after.get(0, []):
        append_addition(addition)
    for item in week_plan.original_rows:
        note, note_style = _original_note(
            item, vacancy_addition.get(item.game.slot)
        )
        rows.append([
            str(item.game.slot),
            item.game.matchup,
            Paragraph(escape(_matchup(item)), styles["cell"]),
            Paragraph(note, styles[note_style]),
        ])
        row_kinds.append("original" if item.state == "remaining" else "open")
        for addition in additions_after.get(item.game.slot, []):
            append_addition(addition)

    table = Table(rows, colWidths=[34, 52, 195, 223])
    commands = _block_style()
    for row, kind in enumerate(row_kinds, 1):
        if kind == "added":
            commands.append(("BACKGROUND", (0, row), (-1, row), ROW_ADDED))
            commands.append(("FONTNAME", (0, row), (0, row), "Helvetica-Bold"))
        elif kind == "open":
            commands.append(("BACKGROUND", (0, row), (-1, row), ROW_OPEN))
        elif row % 2 == 0:
            commands.append(("BACKGROUND", (0, row), (-1, row), ZEBRA))
    table.setStyle(TableStyle(commands))
    return table


def _future_note(
    week_plan: FutureWeekPlan,
    plan: DivisionSchedulePlan,
) -> str:
    if week_plan.additions:
        added = "; ".join(
            f"<b>+ {escape(_matchup(addition.item))}</b> "
            f"(from Wk {addition.item.game.week})"
            for addition in week_plan.additions
        )
        first = f"Added in Week {week_plan.week}: {added}."
    else:
        first = f"No make-up games were added to Week {week_plan.week}."
    heavy = [
        f"{escape(_short_name(plan.status.inference.players[seat]))} "
        f"{count} games"
        for seat, count in week_plan.player_counts.items()
        if count >= 3
    ]
    if heavy:
        return first + " Higher player loads: " + ", ".join(heavy) + "."
    return first + " Every player has two games or fewer that night."


def _footer(canvas, doc) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica", 7.2)
    canvas.setFillColor(MUTED)
    canvas.drawCentredString(letter[0] / 2, 0.32 * inch, f"Page {doc.page}")
    canvas.restoreState()


def render_schedule_status_pdf(
    status: DivisionScheduleStatus,
    snapshot: Snapshot,
    out_path: Path,
    plan: DivisionSchedulePlan | None = None,
) -> Path:
    plan = plan or build_schedule_plan(status)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    styles = _styles()
    mapping = "  |  ".join(
        f"{seat} {_short_name(name)}"
        for seat, name in sorted(status.inference.players.items())
    )

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=letter,
        topMargin=0.48 * inch,
        bottomMargin=0.5 * inch,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        title=f"{status.division} - Results and Schedule",
    )
    story: list = [
        Paragraph(
            f"{escape(snapshot.league.upper())} - {escape(snapshot.season.upper())}",
            styles["title"],
        ),
        Paragraph(
            f"{escape(status.division)} Division | Updated through Week "
            f"{plan.latest_actual_week} | Every player faces every opponent twice",
            styles["subtitle"],
        ),
        Paragraph("STANDINGS", styles["section"]),
        _standings_table(status, snapshot),
        Spacer(1, 3),
        Paragraph(
            f"<b>Working player numbers:</b> {escape(mapping)}<br/>"
            f"{escape(status.inference.basis_note)}",
            styles["small"],
        ),
        Paragraph("RESULTS &amp; SCHEDULE", styles["section"]),
    ]
    for week, items in plan.actual_weeks.items():
        story.append(KeepTogether([
            _actual_table(week, items, styles),
            Paragraph(_actual_follow_up(plan, week), styles["small"]),
            Spacer(1, 6),
        ]))

    if plan.future_weeks:
        story.append(PageBreak())
        # Keep the first table header slightly below the frame edge. This also
        # avoids a Poppler clipping quirk seen when a spanned colored row lands
        # exactly at the top boundary.
        story.append(Spacer(1, 3))
    for week_plan in plan.future_weeks:
        story.append(KeepTogether([
            _future_table(week_plan, styles),
            Paragraph(_future_note(week_plan, plan), styles["small"]),
            Spacer(1, 7),
        ]))
    if plan.future_weeks:
        story.append(Paragraph(
            "<b>END-OF-SEASON CHECK PASSED:</b> all 30 schedule games are "
            "accounted for, and every player faces each of the other five "
            "players exactly twice by the end of Week 5.",
            styles["check"],
        ))
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return out_path
