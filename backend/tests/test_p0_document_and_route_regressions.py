from __future__ import annotations

import zipfile
from io import BytesIO

import pytest
from fastapi.testclient import TestClient

from app.core.config import AppSettings
from app.main import create_app
from app.requirements.document_parser import (
    MAX_DOCUMENT_BYTES,
    DocumentParseError,
    parse_requirement_document,
)
from tests.test_phase1 import project_payload


def _minimal_docx(text: str) -> bytes:
    document_xml = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body><w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>{text}</w:t></w:r></w:p></w:body>
</w:document>'''
    output = BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("word/document.xml", document_xml)
    return output.getvalue()


def test_o2_document_parser_handles_html_docx_yaml_fallback_and_legacy_encoding():
    html = parse_requirement_document(
        filename="requirement.html",
        data=(
            b"<h1>Item API</h1><script>secret()</script>"
            b"<p>GET /items/{id}</p>"
        ),
    )
    assert html.content == "Item API\n\nGET /items/{id}"
    assert "secret" not in html.content

    docx = parse_requirement_document(
        filename="requirement.docx",
        data=_minimal_docx("Item API"),
    )
    assert docx.content == "# Item API"
    assert docx.sections[0].title == "Item API"

    yaml_fallback = parse_requirement_document(
        filename="requirement.yaml",
        data="需求说明：\n  - 查询商品\n broken: [".encode("utf-8"),
    )
    assert "broken: [" in yaml_fallback.content
    assert any("保留原文" in warning for warning in yaml_fallback.warnings)

    gb18030 = parse_requirement_document(
        filename="requirement.txt",
        data="商品查询需求".encode("gb18030"),
    )
    assert gb18030.content == "商品查询需求"


@pytest.mark.parametrize(
    ("filename", "data", "message"),
    [
        ("invalid.pdf", b"not-a-pdf", "invalid or unreadable PDF"),
        ("invalid.docx", b"not-a-docx", "invalid DOCX"),
        ("empty.txt", b"", "is empty"),
        ("unknown.exe", b"payload", "unsupported requirement document format"),
    ],
)
def test_o2_document_parser_rejects_unreadable_or_unsupported_inputs(
    filename: str,
    data: bytes,
    message: str,
):
    with pytest.raises(DocumentParseError, match=message):
        parse_requirement_document(filename=filename, data=data)


def test_o2_document_parser_enforces_raw_size_limit():
    with pytest.raises(DocumentParseError, match="exceeds 10 MB"):
        parse_requirement_document(
            filename="oversized.txt",
            data=b"x" * (MAX_DOCUMENT_BYTES + 1),
        )


def test_o2_run_and_report_routes_preserve_not_found_boundaries(tmp_path):
    client = TestClient(create_app(settings=AppSettings(data_dir=tmp_path)))
    created = client.post("/api/projects", json=project_payload("P0 route errors"))
    assert created.status_code == 201
    project_id = created.json()["project_id"]

    missing_run = client.get(f"/api/projects/{project_id}/runs/run-missing")
    missing_report = client.get(
        f"/api/projects/{project_id}/reports/report-missing"
    )
    build_missing = client.post(
        f"/api/projects/{project_id}/reports/build",
        json={"run_id": "run-missing"},
    )
    compare_missing = client.post(
        f"/api/projects/{project_id}/reports/compare",
        json={
            "baseline_report_id": "report-baseline-missing",
            "current_report_id": "report-current-missing",
        },
    )

    assert missing_run.status_code == 404
    assert missing_report.status_code == 404
    assert build_missing.status_code == 404
    assert compare_missing.status_code == 404
    assert "run-missing" in build_missing.json()["error"]["message"]
    assert "report-baseline-missing" in compare_missing.json()["error"]["message"]


def test_o2_run_and_report_routes_reject_missing_projects(tmp_path):
    client = TestClient(create_app(settings=AppSettings(data_dir=tmp_path)))

    assert client.get("/api/projects/project-missing/runs/run-1").status_code == 404
    assert (
        client.get("/api/projects/project-missing/reports/report-1").status_code
        == 404
    )
