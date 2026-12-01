"""Read and validate one local Jaeger JSON response, without network access."""

import argparse
import json
from pathlib import Path

from pydantic import ValidationError

from shared.telemetry import JaegerSnapshot


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON object key")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ValueError("Non-finite JSON numbers are not supported")


def load_jaeger_snapshot(path: str | Path) -> JaegerSnapshot:
    # shortcut: loads one JSON file in memory; stream if real snapshot sizes require it.
    with Path(path).open(encoding="utf-8-sig") as source:
        payload = json.load(
            source, object_pairs_hook=_unique_object, parse_constant=_reject_constant
        )
    return JaegerSnapshot.model_validate(payload)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="Path to one Jaeger JSON response")
    args = parser.parse_args()
    try:
        snapshot = load_jaeger_snapshot(args.path)
    except ValidationError as error:
        # Report locations and rules, without printing raw telemetry input.
        details = [
            f"{'.'.join(map(str, item['loc'])) or '$'}: {item['msg']}"
            for item in error.errors(include_input=False, include_context=False)
        ]
        parser.error("Invalid snapshot: " + "; ".join(details))
    except (OSError, UnicodeError, ValueError) as error:
        parser.error(str(error))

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
