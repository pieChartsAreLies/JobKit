from src.pipeline.pdf_renderer import markdown_to_pdf


def test_markdown_to_pdf_creates_file(tmp_path):
    md = "# Test Resume\n\nThis is a test."
    output = tmp_path / "test.pdf"
    markdown_to_pdf(md, output, css_path=None)
    assert output.exists()
    assert output.stat().st_size > 100


def test_markdown_to_pdf_with_css(tmp_path):
    md = "# Styled Resume\n\n- Bullet one\n- Bullet two"
    css = tmp_path / "test.css"
    css.write_text("body { font-family: sans-serif; }")
    output = tmp_path / "styled.pdf"
    markdown_to_pdf(md, output, css_path=css)
    assert output.exists()
    assert output.stat().st_size > 100
