from fpdf import FPDF

def clean_text(text: str) -> str:
    if not text:
        return ""
    replacements = {
        "\u2013": "-",   # en-dash (–)
        "\u2014": "-",   # em-dash (—)
        "\u2018": "'",   # left single quote
        "\u2019": "'",   # right single quote
        "\u201c": '"',   # left double quote
        "\u201d": '"',   # right double quote
        "\u2022": "*",   # bullet point (•)
        "\u2026": "...", # ellipsis (…)
        "\u00a0": " ",   # non-breaking space
        "\u20b9": "Rs.", # rupee symbol (₹)
    }
    for bad, good in replacements.items():
        text = text.replace(bad, good)
    # Strip any remaining non-latin-1 characters (like emojis) safely
    return text.encode("latin-1", "ignore").decode("latin-1")

def create_research_pdf(topic: str, summary: str, sources: list) -> bytes:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    # Title
    pdf.set_font("helvetica", "B", 16)
    pdf.multi_cell(0, 10, clean_text(f"CipherLens Research Report: {topic}"))
    pdf.ln(4)

    # Summary Body
    pdf.set_font("helvetica", "", 11)
    pdf.multi_cell(0, 6, clean_text(summary))
    pdf.ln(6)

    # Verified Sources
    if sources:
        pdf.set_font("helvetica", "B", 13)
        pdf.cell(0, 8, "Verified Source Citations", ln=True)
        pdf.ln(2)
        pdf.set_font("helvetica", "", 10)
        for idx, src in enumerate(sources, 1):
            title = clean_text(src.get("title", "Source"))
            uri = clean_text(src.get("uri", ""))
            pdf.multi_cell(0, 6, f"[{idx}] {title}\n    URL: {uri}")
            pdf.ln(2)

    return bytes(pdf.output())