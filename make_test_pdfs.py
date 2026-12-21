# make_test_pdfs.py
# Makes fake statements laid out the way different banks do it, to test reader.py.
# All data is made up. Needs: pip install reportlab   (only for this script)

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

styles = getSampleStyleSheet()


def table_pdf(path, top_lines, rows, grid=True, encrypt=None):
    story = [Paragraph(line, styles["Normal"]) for line in top_lines] + [Spacer(1, 12)]
    t = Table(rows, repeatRows=1)
    if grid:
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 7)]))
    else:
        t.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 7)]))
    story.append(t)
    SimpleDocTemplate(path, pagesize=A4, encrypt=encrypt).build(story)


# 1. SBI style: Txn Date, Value Date, Description, Ref No./Cheque No., Debit, Credit, Balance
sbi = [["Txn Date", "Value\nDate", "Description", "Ref No./Cheque\nNo.", "Debit", "Credit", "Balance"],
       ["1 Oct 2026", "1 Oct 2026", "BY TRANSFER-NEFT*ACME TECH*SALARY", "NEFT123", "", "85,000.00", "1,35,000.00"],
       ["3 Oct 2026", "3 Oct 2026", "TO TRANSFER-UPI/DR/427812345678/SWIGGY/\nYESB/swiggy@icici/Food", "TRANSFER", "450.00", "", "1,34,550.00"],
       ["5 Oct 2026", "5 Oct 2026", "TO TRANSFER-UPI/DR/427812345699/RAHUL\nMEHTA/SBIN/rahul@oksbi/Lunch", "TRANSFER", "300.00", "", "1,34,250.00"],
       ["7 Oct 2026", "7 Oct 2026", "ATM WDL-ATM CASH 1234 MG ROAD", "", "2,000.00", "", "1,32,250.00"]]
table_pdf("test_statements/sbi_style.pdf",
          ["STATE BANK OF INDIA", "Account Name : MR. RAVI KUMAR", "Account Number : 00000012345678901",
           "IFSC Code : SBIN0001234", "Statement from 1 Oct 2026 to 31 Oct 2026"], sbi)

# 2. HDFC style: Date, Narration, Chq./Ref.No., Value Dt, Withdrawal Amt., Deposit Amt., Closing Balance (dd/mm/yy)
hdfc = [["Date", "Narration", "Chq./Ref.No.", "Value Dt", "Withdrawal Amt.", "Deposit Amt.", "Closing Balance"],
        ["01/10/26", "SALARY OCT ACME TECHNOLOGIES", "0000123", "01/10/26", "", "85,000.00", "90,000.00"],
        ["04/10/26", "UPI-ZOMATO-zomato@hdfcbank-HDFC0000001-", "0000124", "04/10/26", "780.00", "", "89,220.00"],
        ["", "427812345681-Dinner", "", "", "", "", ""],
        ["06/10/26", "UPI-PRIYA SHARMA-priya@okaxis-UTIB0000001", "0000125", "06/10/26", "", "600.00", "89,820.00"]]
table_pdf("test_statements/hdfc_style.pdf",
          ["HDFC BANK Ltd.", "MR ANIL SHARMA", "Account No : 50100000000001", "IFSC : HDFC0000001"], hdfc)

# 3. ICICI style: one Amount column plus a Dr/Cr column, dates like 02-Oct-2026, password protected
icici = [["S No.", "Transaction Date", "Transaction Remarks", "Amount (INR)", "Dr / Cr", "Balance (INR)"],
         ["1", "02-Oct-2026", "UPI/427812345690/AMAZON PAY/amazon@apl", "3,499.00", "DR", "46,501.00"],
         ["2", "05-Oct-2026", "NEFT-INTEREST CREDIT", "312.00", "CR", "46,813.00"]]
table_pdf("test_statements/icici_style_locked.pdf",
          ["ICICI Bank Limited", "Customer Name: Meera Iyer", "Account Number: XXXXXXXX1234"], icici, encrypt="meera1990")

# 4. No table lines at all, just text (the balance tells us money in or out)
c = canvas.Canvas("test_statements/text_only.pdf", pagesize=A4)
lines = ["AXIS BANK", "Customer: Kiran Rao", "Opening Balance 10,000.00",
         "Tran Date  Particulars  Debit  Credit  Balance",
         "10-10-2026  UPI/P2M/427812345700/BIGBASKET/Groceries  2,310.50  7,689.50",
         "12-10-2026  NEFT/ACME/SALARY OCTOBER  50,000.00  57,689.50",
         "14-10-2026  POS 4321XXXX9876 UBER INDIA  320.00  57,369.50"]
y = 800
for line in lines:
    c.drawString(40, y, line)
    y -= 18
c.save()

# 5. US style, text only: MM/DD dates without a year, one Amount column (negative = money out), dollars
c = canvas.Canvas("test_statements/us_style.pdf", pagesize=A4)
lines = ["Sample National Bank, N.A.", "March 14, 2026 through April 13, 2026", "Account Number: 000000000000000",
         "JORDAN SAMPLE", "123 FAKE ST APT 1", "SPRINGFIELD IL 62701-0000",
         "TRANSACTION DETAIL", "DATE DESCRIPTION AMOUNT BALANCE", "Beginning Balance $1,000.00",
         "03/15 Zelle Payment From Alex Example Ref0Ab1Cd2 250.00 1,250.00",
         "03/17 Card Purchase 03/16 Burger Barn #123 Springfield IL Card 1111 -24.50 1,225.50",
         "03/20 Card Purchase With Pin 03/20 Wal-Mart #0001 Springfield IL Card -80.25 1,145.25",
         "1111",
         "03/22 Zelle Payment To Sam 12345678901 -40.00 1,105.25",
         "04/01 Recurring Card Purchase 03/31 Netflix.Com 866-000-0000 CA Card 1111 -15.49 1,089.76",
         "04/02 Payroll Direct Dep Acme Inc 1,500.00 2,589.76",
         "Ending Balance $2,589.76"]
y = 800
for line in lines:
    c.drawString(40, y, line)
    y -= 18
c.save()
print("made test_statements/*.pdf")
