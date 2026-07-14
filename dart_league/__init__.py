"""Long Island Elite PDSL schedule + standings tooling.

Layered on purpose:
  * schedule.py  -- the fixed number grid (seats 1-6), league-wide
  * divisions.py -- number -> real-name mapping, per division (swappable)
  * standings.py -- live standings data (DartConnect snapshot)
  * pdf.py       -- printable output
  * generate.py  -- CLI entry point
"""
