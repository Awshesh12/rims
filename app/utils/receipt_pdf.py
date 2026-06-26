"""Generate PDF receipts using ReportLab."""
from decimal import Decimal
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.lib import colors
import io


RECEIPT_WIDTH = 80 * mm   # 80mm thermal-style receipt
RECEIPT_MARGIN = 5 * mm


def generate_receipt(sale, settings: dict) -> bytes:
    """Returns PDF bytes for a sale receipt."""
    buf = io.BytesIO()

    # Calculate height dynamically
    line_height = 5 * mm
    header_h = 45 * mm
    item_h = len(sale.items) * line_height + 5 * mm
    footer_h = 40 * mm
    height = header_h + item_h + footer_h

    c = canvas.Canvas(buf, pagesize=(RECEIPT_WIDTH, height))
    c.setTitle(f"Receipt {sale.bill_no}")

    y = height - 8 * mm
    currency = settings.get("currency_symbol", "₹")

    def text(x_mm, msg, size=8, bold=False, align="left"):
        nonlocal y
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        x = x_mm * mm
        if align == "center":
            c.drawCentredString(RECEIPT_WIDTH / 2, y, msg)
        elif align == "right":
            c.drawRightString(RECEIPT_WIDTH - RECEIPT_MARGIN, y, msg)
        else:
            c.drawString(x, y, msg)

    def nl(lines=1):
        nonlocal y
        y -= line_height * lines

    def line():
        nonlocal y
        c.setStrokeColor(colors.grey)
        c.setLineWidth(0.3)
        c.line(RECEIPT_MARGIN, y, RECEIPT_WIDTH - RECEIPT_MARGIN, y)
        nl(0.5)

    # --- Header ---
    shop_name = settings.get("shop_name", "My Shop")
    text(0, shop_name, size=11, bold=True, align="center")
    nl()
    addr = settings.get("shop_address", "")
    if addr:
        text(0, addr, size=7, align="center")
        nl()
    phone = settings.get("shop_phone", "")
    if phone:
        text(0, phone, size=7, align="center")
        nl()
    gstin = settings.get("shop_gstin", "")
    if gstin:
        text(0, f"GSTIN: {gstin}", size=7, align="center")
        nl()

    line()
    text(0, f"Invoice: {sale.bill_no}", size=8, bold=True)
    nl()
    text(0, f"Date: {sale.sale_date.strftime('%d-%m-%Y %H:%M')}", size=7)
    nl()
    if sale.customer:
        text(0, f"Customer: {sale.customer.name}", size=7)
        nl()
    text(0, f"Payment: {sale.payment_method.upper()}", size=7)
    nl()
    line()

    # --- Items header ---
    c.setFont("Helvetica-Bold", 7)
    c.drawString(RECEIPT_MARGIN, y, "Item")
    c.drawRightString(RECEIPT_WIDTH - RECEIPT_MARGIN, y, "Amount")
    nl()
    line()

    # --- Items ---
    for item in sale.items:
        name = item.product.name if item.product else f"Product #{item.product_id}"
        if len(name) > 28:
            name = name[:25] + "..."
        c.setFont("Helvetica", 7)
        c.drawString(RECEIPT_MARGIN, y, name)
        nl(0.7)
        qty_line = f"  {float(item.quantity):.0f} x {currency}{float(item.unit_price):.2f}"
        if item.discount > 0:
            qty_line += f" (-{currency}{float(item.discount):.2f})"
        c.drawString(RECEIPT_MARGIN, y, qty_line)
        c.drawRightString(RECEIPT_WIDTH - RECEIPT_MARGIN, y, f"{currency}{float(item.line_total):.2f}")
        nl()

    line()

    # --- Totals ---
    def total_row(label, amount, bold=False):
        nonlocal y
        c.setFont("Helvetica-Bold" if bold else "Helvetica", 7)
        c.drawString(RECEIPT_MARGIN, y, label)
        c.drawRightString(RECEIPT_WIDTH - RECEIPT_MARGIN, y, f"{currency}{float(amount):.2f}")
        nl()

    total_row("Subtotal:", sale.subtotal)
    if sale.discount and sale.discount > 0:
        total_row("Discount:", -sale.discount)
    if sale.tax_total and sale.tax_total > 0:
        total_row("GST:", sale.tax_total)
    line()
    total_row("TOTAL:", sale.grand_total, bold=True)
    nl(0.5)

    amount_paid = getattr(sale, "amount_paid", sale.grand_total)
    total_row("Paid:", amount_paid)
    change = Decimal(str(amount_paid)) - Decimal(str(sale.grand_total))
    if change > 0:
        total_row("Change:", change)

    line()
    footer = settings.get("receipt_footer", "Thank you for shopping with us!")
    if footer:
        c.setFont("Helvetica", 7)
        c.drawCentredString(RECEIPT_WIDTH / 2, y, footer)
        nl()

    if sale.is_return:
        c.setFont("Helvetica-Bold", 9)
        c.setFillColor(colors.red)
        c.drawCentredString(RECEIPT_WIDTH / 2, y, "** RETURN / REFUND **")
        c.setFillColor(colors.black)

    c.save()
    return buf.getvalue()
