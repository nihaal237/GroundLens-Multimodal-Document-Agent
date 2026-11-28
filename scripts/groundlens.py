"""Upload PDFs and ask questions through a running local GroundLens API."""

import argparse
import json
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4

API = "http://127.0.0.1:8000"


def post(path: str, body: bytes, content_type: str) -> dict:
    request = Request(API + path, data=body, headers={"Content-Type": content_type})
    with urlopen(request, timeout=300) as response:
        return json.load(response)


def upload(path: Path) -> dict:
    if path.suffix.lower() != ".pdf":
        raise ValueError("Select a PDF file.")
    boundary = uuid4().hex
    header = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="file"; filename="document.pdf"\r\n'
        "Content-Type: application/pdf\r\n\r\n"
    ).encode()
    result = post(
        "/upload",
        header + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode(),
        f"multipart/form-data; boundary={boundary}",
    )
    result["filename"] = path.name
    return result


def ask(pdf_id: str, question: str) -> dict:
    body = json.dumps({"pdf_id": pdf_id, "question": question}).encode()
    result = post("/ask", body, "application/json")
    if result["page_num"] is not None:
        result["page_image_url"] = f"{API}/page-image/{pdf_id}/{result['page_num']}"
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    upload_command = commands.add_parser("upload")
    upload_command.add_argument("pdf", type=Path)
    ask_command = commands.add_parser("ask")
    ask_command.add_argument("pdf_id")
    ask_command.add_argument("question")
    args = parser.parse_args()

    try:
        result = upload(args.pdf) if args.command == "upload" else ask(args.pdf_id, args.question)
    except HTTPError as exc:
        print(f"GroundLens HTTP {exc.code}: {exc.read().decode(errors='replace')}", file=sys.stderr)
        return 1
    except (URLError, OSError, ValueError) as exc:
        print(f"GroundLens: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
