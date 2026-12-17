from fastapi import FastAPI

from app.api.routes.documents import router


def test_requirement_upload_advertises_binary_multipart_file():
    app = FastAPI()
    app.include_router(router)
    schema = app.openapi()
    operation = schema["paths"]["/requirement-documents/parse"]["post"]
    body = operation["requestBody"]["content"]["multipart/form-data"]["schema"]
    form = schema["components"]["schemas"][body["$ref"].split("/")[-1]]
    assert "file" in form["required"]
    field = form["properties"]["file"]
    assert field["type"] == "string"
    assert field["format"] == "binary"
