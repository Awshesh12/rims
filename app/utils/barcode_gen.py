"""Generate barcode label PDFs for printing."""
import io
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.lib import colors

try:
    import barcode
    from barcode.writer import ImageWriter
    HAS_BARCODE = True
except ImportError:
    HAS_BARCODE = False


def generate_barcode_image(barcode_value: str) -> bytes | None:
    """Returns PNG bytes of barcode or None if library unavailable."""
    if not HAS_BARCODE:
        return None
    try:
        EAN = barcode.get_barcode_class("ean13" if len(barcode_value) == 13 else "code128")
        buf = io.BytesIO()
        EAN(barcode_value, writer=ImageWriter()).write(buf)
        return buf.getvalue()
    except Exception:
        return None


def generate_label_sheet(products_with_qty: list, settings: dict) -> bytes:
    """
    Generate A4 PDF sheet with barcode labels.
    products_with_qty: list of (product, qty) tuples
    """
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    page_w, page_h = A4

    currency = settings.get("currency_symbol", "₹")

    # Label dimensions
    label_w = 60 * mm
    label_h = 30 * mm
    margin_x = 15 * mm
    margin_y = 15 * mm
    gap_x = 5 * mm
    gap_y = 5 * mm
    cols = int((page_w - 2 * margin_x + gap_x) / (label_w + gap_x))
    rows_per_page = int((page_h - 2 * margin_y + gap_y) / (label_h + gap_y))

    col = 0
    row = 0

    for product, qty in products_with_qty:
        for _ in range(qty):
            x = margin_x + col * (label_w + gap_x)
            y = page_h - margin_y - (row + 1) * (label_h + gap_y) + gap_y

            # Draw border
            c.setStrokeColor(colors.grey)
            c.setLineWidth(0.5)
            c.rect(x, y, label_w, label_h)

            # Product name
            c.setFont("Helvetica-Bold", 8)
            name = product.name
            if len(name) > 24:
                name = name[:21] + "..."
            c.drawString(x + 2 * mm, y + label_h - 6 * mm, name)

            # SKU
            c.setFont("Helvetica", 6)
            c.drawString(x + 2 * mm, y + label_h - 11 * mm, f"SKU: {product.sku}")

            # Price
            c.setFont("Helvetica-Bold", 10)
            c.drawString(x + 2 * mm, y + 4 * mm, f"MRP: {currency}{float(product.mrp):.2f}")

            # Barcode (text representation if image not available)
            barcode_val = product.barcode or product.sku
            c.setFont("Helvetica", 6)
            c.drawCentredString(x + label_w / 2, y + 2 * mm, barcode_val)

            col += 1
            if col >= cols:
                col = 0
                row += 1
                if row >= rows_per_page:
                    c.showPage()
                    row = 0

    c.save()
    return buf.getvalue()
