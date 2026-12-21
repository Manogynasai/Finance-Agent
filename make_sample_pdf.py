# make_sample_pdf.py
# Makes sample_statement.pdf (fake data) from sample_statement.csv, for testing.
# Needs: pip install reportlab   (only for this script, the app doesn't need it)

import csv

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

lines = open("sample_statement.csv", encoding="utf-8").read().splitlines()
start = next(i for i, line in enumerate(lines) if line.startswith("Date,"))
rows = list(csv.reader(lines[start:]))

styles = getSampleStyleSheet()
small = styles["Normal"].clone("small", fontSize=7, leading=8)
story = [
    Paragraph("FAKE BANK LTD - Account Statement", styles["Title"]),
    Paragraph("Sample data, not a real person", styles["Normal"]),
    Spacer(1, 8),
    Paragraph("Dear Asha Verma,", styles["Normal"]),
    Paragraph("Account Number: 50100234567891 &nbsp; IFSC: FAKE0001234 &nbsp; Customer ID: 88123456", styles["Normal"]),
    Paragraph("12 MG Road, Bengaluru 560001 &nbsp; asha.verma@example.com &nbsp; +91 98450 12345", styles["Normal"]),
    Paragraph("Statement period: 01/10/2026 to 30/11/2026", styles["Normal"]),
    Spacer(1, 12),
]
data = [rows[0]] + [[r[0], Paragraph(r[1], small), r[2], r[3], r[4], Paragraph(r[5], small)] for r in rows[1:]]
table = Table(data, colWidths=[55, 200, 50, 50, 60, 110], repeatRows=1)
table.setStyle(TableStyle([
    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
    ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
    ("FONTSIZE", (0, 0), (-1, -1), 8),
    ("ALIGN", (2, 1), (-1, -1), "RIGHT"),
]))
story.append(table)
SimpleDocTemplate("sample_statement.pdf", pagesize=A4).build(story)
print("made sample_statement.pdf")
