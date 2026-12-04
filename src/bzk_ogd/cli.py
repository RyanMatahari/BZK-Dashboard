"""Local command line interface. No network unless an explicit live ingest is run."""
from __future__ import annotations

import argparse
import json
import logging
from datetime import date
from pathlib import Path

from .adapters import DataRequestsAdapter, GovernmentCatalogueAdapter, TK_V4, TK_V5, TweedeKamerAdapter
from .http import Fetcher, PolicyBlocked, SourceError
from .models import Dataset, Document, Failure
from .pipeline import FIXTURES, offline_demo, run_pipeline
from .storage import read_jsonl, write_jsonl


def positive_limit(value: str) -> int:
    number = int(value)
    if not 1 <= number <= 300:
        raise argparse.ArgumentTypeError("limit must be 1..300; TK/manual sources are further capped at 10")
    return number


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description="BZK Assignment 1 source-traceable research demonstrator")
    sub = root.add_subparsers(dest="command", required=True)
    demo = sub.add_parser("demo", help="deterministic, offline authentic-excerpt demonstration")
    demo.add_argument("--offline", action="store_true", help="demo is always offline")
    demo.add_argument("--dry-run", action="store_true", help="describe local processing without writing")
    demo.add_argument("--output", type=Path, default=Path("outputs/demo"))
    ingest = sub.add_parser("ingest", help="bounded source ingestion; --dry-run makes no requests")
    ingest.add_argument("--source", choices=["tweedekamer", "datarequests"], default="tweedekamer")
    ingest.add_argument("--topic", default="luchtkwaliteit")
    ingest.add_argument("--limit", type=positive_limit, default=5)
    ingest.add_argument("--since", type=date.fromisoformat)
    ingest.add_argument("--until", type=date.fromisoformat)
    ingest.add_argument("--offline", action="store_true")
    ingest.add_argument("--dry-run", action="store_true")
    ingest.add_argument("--odata-version", choices=["v4", "v5"], default="v4")
    ingest.add_argument("--input", type=Path, default=FIXTURES / "manual_requests.jsonl")
    ingest.add_argument("--output", type=Path, default=Path("data/live"))
    ingest.add_argument("--cache", type=Path, default=Path("data/cache"))
    catalog = sub.add_parser("fetch-catalog", help="cached catalogue ingestion; live blocked by policy conflict")
    catalog.add_argument("--topic", "--query", default="luchtkwaliteit")
    catalog.add_argument("--limit", type=positive_limit, default=100)
    catalog.add_argument("--offline", action="store_true")
    catalog.add_argument("--dry-run", action="store_true")
    catalog.add_argument("--cache", type=Path, default=Path("data/cache"))
    catalog.add_argument("--output", type=Path, default=Path("data/catalogue"))
    run = sub.add_parser("run", help="extract, classify, match, export and report from local snapshots")
    run.add_argument("--input", type=Path, required=True, help="Document JSONL")
    run.add_argument("--catalog", type=Path, default=FIXTURES / "datasets.jsonl")
    run.add_argument("--manual-requests", type=Path, help="optional attributed manual Document JSONL")
    run.add_argument("--failures", type=Path)
    run.add_argument("--output", type=Path, default=Path("outputs/live"))
    run.add_argument("--offline", action="store_true", help="run is always local; no fetch")
    run.add_argument("--dry-run", action="store_true")
    return root


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if args.dry_run:
        print(json.dumps({"dry_run": True, "command": args.command, "source": getattr(args, "source", None),
                          "topic": getattr(args, "topic", None), "limit": getattr(args, "limit", None),
                          "network_requests": 0, "writes": 0, "output": str(args.output)}))
        return 0
    fetcher = None
    try:
        if args.command == "demo":
            print(json.dumps(offline_demo(args.output), indent=2))
        elif args.command == "run":
            documents = read_jsonl(args.input, Document)
            if args.manual_requests:
                documents += DataRequestsAdapter().discover(args.manual_requests, limit=10)
            failures = read_jsonl(args.failures, Failure) if args.failures else []
            mode = "local processing of " + ", ".join(sorted({d.acquisition for d in documents})) + "; no live fetch in this run"
            print(json.dumps(run_pipeline(documents, read_jsonl(args.catalog, Dataset), args.output,
                                           mode=mode, failures=failures), indent=2))
        elif args.command == "ingest":
            if args.limit > 10:
                raise ValueError("Assignment 1 TK/manual source cap is 10")
            if args.since and args.until and args.since > args.until:
                raise ValueError("since must be <= until")
            if args.source == "datarequests":
                documents = DataRequestsAdapter().discover(args.input, limit=args.limit)
                failures = []
            else:
                fetcher = Fetcher(args.cache, offline=args.offline)
                documents, failures = TweedeKamerAdapter(fetcher, TK_V4 if args.odata_version == "v4" else TK_V5).collect(
                    topic=args.topic, limit=args.limit, since=str(args.since) if args.since else None,
                    until=str(args.until) if args.until else None)
            write_jsonl(args.output / "documents.jsonl", documents)
            write_jsonl(args.output / "failures.jsonl", failures)
            print(json.dumps({"documents": len(documents), "failures": len(failures), "output": str(args.output)}))
            return 2 if failures or not documents else 0
        elif args.command == "fetch-catalog":
            fetcher = Fetcher(args.cache, offline=args.offline)
            datasets = GovernmentCatalogueAdapter(fetcher).discover(topic=args.topic, limit=args.limit)
            write_jsonl(args.output / "datasets.jsonl", datasets)
            print(json.dumps({"datasets": len(datasets), "output": str(args.output)}))
        return 0
    except SourceError as exc:
        write_jsonl(args.output / "failures.jsonl", [exc.failure])
        logging.error("%s", exc)
        return 2
    except (PolicyBlocked, ValueError, OSError) as exc:
        logging.error("%s", exc)
        from datetime import datetime, timezone
        failure = Failure(source=getattr(args, "source", "local_or_catalogue"), stage=args.command,
                          url="https://data.overheid.nl/robots.txt" if isinstance(exc, PolicyBlocked) else "local-input",
                          code="POLICY_BLOCKED" if isinstance(exc, PolicyBlocked) else type(exc).__name__,
                          detail=str(exc), retrieved_at_utc=datetime.now(timezone.utc))
        write_jsonl(args.output / "failures.jsonl", [failure])
        return 2
    finally:
        if fetcher:
            write_jsonl(args.output / "http_events.jsonl", fetcher.events)
            fetcher.close()


if __name__ == "__main__":
    raise SystemExit(main())
