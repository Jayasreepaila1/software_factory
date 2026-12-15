"""Runnable local reference platform."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

from platform_app.documents import (
    DocumentNotFound, create_document_server, register_document, resolve_document, stable_url,
)
from platform_app.products import ImportValidationError, import_products, list_products
from platform_app.quotes import IdempotencyConflict, inspect_request, list_requests, submit_request
from platform_app.storage import DataError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("local_data"),
                        help="Directory for local-only business stand-ins (default: local_data)")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("health", help="Check the local application")
    products = commands.add_parser("products", help="Local-file PIM stand-in")
    product_commands = products.add_subparsers(dest="action", required=True)
    product_import = product_commands.add_parser("import", help="Validate CSV and replace the catalog")
    product_import.add_argument("csv", type=Path)
    product_commands.add_parser("list", help="List the local product catalog")
    quotes = commands.add_parser("quotes", help="Synthetic quote intake in a local fake CRM")
    quote_commands = quotes.add_subparsers(dest="action", required=True)
    quote_submit = quote_commands.add_parser("submit", help="Submit a synthetic quote request")
    for field in ("company", "email", "country", "sku"):
        quote_submit.add_argument(f"--{field}", required=True)
    quote_submit.add_argument("--quantity", type=int, required=True)
    quote_submit.add_argument("--consent", action="store_true", help="Record explicit consent")
    quote_submit.add_argument("--idempotency-key")
    quote_inspect = quote_commands.add_parser("inspect", help="Inspect a stored request by ID")
    quote_inspect.add_argument("id")
    quote_commands.add_parser("list", help="List requests in the local fake CRM")
    documents = commands.add_parser("documents", help="Released local text documents and QR URLs")
    documents.add_argument("--port", type=int, default=8000, help="Loopback URL/server port (default: 8000)")
    document_commands = documents.add_subparsers(dest="action", required=True)
    document_register = document_commands.add_parser("register", help="Register a released UTF-8 text document")
    for field in ("sku", "language"):
        document_register.add_argument(f"--{field}", required=True)
    document_register.add_argument("--type", dest="document_type", required=True)
    document_register.add_argument("--version", type=int, required=True)
    document_register.add_argument("--file", type=Path, required=True)
    document_resolve = document_commands.add_parser("resolve", help="Resolve a stable URL or SKU/type/language")
    document_resolve.add_argument("url", nargs="?")
    for field in ("sku", "language"):
        document_resolve.add_argument(f"--{field}")
    document_resolve.add_argument("--type", dest="document_type")
    document_commands.add_parser("serve", help="Serve stable URLs on 127.0.0.1 only; Ctrl+C stops")
    args = parser.parse_args(argv)
    try:
        if args.command == "health":
            output: dict[str, object] = {"status": "ok", "integrations": "local-only"}
        elif args.command == "products":
            catalog = args.data_dir / "products.json"
            if args.action == "import":
                imported = import_products(args.csv, catalog)
                output = {"integration": "local-file-pim", "imported": len(imported)}
            else:
                output = {"integration": "local-file-pim",
                          "products": [asdict(product) for product in list_products(catalog)]}
        elif args.command == "quotes":
            crm = args.data_dir / "quotes.json"
            output = {"integration": "local-fake-crm"}
            if args.action == "submit":
                values = {field: getattr(args, field) for field in
                          ("company", "email", "country", "sku", "quantity", "consent")}
                request, created = submit_request(
                    args.data_dir / "products.json", crm, values, args.idempotency_key,
                )
                output.update(request=asdict(request), created=created)
            elif args.action == "inspect":
                output["request"] = asdict(inspect_request(crm, args.id))
            else:
                output["requests"] = [asdict(request) for request in list_requests(crm)]
        else:
            output = {"integration": "local-file-documents"}
            if args.action == "register":
                document, url = register_document(
                    args.data_dir, args.sku, args.document_type, args.language, args.version,
                    args.file, args.port,
                )
                output.update(document=asdict(document), url=url)
            elif args.action == "resolve":
                if args.url is not None:
                    if any(value is not None for value in (args.sku, args.document_type, args.language)):
                        raise DataError("Use either a URL or --sku/--type/--language, not both")
                    url = args.url
                else:
                    url = stable_url(args.sku, args.document_type, args.language, args.port)
                output.update(asdict(resolve_document(args.data_dir, url)))
            else:
                with create_document_server(args.data_dir, args.port) as server:
                    print(json.dumps({
                        "integration": "local-file-documents",
                        "base_url": f"http://127.0.0.1:{server.server_port}",
                    }), flush=True)
                    try:
                        server.serve_forever()
                    except KeyboardInterrupt:
                        print(json.dumps({"status": "stopped", "integration": "local-file-documents"}))
                return 0
    except DocumentNotFound as error:
        print(json.dumps({"error": str(error), "code": "document_not_found"}), file=sys.stderr)
        return 4
    except IdempotencyConflict as error:
        print(json.dumps({"error": str(error), "code": "idempotency_conflict"}), file=sys.stderr)
        return 3
    except ImportValidationError as error:
        print(json.dumps({"error": str(error), "rows": [asdict(row) for row in error.errors]}),
              file=sys.stderr)
        return 2
    except (DataError, OSError, UnicodeError) as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        return 2
    print(json.dumps(output, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
