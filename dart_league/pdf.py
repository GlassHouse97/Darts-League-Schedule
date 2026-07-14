"""Render a division's schedule + standings sheet to a printable PDF.

Uses reportlab. The standings table is filled from the DartConnect snapshot
(standings.py); if a division has no snapshot data the table is left blank so
it can be filled in by hand. The schedule is fully generated from the number
grid with names mapped in.
"""

from __future__ import annotations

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

from .divisions import Division
from .results import ResultLedger, standings_from_results
from .schedule import build_schedule
from .standings import PlayerStanding, Snapshot

# Palette
INK = colors.HexColor("#1f2933")       # near-black slate for header bands
ACCENT = colors.HexColor("#8a1c1c")    # dart-board maroon for titles
ZEBRA = colors.HexColor("#f2f4f6")     # light grey alternating rows
GRID = colors.HexColor("#c8ced4")      # thin grid lines
MUTED = colors.HexColor("#52606d")


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "title", parent=base["Title"], fontSize=20, textColor=ACCENT,
            spaceAfter=2,
        ),
        "subtitle": ParagraphStyle(
            "subtitle", parent=base["Normal"], fontSize=11,
            textColor=MUTED, spaceAfter=10,
        ),
        "section": ParagraphStyle(
            "section", parent=base["Heading2"], fontSize=13, textColor=INK,
            spaceBefore=12, spaceAfter=6,
        ),
        "week": ParagraphStyle(
            "week", parent=base["Heading3"], fontSize=11.5, textColor=ACCENT,
            spaceBefore=10, spaceAfter=4,
        ),
        "cell": ParagraphStyle(
            "cell", parent=base["Normal"], fontSize=8.5, leading=10,
        ),
        "footnote": ParagraphStyle(
            "footnote", parent=base["Normal"], fontSize=8, textColor=MUTED,
            spaceBefore=4,
        ),
    }


def _header_style(ncols: int, header_bg=INK) -> list:
    """Common table styling: dark header row, zebra body, thin grid."""
    return [
        ("BACKGROUND", (0, 0), (-1, 0), header_bg),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 9.5),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 1), (-1, -1), 10),
        ("GRID", (0, 0), (-1, -1), 0.5, GRID),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]


def _zebra(style: list, nrows: int) -> None:
    for r in range(1, nrows):
        if r % 2 == 0:
            style.append(("BACKGROUND", (0, r), (-1, r), ZEBRA))


def _seat_for(division: Division, player_name: str) -> str:
    for seat, name in division.players.items():
        if name == player_name:
            return str(seat)
    return ""


def _schedule_name(name: str) -> str:
    """Use the familiar first-name format from the league's paper schedule."""
    if "," in name:
        given = name.split(",", 1)[1].strip()
        return given.split()[0]
    return name


def _standings_table(
    division: Division, rows_data: list[PlayerStanding] | None
) -> Table:
    header = ["Rank", "#", "Player", "Pts", "Sets W-L", "Legs W-L", "Leg +/-"]
    rows: list[list] = [header]

    if rows_data:
        for p in rows_data:
            rows.append([
                p.rank_display,
                _seat_for(division, p.name),
                p.name,
                str(p.pts),
                f"{p.wins} - {p.losses}",
                f"{p.leg_wins} - {p.leg_losses}",
                f"{p.leg_diff:+d}" if p.leg_count else "-",
            ])
    else:
        # No data: blank fillable rows, seats in number order.
        for seat in range(1, 7):
            rows.append(["", str(seat), division.name_for(seat), "", "", "", ""])

    col_widths = [40, 28, 168, 40, 60, 60, 59]
    style = _header_style(len(header))
    style += [
        ("ALIGN", (0, 0), (1, -1), "CENTER"),     # rank + number centred
        ("ALIGN", (3, 0), (-1, -1), "CENTER"),    # numeric stat cols centred
    ]
    _zebra(style, len(rows))
    t = Table(rows, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle(style))
    return t


def _week_table(
    week, division: Division, cell_style, ledger: ResultLedger | None = None
) -> Table:
    header = ["Game", "Matchup", "Player", "", "Player", "Result"]
    rows = [header]
    recorded = ledger.by_game_no() if ledger else {}
    for g in week.games:
        result = recorded.get(g.game_no)
        result_text = ""
        if result:
            winner = g.a if result.winner_is_a else g.b
            loser = g.b if result.winner_is_a else g.a
            result_text = (
                f"{_schedule_name(division.name_for(winner))} def. "
                f"{_schedule_name(division.name_for(loser))} "
                f"{max(result.legs_a, result.legs_b)}-"
                f"{min(result.legs_a, result.legs_b)}"
            )
            if result.played_week and result.played_week != g.week:
                result_text += f" (played Wk {result.played_week})"
        rows.append([
            str(g.game_no),
            g.matchup,
            Paragraph(_schedule_name(division.name_for(g.a)), cell_style),
            "vs",
            Paragraph(_schedule_name(division.name_for(g.b)), cell_style),
            Paragraph(result_text, cell_style) if result_text else "",
        ])

    col_widths = [42, 62, 115, 26, 115, 88]
    style = _header_style(len(header))
    style += [
        ("FONTSIZE", (0, 0), (-1, 0), 8.5),
        ("FONTSIZE", (0, 1), (-1, -1), 8.5),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("ALIGN", (0, 0), (1, -1), "CENTER"),   # game # + matchup centred
        ("ALIGN", (3, 0), (3, -1), "CENTER"),   # the "vs" column
        ("TEXTCOLOR", (3, 1), (3, -1), colors.HexColor("#9aa5b1")),
    ]
    _zebra(style, len(rows))
    t = Table(rows, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle(style))
    return t


def render_pdf(
    division: Division,
    out_path: Path,
    snapshot: Snapshot | None = None,
    ledger: ResultLedger | None = None,
) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    styles = _styles()

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=letter,
        topMargin=0.7 * inch,
        bottomMargin=0.7 * inch,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        title=f"{division.name} - Schedule & Standings",
    )

    story: list = []
    story.append(Paragraph(division.name, styles["title"]))
    story.append(Paragraph(
        f"{division.season} &nbsp;&bull;&nbsp; 6-player round robin "
        f"&bull; everyone plays everyone twice (30 games / 5 weeks) "
        f"&bull; matches best of 3 legs",
        styles["subtitle"],
    ))

    standings_rows = None
    if ledger and (ledger.results or ledger.mode == "snapshot_delta"):
        standings_rows = standings_from_results(division, ledger, snapshot)
    elif snapshot:
        standings_rows = snapshot.for_division(division.name)
    story.append(Paragraph("Standings", styles["section"]))
    story.append(_standings_table(division, standings_rows))
    if ledger and ledger.results:
        source_note = (
            "Calculated from the complete local result ledger."
            if ledger.mode == "full"
            else (
                f"DartConnect standings fetched {snapshot.fetched}, plus local results."
                if snapshot
                else "Calculated from local result changes."
            )
        )
        story.append(Paragraph(
            f"{source_note} Sets: 1 match win = 1 set. "
            f"Leg +/- = legs won minus legs lost.",
            styles["footnote"],
        ))
    elif snapshot and standings_rows:
        story.append(Paragraph(
            f"Live standings from DartConnect, fetched {snapshot.fetched}. "
            f"Sets: 1 match win = 1 set. Leg +/- = legs won minus legs lost.",
            styles["footnote"],
        ))

    story.append(Paragraph("Schedule", styles["section"]))
    for week in build_schedule():
        if week.week == 3:
            story.append(PageBreak())
        story.append(KeepTogether([
            Paragraph(f"Week {week.week}", styles["week"]),
            _week_table(week, division, styles["cell"], ledger),
            Spacer(1, 4),
        ]))

    doc.build(story)
    return out_path
