from io import BytesIO
from reportlab.lib.pagesizes import A5
from reportlab.pdfgen import canvas
from app.models import JobTicket

def generate_job_receipt_pdf(job: JobTicket) -> BytesIO:
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=A5)
    width, height = A5

    # Header
    c.setFont("Helvetica-Bold", 15)
    c.drawString(30, height - 40, "REPAIRFLOW WORKSHOP RECEIPT")

    c.setFont("Helvetica", 9)
    c.drawString(30, height - 55, "IT & Equipment Repair Center · Kampala, Uganda")
    c.line(30, height - 63, width - 30, height - 63)

    # Ticket Metadata
    y = height - 85
    c.setFont("Helvetica-Bold", 11)
    c.drawString(30, y, f"Ticket Code: {job.ticket_code}")
    c.setFont("Helvetica", 10)
    c.drawString(240, y, f"Status: {job.status.value.upper()}")

    y -= 20
    c.drawString(30, y, f"Date Logged: {job.created_at.strftime('%Y-%m-%d %H:%M UTC')}")

    # Device & Issue Details
    y -= 28
    c.setFont("Helvetica-Bold", 10)
    c.drawString(30, y, "Device & Fault Summary")
    c.line(30, y - 5, width - 30, y - 5)

    y -= 20
    c.setFont("Helvetica", 10)
    c.drawString(30, y, f"Device: {job.device_name}")
    y -= 16
    c.drawString(30, y, f"Serial No: {job.serial_number or 'N/A'}")
    y -= 16
    c.drawString(30, y, f"Issue: {job.issue_description[:65]}")

    # Billing Summary (UGX)
    balance = max(0, job.estimated_cost_ugx - job.deposit_paid_ugx)
    y -= 30
    c.setFont("Helvetica-Bold", 10)
    c.drawString(30, y, "Billing Summary (UGX)")
    c.line(30, y - 5, width - 30, y - 5)

    y -= 20
    c.setFont("Helvetica", 10)
    c.drawString(30, y, f"Estimated Repair Cost:   UGX {job.estimated_cost_ugx:,}")
    y -= 16
    c.drawString(30, y, f"Deposit / Amount Paid:   UGX {job.deposit_paid_ugx:,}")
    y -= 18
    c.setFont("Helvetica-Bold", 11)
    c.drawString(30, y, f"Balance Due on Pickup:   UGX {balance:,}")

    # Footer
    c.setFont("Helvetica-Oblique", 8)
    c.drawString(30, 35, "Please present this ticket code upon device collection.")

    c.showPage()
    c.save()
    buffer.seek(0)
    return buffer
