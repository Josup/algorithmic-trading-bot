"""
Generate Google Sheets templates and export as shareable links.
Each template is created as a proper spreadsheet with formulas.

Since we can't create Google Sheets via API without OAuth,
we generate the templates as Excel (.xlsx) files that users
can upload to Google Sheets, OR we provide pre-built Google
Sheets links (duplicatable templates).

For the Etsy listing, we deliver a PDF instruction sheet
with the Google Sheets link to copy the template.
"""

import json
import os
from pathlib import Path
from openpyxl import Workbook
from openpyxl.styles import (
    PatternFill, Font, Alignment, Border, Side
)
from openpyxl.utils import get_column_letter
from openpyxl.chart import BarChart, Reference
import openpyxl.chart as xl_chart

OUTPUT_DIR = Path(__file__).parent.parent / "output" / "sheets"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Color palette
COLORS = {
    "primary":    "1a1a2e",  # dark navy
    "secondary":  "16213e",
    "accent":     "0f3460",
    "highlight":  "e94560",
    "light_bg":   "f8f9fa",
    "mid_bg":     "e9ecef",
    "white":      "ffffff",
    "green":      "28a745",
    "red":        "dc3545",
    "yellow":     "ffc107",
    "text_dark":  "212529",
    "text_light":  "6c757d",
}

def style_header(ws, row, cols, text, color="primary", font_color="ffffff", size=12):
    """Apply header styling to a merged row."""
    ws.merge_cells(f"A{row}:{get_column_letter(cols)}{row}")
    cell = ws[f"A{row}"]
    cell.value = text
    cell.fill = PatternFill("solid", fgColor=COLORS[color])
    cell.font = Font(bold=True, color=COLORS[font_color], size=size)
    cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[row].height = 30

def style_subheader(ws, row, cols, bgcolor="mid_bg"):
    """Style a row as a subheader."""
    for col in range(1, cols + 1):
        cell = ws.cell(row=row, column=col)
        cell.fill = PatternFill("solid", fgColor=COLORS[bgcolor])
        cell.font = Font(bold=True, color=COLORS["text_dark"], size=10)
        cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[row].height = 22

def thin_border():
    thin = Side(style="thin", color="dee2e6")
    return Border(left=thin, right=thin, top=thin, bottom=thin)


def generate_budget_tracker():
    """Monthly Budget Tracker spreadsheet."""
    wb = Workbook()

    months = ["January","February","March","April","May","June",
              "July","August","September","October","November","December"]

    # Dashboard sheet
    ws = wb.active
    ws.title = "📊 Dashboard"
    ws.column_dimensions["A"].width = 28
    for col in ["B","C","D","E","F","G","H","I","J","K","L","M","N"]:
        ws.column_dimensions[col].width = 14

    style_header(ws, 1, 13, "💰 MONTHLY BUDGET TRACKER 2026", "primary", "white", 14)

    # Summary row headers
    row = 3
    ws[f"A{row}"] = "Category"
    for i, m in enumerate(months):
        ws.cell(row=row, column=i+2).value = m[:3]
    style_subheader(ws, row, 13, "accent")
    # Set text color white for accent bg
    for col in range(1, 14):
        ws.cell(row=row, column=col).font = Font(bold=True, color="ffffff", size=10)

    # Income rows
    row = 4
    ws[f"A{row}"] = "💵 INCOME"
    ws[f"A{row}"].font = Font(bold=True, color=COLORS["green"], size=10)

    income_cats = ["Primary Income", "Side Income", "Other Income", "Total Income"]
    for cat in income_cats:
        row += 1
        ws[f"A{row}"] = cat
        ws[f"A{row}"].font = Font(bold=(cat=="Total Income"), size=10)
        for col in range(2, 14):
            cell = ws.cell(row=row, column=col)
            if cat == "Total Income":
                cell.value = f"=SUM({get_column_letter(col)}{row-3}:{get_column_letter(col)}{row-1})"
                cell.font = Font(bold=True, color=COLORS["green"])
            cell.number_format = '"$"#,##0.00'
            cell.fill = PatternFill("solid", fgColor=COLORS["light_bg"] if cat != "Total Income" else "d4edda")
            cell.border = thin_border()

    # Expenses
    row += 2
    ws[f"A{row}"] = "💸 EXPENSES"
    ws[f"A{row}"].font = Font(bold=True, color=COLORS["red"], size=10)

    expense_cats = ["Housing/Rent", "Utilities", "Groceries", "Transportation",
                    "Insurance", "Entertainment", "Dining Out", "Subscriptions",
                    "Health/Medical", "Personal Care", "Clothing", "Other",
                    "Total Expenses"]
    expense_start = row + 1
    for cat in expense_cats:
        row += 1
        ws[f"A{row}"] = cat
        ws[f"A{row}"].font = Font(bold=(cat=="Total Expenses"), size=10)
        for col in range(2, 14):
            cell = ws.cell(row=row, column=col)
            if cat == "Total Expenses":
                cell.value = f"=SUM({get_column_letter(col)}{expense_start}:{get_column_letter(col)}{row-1})"
                cell.font = Font(bold=True, color=COLORS["red"])
                cell.fill = PatternFill("solid", fgColor="f8d7da")
            else:
                cell.fill = PatternFill("solid", fgColor=COLORS["light_bg"])
            cell.number_format = '"$"#,##0.00'
            cell.border = thin_border()

    # Net savings row
    net_row = row + 2
    ws[f"A{net_row}"] = "💰 NET SAVINGS"
    ws[f"A{net_row}"].font = Font(bold=True, size=11)
    total_income_row = expense_start - 2
    total_expense_row = row
    for col in range(2, 14):
        cell = ws.cell(row=net_row, column=col)
        cell.value = f"={get_column_letter(col)}{total_income_row}-{get_column_letter(col)}{total_expense_row}"
        cell.number_format = '"$"#,##0.00'
        cell.font = Font(bold=True, size=11)
        cell.fill = PatternFill("solid", fgColor="cce5ff")
        cell.border = thin_border()

    # Monthly sheets
    for month in months:
        mws = wb.create_sheet(month[:3])
        mws.column_dimensions["A"].width = 25
        mws.column_dimensions["B"].width = 18
        mws.column_dimensions["C"].width = 18
        mws.column_dimensions["D"].width = 20

        style_header(mws, 1, 4, f"💰 {month.upper()} 2026 BUDGET", "primary", "white", 13)

        mws["A3"] = "INCOME"; mws["B3"] = "Budgeted"; mws["C3"] = "Actual"; mws["D3"] = "Difference"
        style_subheader(mws, 3, 4, "accent")
        for col in range(1, 5):
            mws.cell(row=3, column=col).font = Font(bold=True, color="ffffff", size=10)

        inc_rows = ["Primary Income", "Side Income", "Other Income", "TOTAL INCOME"]
        for i, cat in enumerate(inc_rows):
            r = 4 + i
            mws[f"A{r}"] = cat
            for col in range(2, 5):
                cell = mws.cell(row=r, column=col)
                cell.number_format = '"$"#,##0.00'
                cell.border = thin_border()
                cell.fill = PatternFill("solid", fgColor="d4edda" if cat == "TOTAL INCOME" else COLORS["light_bg"])
            if cat == "TOTAL INCOME":
                mws[f"B{r}"] = f"=SUM(B4:B{r-1})"
                mws[f"C{r}"] = f"=SUM(C4:C{r-1})"
                mws[f"D{r}"] = f"=C{r}-B{r}"
                mws[f"A{r}"].font = Font(bold=True, size=10)

        exp_start = 4 + len(inc_rows) + 2
        mws[f"A{exp_start-1}"] = "EXPENSES"
        mws[f"A{exp_start-1}"].font = Font(bold=True, color=COLORS["red"], size=10)
        mws[f"B{exp_start-1}"] = "Budgeted"
        mws[f"C{exp_start-1}"] = "Actual"
        mws[f"D{exp_start-1}"] = "Difference"
        style_subheader(mws, exp_start-1, 4, "mid_bg")

        exp_cats = ["Housing/Rent", "Utilities", "Groceries", "Transportation",
                    "Insurance", "Entertainment", "Dining Out", "Subscriptions",
                    "Health/Medical", "Personal Care", "Clothing", "Other", "TOTAL EXPENSES"]
        for i, cat in enumerate(exp_cats):
            r = exp_start + i
            mws[f"A{r}"] = cat
            for col in range(2, 5):
                cell = mws.cell(row=r, column=col)
                cell.number_format = '"$"#,##0.00'
                cell.border = thin_border()
                cell.fill = PatternFill("solid", fgColor="f8d7da" if cat == "TOTAL EXPENSES" else COLORS["light_bg"])
            if cat == "TOTAL EXPENSES":
                mws[f"B{r}"] = f"=SUM(B{exp_start}:B{r-1})"
                mws[f"C{r}"] = f"=SUM(C{exp_start}:C{r-1})"
                mws[f"D{r}"] = f"=C{r}-B{r}"
                mws[f"A{r}"].font = Font(bold=True, size=10)

    path = OUTPUT_DIR / "monthly_budget_tracker_2026.xlsx"
    wb.save(path)
    print(f"✅ Generated: {path.name}")
    return path


def generate_habit_tracker():
    """Monthly Habit Tracker spreadsheet."""
    wb = Workbook()
    ws = wb.active
    ws.title = "🎯 Habit Tracker"

    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["B"].width = 12
    for i in range(3, 35):
        ws.column_dimensions[get_column_letter(i)].width = 4

    style_header(ws, 1, 34, "🎯 HABIT TRACKER 2026", "primary", "white", 14)

    months = ["January","February","March","April","May","June",
              "July","August","September","October","November","December"]

    current_row = 3
    for month in months:
        # Month header
        import calendar
        days_in_month = calendar.monthrange(2026, months.index(month)+1)[1]

        ws.merge_cells(f"A{current_row}:{get_column_letter(days_in_month+2)}{current_row}")
        cell = ws[f"A{current_row}"]
        cell.value = f"📅 {month.upper()} 2026"
        cell.fill = PatternFill("solid", fgColor=COLORS["accent"])
        cell.font = Font(bold=True, color="ffffff", size=11)
        cell.alignment = Alignment(horizontal="left", vertical="center")
        ws.row_dimensions[current_row].height = 25
        current_row += 1

        # Column headers
        ws[f"A{current_row}"] = "Habit"
        ws[f"B{current_row}"] = "✅ Total"
        for d in range(1, days_in_month + 1):
            ws.cell(row=current_row, column=d+2).value = d
        style_subheader(ws, current_row, days_in_month + 2, "mid_bg")
        current_row += 1

        # Habit rows
        habits = ["🏋️ Exercise", "💧 Drink Water (8 cups)", "📚 Read (30 min)",
                  "🧘 Meditate", "🥗 Eat Healthy", "😴 Sleep 8 hours",
                  "📝 Journal", "🚫 No Social Media", "💊 Vitamins", "Other"]
        for habit in habits:
            ws[f"A{current_row}"] = habit
            ws[f"A{current_row}"].font = Font(size=9)
            # Total formula
            end_col = get_column_letter(days_in_month + 2)
            ws[f"B{current_row}"] = f'=COUNTIF(C{current_row}:{end_col}{current_row},"✓")'
            ws[f"B{current_row}"].font = Font(bold=True, color=COLORS["green"])
            ws[f"B{current_row}"].alignment = Alignment(horizontal="center")

            for d in range(1, days_in_month + 1):
                cell = ws.cell(row=current_row, column=d+2)
                cell.alignment = Alignment(horizontal="center")
                cell.border = thin_border()
                cell.fill = PatternFill("solid", fgColor=COLORS["light_bg"])

            ws.row_dimensions[current_row].height = 18
            current_row += 1

        current_row += 2  # space between months

    path = OUTPUT_DIR / "habit_tracker_2026.xlsx"
    wb.save(path)
    print(f"✅ Generated: {path.name}")
    return path


def generate_workout_log():
    """Workout Log & Fitness Tracker."""
    wb = Workbook()

    # Workout Log sheet
    ws = wb.active
    ws.title = "💪 Workout Log"
    ws.column_dimensions["A"].width = 12
    ws.column_dimensions["B"].width = 25
    ws.column_dimensions["C"].width = 14
    ws.column_dimensions["D"].width = 10
    ws.column_dimensions["E"].width = 10
    ws.column_dimensions["F"].width = 10
    ws.column_dimensions["G"].width = 12
    ws.column_dimensions["H"].width = 20

    style_header(ws, 1, 8, "💪 WORKOUT LOG & FITNESS TRACKER 2026", "primary", "white", 14)

    headers = ["Date", "Exercise", "Muscle Group", "Sets", "Reps", "Weight (lbs)", "Volume", "Notes"]
    for i, h in enumerate(headers):
        cell = ws.cell(row=3, column=i+1)
        cell.value = h
    style_subheader(ws, 3, 8, "accent")
    for col in range(1, 9):
        ws.cell(row=3, column=col).font = Font(bold=True, color="ffffff", size=10)

    # Pre-fill some example rows
    exercises = [
        ("Bench Press", "Chest"), ("Squat", "Legs"), ("Deadlift", "Back"),
        ("Pull-ups", "Back"), ("Shoulder Press", "Shoulders"), ("Barbell Row", "Back"),
        ("Dumbbell Curl", "Biceps"), ("Tricep Dip", "Triceps"), ("Leg Press", "Legs"),
        ("Lat Pulldown", "Back"), ("Incline Press", "Chest"), ("Romanian Deadlift", "Legs")
    ]
    for i, (ex, muscle) in enumerate(exercises):
        r = 4 + i
        ws[f"A{r}"] = "mm/dd/yyyy"
        ws[f"A{r}"].font = Font(color=COLORS["text_light"], italic=True, size=9)
        ws[f"B{r}"] = ex
        ws[f"C{r}"] = muscle
        ws[f"D{r}"] = 3
        ws[f"E{r}"] = 10
        ws[f"F{r}"] = ""
        ws[f"G{r}"] = f"=D{r}*E{r}*IF(F{r}=\"\",0,F{r})"
        ws[f"G{r}"].number_format = "#,##0"
        for col in range(1, 9):
            cell = ws.cell(row=r, column=col)
            cell.border = thin_border()
            cell.fill = PatternFill("solid", fgColor=COLORS["light_bg"] if i % 2 == 0 else COLORS["white"])
            cell.alignment = Alignment(horizontal="center" if col > 1 else "left", vertical="center")

    # PR Tracker sheet
    pr = wb.create_sheet("🏆 PR Tracker")
    pr.column_dimensions["A"].width = 25
    for col in ["B","C","D","E","F","G"]:
        pr.column_dimensions[col].width = 14

    style_header(pr, 1, 7, "🏆 PERSONAL RECORDS (PRs)", "highlight", "white", 13)

    pr_headers = ["Exercise", "Jan", "Feb", "Mar", "Apr", "May", "Jun"]
    for i, h in enumerate(pr_headers):
        pr.cell(row=3, column=i+1).value = h
    style_subheader(pr, 3, 7, "mid_bg")

    big_lifts = ["Bench Press (1RM)", "Squat (1RM)", "Deadlift (1RM)",
                 "Overhead Press (1RM)", "Pull-ups (max reps)", "Push-ups (max reps)"]
    for i, lift in enumerate(big_lifts):
        r = 4 + i
        pr[f"A{r}"] = lift
        pr[f"A{r}"].font = Font(bold=True, size=10)
        for col in range(2, 8):
            cell = pr.cell(row=r, column=col)
            cell.number_format = "#,##0"
            cell.border = thin_border()
            cell.alignment = Alignment(horizontal="center")
            cell.fill = PatternFill("solid", fgColor=COLORS["light_bg"])

    # Body Stats sheet
    body = wb.create_sheet("📏 Body Stats")
    body.column_dimensions["A"].width = 20
    for col in ["B","C","D","E","F","G","H","I","J","K","L","M","N"]:
        body.column_dimensions[col].width = 12

    style_header(body, 1, 13, "📏 BODY MEASUREMENTS TRACKER", "accent", "white", 13)

    months = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
    body["A3"] = "Measurement"
    for i, m in enumerate(months):
        body.cell(row=3, column=i+2).value = m
    style_subheader(body, 3, 13, "mid_bg")

    stats = ["Weight (lbs)", "Body Fat %", "Chest (in)", "Waist (in)",
             "Hips (in)", "Arms (in)", "Thighs (in)", "Calves (in)"]
    for i, stat in enumerate(stats):
        r = 4 + i
        body[f"A{r}"] = stat
        body[f"A{r}"].font = Font(size=10)
        for col in range(2, 14):
            cell = body.cell(row=r, column=col)
            cell.border = thin_border()
            cell.fill = PatternFill("solid", fgColor=COLORS["light_bg"] if i % 2 == 0 else COLORS["white"])
            cell.alignment = Alignment(horizontal="center")

    path = OUTPUT_DIR / "workout_log_fitness_tracker_2026.xlsx"
    wb.save(path)
    print(f"✅ Generated: {path.name}")
    return path


def generate_invoice_template():
    """Professional Invoice Template."""
    wb = Workbook()
    ws = wb.active
    ws.title = "📄 Invoice"

    ws.column_dimensions["A"].width = 5
    ws.column_dimensions["B"].width = 20
    ws.column_dimensions["C"].width = 35
    ws.column_dimensions["D"].width = 12
    ws.column_dimensions["E"].width = 12
    ws.column_dimensions["F"].width = 14

    # Header
    ws.merge_cells("B1:D3")
    ws["B1"] = "YOUR BUSINESS NAME"
    ws["B1"].font = Font(bold=True, size=18, color=COLORS["primary"])
    ws["B1"].alignment = Alignment(horizontal="left", vertical="center")

    ws.merge_cells("E1:F1")
    ws["E1"] = "INVOICE"
    ws["E1"].font = Font(bold=True, size=22, color=COLORS["highlight"])
    ws["E1"].alignment = Alignment(horizontal="right", vertical="center")
    ws.row_dimensions[1].height = 35

    # Invoice details
    ws["E4"] = "Invoice #:"
    ws["E4"].font = Font(bold=True, size=10)
    ws["F4"] = "INV-001"
    ws["F4"].font = Font(size=10)

    ws["E5"] = "Date:"
    ws["E5"].font = Font(bold=True, size=10)
    ws["F5"] = "=TODAY()"
    ws["F5"].number_format = "MM/DD/YYYY"

    ws["E6"] = "Due Date:"
    ws["E6"].font = Font(bold=True, size=10)
    ws["F6"] = "=TODAY()+30"
    ws["F6"].number_format = "MM/DD/YYYY"

    ws["E7"] = "Status:"
    ws["E7"].font = Font(bold=True, size=10)
    ws["F7"] = "UNPAID"
    ws["F7"].font = Font(bold=True, color=COLORS["red"])

    # Bill To
    ws["B6"] = "BILL TO:"
    ws["B6"].font = Font(bold=True, size=10, color=COLORS["text_light"])
    ws["B7"] = "Client Name"
    ws["B7"].font = Font(size=11, bold=True)
    ws["B8"] = "Client Address"
    ws["B9"] = "City, State ZIP"
    ws["B10"] = "client@email.com"

    # Line items header
    row = 13
    ws.merge_cells(f"B{row}:C{row}")
    ws[f"B{row}"] = "Description"
    ws[f"D{row}"] = "Qty"
    ws[f"E{row}"] = "Rate"
    ws[f"F{row}"] = "Amount"
    for col in ["B","C","D","E","F"]:
        cell = ws[f"{col}{row}"]
        cell.fill = PatternFill("solid", fgColor=COLORS["primary"])
        cell.font = Font(bold=True, color="ffffff", size=10)
        cell.alignment = Alignment(horizontal="center" if col != "B" else "left", vertical="center")
        cell.border = thin_border()
    ws.row_dimensions[row].height = 25

    # Line item rows
    for i in range(8):
        r = row + 1 + i
        ws.merge_cells(f"B{r}:C{r}")
        ws[f"B{r}"] = f"Service/Product {i+1}" if i == 0 else ""
        ws[f"D{r}"] = 1 if i == 0 else None
        ws[f"E{r}"].number_format = '"$"#,##0.00'
        ws[f"F{r}"] = f"=IF(D{r}=\"\",\"\",D{r}*E{r})"
        ws[f"F{r}"].number_format = '"$"#,##0.00'
        for col in ["B","C","D","E","F"]:
            cell = ws[f"{col}{r}"]
            cell.border = thin_border()
            cell.fill = PatternFill("solid", fgColor=COLORS["light_bg"] if i % 2 == 0 else COLORS["white"])
            cell.alignment = Alignment(horizontal="center" if col in ["D","E","F"] else "left")

    # Totals
    subtotal_row = row + 9
    tax_row = subtotal_row + 1
    total_row = tax_row + 1
    last_item_row = row + 8

    ws[f"E{subtotal_row}"] = "Subtotal:"
    ws[f"E{subtotal_row}"].font = Font(bold=True, size=10)
    ws[f"F{subtotal_row}"] = f"=SUM(F{row+1}:F{last_item_row})"
    ws[f"F{subtotal_row}"].number_format = '"$"#,##0.00'

    ws[f"E{tax_row}"] = "Tax (0%):"
    ws[f"E{tax_row}"].font = Font(size=10)
    ws[f"F{tax_row}"] = f"=F{subtotal_row}*0"
    ws[f"F{tax_row}"].number_format = '"$"#,##0.00'

    ws.merge_cells(f"E{total_row}:E{total_row}")
    ws[f"E{total_row}"] = "TOTAL DUE:"
    ws[f"E{total_row}"].font = Font(bold=True, size=12)
    ws[f"E{total_row}"].fill = PatternFill("solid", fgColor=COLORS["primary"])
    ws[f"E{total_row}"].font = Font(bold=True, size=12, color="ffffff")
    ws[f"F{total_row}"] = f"=F{subtotal_row}+F{tax_row}"
    ws[f"F{total_row}"].number_format = '"$"#,##0.00'
    ws[f"F{total_row}"].font = Font(bold=True, size=12)
    ws[f"F{total_row}"].fill = PatternFill("solid", fgColor="cce5ff")
    ws.row_dimensions[total_row].height = 28

    # Notes
    notes_row = total_row + 3
    ws[f"B{notes_row}"] = "Notes / Payment Terms:"
    ws[f"B{notes_row}"].font = Font(bold=True, size=10, color=COLORS["text_light"])
    ws[f"B{notes_row+1}"] = "Payment due within 30 days. Thank you for your business!"
    ws[f"B{notes_row+1}"].font = Font(italic=True, size=10)

    path = OUTPUT_DIR / "freelancer_invoice_template.xlsx"
    wb.save(path)
    print(f"✅ Generated: {path.name}")
    return path


if __name__ == "__main__":
    print("Generating spreadsheet templates...\n")
    try:
        from openpyxl import Workbook
        generate_budget_tracker()
        generate_habit_tracker()
        generate_workout_log()
        generate_invoice_template()
        print(f"\n✅ All templates generated in: {OUTPUT_DIR}")
    except ImportError:
        print("Installing openpyxl...")
        import subprocess
        subprocess.run(["pip3", "install", "openpyxl", "--break-system-packages", "-q"])
        from openpyxl import Workbook
        generate_budget_tracker()
        generate_habit_tracker()
        generate_workout_log()
        generate_invoice_template()
        print(f"\n✅ All templates generated in: {OUTPUT_DIR}")
