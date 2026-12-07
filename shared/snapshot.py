"""Read and validate one local Jaeger JSON response, without network access."""

import argparse
import json
from pathlib import Path

from pydantic import ValidationError

from shared.b1 import analyze_b1
from shared.correlation import correlate_snapshot
from shared.json_input import reject_constant, unique_object
from shared.logs import load_log_snapshot
from shared.service_graph import build_service_graph
from shared.signals import load_signal_snapshot
from shared.telemetry import JaegerSnapshot
from shared.trace_stats import analyze_snapshot


def load_jaeger_snapshot(path: str | Path) -> JaegerSnapshot:
    # shortcut: loads one JSON file in memory; stream if real snapshot sizes require it.
    with Path(path).open(encoding="utf-8-sig") as source:
        payload = json.load(
            source, object_pairs_hook=unique_object, parse_constant=reject_constant
        )
    return JaegerSnapshot.model_validate(payload)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="Path to one Jaeger JSON response")
    output = parser.add_mutually_exclusive_group()
    output.add_argument(
        "--graph", action="store_true", help="Output the observed service call graph as JSON"
    )
    output.add_argument(
        "--stats", action="store_true", help="Output windowed service statistics and B0 as JSON"
    )
    output.add_argument("--correlate", action="store_true",
                        help="Output offline log/span correlation, self-time and existing statistics")
    output.add_argument("--b1", action="store_true", help="Output B1 with component provenance and missing-data flags")
    parser.add_argument("--logs", type=Path, help="Normalized local log NDJSON for --correlate/--b1")
    parser.add_argument("--signals", type=Path, help="Normalized metrics/events JSON for --b1")
    parser.add_argument("--window", nargs=2, type=int, metavar=("START_US", "END_US"),
                        help="Analysis W: Unix microseconds, start inclusive, end exclusive")
    parser.add_argument("--baseline", nargs=2, type=int, metavar=("START_US", "END_US"),
                        help="Baseline B: Unix microseconds, ending at or before W")
    args = parser.parse_args()
    if (args.stats or args.correlate or args.b1) and args.window is None:
        parser.error("--stats/--correlate/--b1 requires --window START_US END_US")
    if not (args.stats or args.correlate or args.b1) and (args.window is not None or args.baseline is not None):
        parser.error("--window and --baseline require --stats, --correlate or --b1")
    if args.logs is not None and not (args.correlate or args.b1):
        parser.error("--logs requires --correlate or --b1")
    if args.signals is not None and not args.b1:
        parser.error("--signals requires --b1")
    try:
        snapshot = load_jaeger_snapshot(args.path)
        if args.stats:
            report = analyze_snapshot(snapshot, tuple(args.window),
                                      tuple(args.baseline) if args.baseline is not None else None)
        elif args.correlate or args.b1:
            logs = load_log_snapshot(args.logs) if args.logs is not None else None
            if args.b1:
                signals = load_signal_snapshot(args.signals) if args.signals is not None else None
                report = analyze_b1(snapshot, tuple(args.window),
                                    tuple(args.baseline) if args.baseline is not None else None, logs, signals)
            else:
                report = correlate_snapshot(snapshot, tuple(args.window),
                                            tuple(args.baseline) if args.baseline is not None else None, logs)
    except ValidationError as error:
        # Report locations and rules, without printing raw telemetry input.
        details = [
            f"{'.'.join(map(str, item['loc'])) or '$'}: {item['msg']}"
            for item in error.errors(include_input=False, include_context=False)
        ]
        parser.error("Invalid snapshot: " + "; ".join(details))
    except (OSError, UnicodeError, ValueError) as error:
        parser.error(str(error))

    if args.stats or args.correlate or args.b1:
        print(json.dumps(report, ensure_ascii=True, allow_nan=False))
        return
    if args.graph:
        print(json.dumps(build_service_graph(snapshot), ensure_ascii=True))
        return

    services = {
        trace.processes[span.process_id].service_name
        for trace in snapshot.data
        for span in trace.spans
    }
    print(json.dumps({
        "trace_count": len(snapshot.data),
        "span_count": sum(len(trace.spans) for trace in snapshot.data),
        "services": sorted(services),
    }, ensure_ascii=True))


if __name__ == "__main__":
    main()
