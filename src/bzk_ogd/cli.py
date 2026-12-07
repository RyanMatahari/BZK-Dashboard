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
from .pipeline import FIXTURES, offline_demo, run_pipeline, verify_run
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
    demo.add_argument("--output", type=Path, default=Path("outputs/demo_v2"))
    ingest = sub.add_parser("ingest", help="bounded source ingestion; --dry-run makes no requests")
    ingest.add_argument("--source", choices=["tweedekamer", "datarequests"], default="tweedekamer")
    ingest.add_argument("--topic", default="luchtkwaliteit")
    ingest.add_argument("--limit", type=positive_limit, default=5)
    ingest.add_argument("--since", type=date.fromisoformat)
    ingest.add_argument("--until", type=date.fromisoformat)
    ingest.add_argument("--offline", action="store_true")
    ingest.add_argument("--dry-run", action="store_true")
    ingest.add_argument("--odata-version", choices=["v4", "v5"], default="v5")
    ingest.add_argument("--refresh", action="store_true", help="new API observation; retain previous cached bodies/metadata")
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
    run.add_argument("--additional-input", type=Path, action="append", default=[], help="additional bounded Document JSONL batch")
    run.add_argument("--min-score", type=float, default=0.03)
    run.add_argument("--failures", type=Path)
    run.add_argument("--output", type=Path, default=Path("outputs/live_v2"))
    run.add_argument("--offline", action="store_true", help="run is always local; no fetch")
    run.add_argument("--dry-run", action="store_true")
    catalog_import = sub.add_parser("import-catalog", help="attributed local CKAN JSON/JSONL or metadata CSV; no network")
    catalog_import.add_argument("--input", type=Path, required=True)
    catalog_import.add_argument("--source-url", required=True)
    catalog_import.add_argument("--retrieved-at", required=True)
    catalog_import.add_argument("--access-notes", required=True)
    catalog_import.add_argument("--limit", type=positive_limit, default=300)
    catalog_import.add_argument("--output", type=Path, default=Path("data/imported_catalogue"))
    catalog_import.add_argument("--dry-run", action="store_true")
    requests_import = sub.add_parser("import-requests", help="attributed public request-field CSV/JSONL; not a scraper")
    requests_import.add_argument("--input", type=Path, required=True)
    requests_import.add_argument("--access-notes", required=True)
    requests_import.add_argument("--limit", type=positive_limit, default=100)
    requests_import.add_argument("--output", type=Path, default=Path("data/imported_requests"))
    requests_import.add_argument("--dry-run", action="store_true")
    review = sub.add_parser("review", help="import actual adjudicated decisions into a separate derivative run")
    review.add_argument("--run", type=Path, required=True)
    review.add_argument("--questions", type=Path)
    review.add_argument("--requirements", type=Path)
    review.add_argument("--matches", type=Path)
    review.add_argument("--reviewer", required=True, help="local nonpersonal reviewer/adjudicator code")
    review.add_argument("--output", type=Path, required=True)
    review.add_argument("--dry-run", action="store_true")
    sample = sub.add_parser("sample", help="source-balanced, cluster-preserving independent annotation packet")
    sample.add_argument("--run", type=Path, required=True)
    sample.add_argument("--count", type=positive_limit, default=50)
    sample.add_argument("--per-cluster", type=positive_limit, default=3)
    sample.add_argument("--seed", type=int, default=42)
    sample.add_argument("--output", type=Path, required=True)
    sample.add_argument("--dry-run", action="store_true")
    check = sub.add_parser("verify-run", help="check frozen output checksums")
    check.add_argument("--run", type=Path, required=True)
    check.add_argument("--output", type=Path, default=Path("outputs/verification"))
    check.add_argument("--dry-run", action="store_true")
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
        if args.command in ("ingest", "import-catalog", "import-requests", "sample", "fetch-catalog") and (args.output / "run.json").exists():
            raise ValueError("output is a frozen research run; choose a separate intake/sample directory")
        if args.command == "demo":
            show_run(offline_demo(args.output), args.output)
        elif args.command == "run":
            documents = read_jsonl(args.input, Document)
            for extra in args.additional_input:
                documents.extend(read_jsonl(extra, Document))
            if len(documents) > 500:
                raise ValueError("local research run capped at 500 document instances")
            if args.manual_requests:
                documents += DataRequestsAdapter().discover(args.manual_requests, limit=10)
            failures = read_jsonl(args.failures, Failure) if args.failures else []
            mode = "local processing of " + ", ".join(sorted({d.acquisition for d in documents})) + "; no live fetch in this run"
            show_run(run_pipeline(documents, read_jsonl(args.catalog, Dataset), args.output,
                                  mode=mode, failures=failures, min_score=args.min_score), args.output)
        elif args.command == "ingest":
            if args.limit > 10:
                raise ValueError("Assignment 1 TK/manual source cap is 10")
            if args.since and args.until and args.since > args.until:
                raise ValueError("since must be <= until")
            if args.source == "datarequests":
                documents = DataRequestsAdapter().discover(args.input, limit=args.limit)
                failures = []
            else:
                fetcher = Fetcher(args.cache, offline=args.offline, refresh=args.refresh)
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
        elif args.command == "import-catalog":
            from .imports import import_catalogue
            rows = import_catalogue(args.input, args.output, url=args.source_url, retrieved_at=args.retrieved_at,
                                    limit=args.limit, access_notes=args.access_notes)
            print(json.dumps({"datasets": len(rows), "network_requests": 0, "output": str(args.output)}))
        elif args.command == "import-requests":
            from .imports import import_requests
            rows = import_requests(args.input, args.output, limit=args.limit, access_notes=args.access_notes)
            print(json.dumps({"documents": len(rows), "network_requests": 0, "output": str(args.output)}))
        elif args.command == "review":
            from .reviews import review_run
            show_run(review_run(args.run, args.output, reviewer=args.reviewer,
                                question_sheet=args.questions, requirement_sheet=args.requirements,
                                match_sheet=args.matches), args.output)
        elif args.command == "sample":
            from .sampling import sample_annotations
            print(json.dumps(sample_annotations(args.run, args.output, count=args.count,
                                                per_cluster=args.per_cluster, seed=args.seed), indent=2))
        elif args.command == "verify-run":
            manifest = verify_run(args.run)
            print(json.dumps({"run_id": manifest["run_id"], "verified_artifacts": len(manifest["artifact_sha256"])}))
        return 0
    except SourceError as exc:
        record_failure(args.output, exc.failure)
        logging.error("%s", exc)
        return 2
    except (PolicyBlocked, ValueError, OSError) as exc:
        logging.error("%s", exc)
        from datetime import datetime, timezone
        failure = Failure(source=getattr(args, "source", "local_or_catalogue"), stage=args.command,
                          url="https://data.overheid.nl/robots.txt" if isinstance(exc, PolicyBlocked) else "local-input",
                          code="POLICY_BLOCKED" if isinstance(exc, PolicyBlocked) else type(exc).__name__,
                          detail=str(exc), retrieved_at_utc=datetime.now(timezone.utc))
        record_failure(args.output, failure)
        return 2
    finally:
        if fetcher:
            write_jsonl(args.output / "http_events.jsonl", fetcher.events)
            fetcher.close()


def record_failure(output: Path, failure: Failure) -> None:
    """A rejected operation must not corrupt a previously frozen run's failure table."""
    if (output / "run.json").exists():
        from .models import stable_id
        name = stable_id("failure", failure.model_dump_json()).replace(":", "_") + ".jsonl"
        write_jsonl(output / "operation_failures" / name, [failure])
    else:
        write_jsonl(output / "failures.jsonl", [failure])


def show_run(summary: dict, output: Path) -> None:
    fields = ("run_id", "mode", "documents", "source_clusters", "questions", "requirements", "datasets",
              "matches", "edges", "failures", "review_decisions", "reviewed_support_edges", "verified_reuse_edges")
    print(json.dumps({**{key: summary[key] for key in fields}, "output": str(output)}, indent=2))


if __name__ == "__main__":
    raise SystemExit(main())
