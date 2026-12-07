"""Inspect the cluster and its telemetry stores, then draft datasets/experiment-config.json.

Read-only: it lists ConfigMaps, Jaeger services, OpenSearch index names/field
names and Prometheus metric names. It prints field names only, never values,
and never reads Secrets. Edit the drafted file by hand before exporting cases.

    .\\.venv\\Scripts\\python.exe -B -m scripts.experiment.discover --context <ctx>
"""

import argparse
import json
import subprocess
from pathlib import Path

import httpx

EXAMPLE = Path(__file__).parents[2] / "datasets" / "experiment-config.example.json"
TARGET = Path(__file__).parents[2] / "datasets" / "experiment-config.json"


def kubectl(args: list[str]) -> str:
    return subprocess.run(["kubectl", *args], check=True, capture_output=True, text=True, encoding="utf-8", timeout=60).stdout


def flag_documents(configmaps: dict) -> list[tuple[str, str, dict]]:
    """(configmap name, data key, parsed flagd document) for every data entry holding a flagd `flags` object."""
    found = []
    for item in configmaps.get("items") or []:
        for key, text in (item.get("data") or {}).items():
            try:
                document = json.loads(text)
            except (TypeError, ValueError):
                continue
            if isinstance(document, dict) and isinstance(document.get("flags"), dict):
                found.append((item["metadata"]["name"], key, document))
    return found


def draft_config(*, context: str, jaeger_url: str, opensearch_url: str | None, prometheus_url: str | None,
                 flag_documents: list[dict], namespace: str = "depgraph-lab") -> dict:
    draft = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    draft.update({"kube_context": context, "jaeger_url": jaeger_url, "opensearch_url": opensearch_url,
                  "prometheus_url": prometheus_url, "namespace": namespace,
                  "label_strings": sorted({flag for doc in flag_documents for flag in doc["flags"]})})
    return draft


def _field_names(value, prefix=""):
    if isinstance(value, dict):
        for key, child in value.items():
            yield from _field_names(child, f"{prefix}{key}.")
    else:
        yield prefix.rstrip(".")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--context", required=True)
    parser.add_argument("--namespace", default="depgraph-lab")
    parser.add_argument("--jaeger-url", default="http://127.0.0.1:16686/jaeger/ui")
    parser.add_argument("--opensearch-url", default="http://127.0.0.1:9200")
    parser.add_argument("--prometheus-url", default="http://127.0.0.1:9090")
    parser.add_argument("--force", action="store_true", help="overwrite an existing experiment-config.json")
    args = parser.parse_args()

    configmaps = json.loads(kubectl(["--context", args.context, "-n", args.namespace, "get", "configmap", "-o", "json"]))
    docs = flag_documents(configmaps)
    print("== flagd ConfigMaps")
    for name, key, document in docs:
        for flag, spec in sorted(document["flags"].items()):
            print(f"  {name}/{key}: {flag} variants={sorted(spec.get('variants', {}))} "
                  f"default={spec.get('defaultVariant')}")

    with httpx.Client(timeout=10) as client:
        print("== Jaeger services")
        try:
            print("  " + ", ".join(sorted(client.get(f"{args.jaeger_url}/api/services").json()["data"])))
        except (httpx.HTTPError, ValueError, KeyError) as error:
            print(f"  unavailable: {type(error).__name__} (check port-forward and the /jaeger/ui base path)")
        print("== OpenSearch log indices and fields of one document")
        try:
            indices = client.get(f"{args.opensearch_url}/_cat/indices?format=json").json()
            names = sorted(i["index"] for i in indices if "log" in i["index"])
            print("  " + ", ".join(names))
            if names:
                hit = client.post(f"{args.opensearch_url}/{names[-1]}/_search", json={"size": 1}).json()
                for field in sorted(set(_field_names(hit["hits"]["hits"][0]["_source"]))):
                    print(f"    {field}")
        except (httpx.HTTPError, ValueError, KeyError, IndexError) as error:
            print(f"  unavailable: {type(error).__name__}")
        print("== Prometheus metric names containing cpu or memory")
        try:
            metrics = client.get(f"{args.prometheus_url}/api/v1/label/__name__/values").json()["data"]
            for name in sorted(m for m in metrics if "cpu" in m or "memory" in m):
                print(f"  {name}")
        except (httpx.HTTPError, ValueError, KeyError) as error:
            print(f"  unavailable: {type(error).__name__}")

    draft = draft_config(context=args.context, jaeger_url=args.jaeger_url, opensearch_url=args.opensearch_url,
                         prometheus_url=args.prometheus_url, flag_documents=[d for _, _, d in docs],
                         namespace=args.namespace)
    if TARGET.exists() and not args.force:
        print(f"{TARGET} exists; not overwritten (use --force).")
    else:
        TARGET.write_text(json.dumps(draft, indent=2) + "\n", encoding="utf-8")
        print(f"Draft written to {TARGET}. Check log_fields and metric_queries against the lists above.")


if __name__ == "__main__":
    main()
