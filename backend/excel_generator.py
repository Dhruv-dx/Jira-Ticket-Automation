import io

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

COLUMNS = ["Ticket ID", "Session ID", "Session URL", "Note", "Root Cause", "Recommended Fix", "Fixed"]
COL_WIDTHS = [15, 35, 60, 50, 30, 30, 12]
HEADER_BG = "1E3A5F"


def generate_excel(org_id: str, rows: list[dict]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = str(org_id)

    # Header row
    ws.append(COLUMNS)
    fill = PatternFill("solid", fgColor=HEADER_BG)
    font = Font(bold=True, color="FFFFFF")
    for cell in ws[1]:
        cell.fill = fill
        cell.font = font
        cell.alignment = Alignment(horizontal="center")

    for i, w in enumerate(COL_WIDTHS, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = w

    for row in rows:
        ws.append([
            row.get("ticket_id", ""),
            row.get("session_id", ""),
            row.get("session_url", ""),
            row.get("note", ""),
            "",  # Root Cause
            "",  # Recommended Fix
            "",  # Fixed
        ])

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
