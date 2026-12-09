"""Lab reading: the numbers come from the report, the flags from one table."""

from __future__ import annotations

import io

import pytest

from app.labs.parser import parse


def _pdf(lines: list[str]) -> bytes:
    """A tiny valid PDF with a real text layer, so the PDF path is exercised."""
    content = ["BT", "/F1 11 Tf", "40 800 Td", "14 TL"]
    for line in lines:
        escaped = line.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
        content.append(f"({escaped}) Tj T*")
    content.append("ET")
    stream = "\n".join(content).encode("latin-1")

    objects: list[bytes] = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]

    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{index} 0 obj\n".encode() + body + b"\nendobj\n"
    xref_at = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for offset in offsets[1:]:
        out += f"{offset:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_at}\n%%EOF\n".encode()
    return bytes(out)


REPORT = """CBC
Hemoglobin 11.2 g/dL 13.0 - 17.0
WBC 7.5 10^3/uL 4.0 - 11.0
Platelets 250 150 - 450
Fasting Blood Sugar 112 mg/dL 70 - 99
HbA1c 6.1 % 4.0 - 5.6
Vitamin D 18 ng/mL 30 - 100
TSH 2.1 mIU/L 0.4 - 4.0
"""


def test_parser_reads_each_marker_once():
    values, _ = parse(REPORT)
    ids = [value.analyte.id for value in values]
    assert ids.count("hba1c") == 1
    assert "hemoglobin" in ids
    # "HbA1c" must never also land as plain hemoglobin.
    assert ids.count("hemoglobin") == 1


def test_parser_flags_out_of_range_with_the_band_name():
    values, _ = parse(REPORT)
    by_id = {value.analyte.id: value for value in values}
    assert by_id["hemoglobin"].status == "low"
    assert by_id["glucose_fasting"].status == "high"
    assert by_id["glucose_fasting"].label_en == "pre-diabetes range"
    assert by_id["vitamin_d"].status == "low"
    assert by_id["vitamin_d"].label_en == "deficiency"
    assert by_id["tsh"].status == "normal"


def test_report_range_beats_the_built_in_one():
    # 12.5 would be low against the built-in male range (13.0) and normal here.
    values, _ = parse("Hemoglobin 12.5 g/dL 11.0 - 15.0")
    assert values[0].status == "normal"
    assert values[0].from_report_range is True


def test_arabic_digits_and_names():
    values, _ = parse("الهيموجلوبين ١١٫٢\nفيتامين د ١٨")
    by_id = {value.analyte.id: value for value in values}
    assert by_id["hemoglobin"].value == pytest.approx(11.2)
    assert by_id["vitamin_d"].value == pytest.approx(18.0)
    assert by_id["vitamin_d"].status == "low"


def test_mmol_conversion_for_glucose():
    values, _ = parse("Fasting glucose 5.6 mmol/L")
    assert values[0].value == pytest.approx(100.9, abs=0.2)
    assert values[0].converted_from == "mmol/L"


def test_unknown_unit_is_not_compared_against_the_wrong_scale():
    values, _ = parse("Creatinine 5 g/L")
    assert values[0].status == "check"


def test_absurd_value_is_dropped_not_shown():
    values, _ = parse("Hemoglobin 112 g/dL")
    assert values == []


def test_read_text_endpoint(client):
    response = client.post("/v1/labs/read-text", json={"text": REPORT, "lang": "ar", "sex": "male"})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["read_count"] == 7
    assert set(body["out_of_range"]) == {"hemoglobin", "glucose_fasting", "hba1c", "vitamin_d"}
    assert body["not_medical_advice"] is True
    assert "مش تشخيص" in body["disclaimer_ar"]
    assert body["summary_ar"].startswith("قرينا")
    assert "الطبيب" in body["summary_ar"]


def test_read_pdf_upload(client):
    response = client.post(
        "/v1/labs/read",
        files={"file": ("result.pdf", _pdf(REPORT.splitlines()), "application/pdf")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "pdf"
    assert body["read_count"] == 7


def test_photo_without_ocr_asks_for_typed_values(client, image_bytes):
    response = client.post(
        "/v1/labs/read",
        files={"file": ("report.jpg", image_bytes(), "image/jpeg")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "needs_text"
    assert body["values"] == []
    assert "اكتب" in body["summary_ar"]


def test_typed_text_rescues_a_photo_the_service_cannot_read(client, image_bytes):
    response = client.post(
        "/v1/labs/read",
        files={"file": ("report.jpg", image_bytes(), "image/jpeg")},
        data={"text": "Hemoglobin 11.2"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_unsupported_file_type(client):
    response = client.post(
        "/v1/labs/read",
        files={"file": ("result.docx", b"not a lab", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert response.status_code == 415


def test_missing_input(client):
    assert client.post("/v1/labs/read").status_code == 400


def test_file_too_large(client):
    big = b"0" * (12 * 1024 * 1024 + 1)
    response = client.post("/v1/labs/read", files={"file": ("big.pdf", big, "application/pdf")})
    assert response.status_code == 413


def test_text_with_no_markers(client):
    body = client.post("/v1/labs/read-text", json={"text": "hello there", "lang": "en"}).json()
    assert body["status"] == "empty"
    assert body["values"] == []
