"""Inject or undo one infrastructure fault with kubectl and record t_on / t_off (operator tool, never the agent).

    .\\.venv\\Scripts\\python.exe -B -m scripts.experiment.infra --case adScaleZero --on
    .\\.venv\\Scripts\\python.exe -B -m scripts.experiment.infra --case adScaleZero --off

--on saves the deployment's replicas and the container's resources in datasets/labels/<case>-restore.json;
--off puts back exactly those values.
"""

import argparse
import json
import subprocess
import time

from eval.cases import CASES
from scripts.experiment.inject import LABELS, write_label

CONTEXT = "gke_vivid-cache-514312-p2_us-central1-a_depgraph-pilot"
NAMESPACE = "depgraph-lab"
# case -> (kind, kubectl arguments for --on). Values fixed before capture (10/12/2026).
FAULTS = {
    "adScaleZero": ("scale", ["--replicas=0"]),
    "recommendationOOM": ("resources", ["--limits=memory=30Mi", "--requests=memory=30Mi"]),
    "cartCpuThrottle": ("resources", ["--limits=cpu=3m", "--requests=cpu=3m"]),
    "recommendationScaleZero": ("scale", ["--replicas=0"]),
    "productCatalogCpuThrottle": ("resources", ["--limits=cpu=1m", "--requests=cpu=1m"]),
    # test4, fixed before capture (12/12/2026, tag experiment-d-freeze).
    "checkoutCpuThrottle": ("resources", ["--limits=cpu=1m", "--requests=cpu=1m"]),
    "cartScaleZero": ("scale", ["--replicas=0"]),
    "adNetworkDeny": ("deny", []),
    "frontendCpuThrottle": ("resources", ["--limits=cpu=10m", "--requests=cpu=10m"]),
}
DENY_POLICY = "fault-deny-ingress"


def deny_policy(name: str, match_labels: dict) -> dict:
    """NetworkPolicy selecting the deployment's pods with no ingress rule: every incoming connection is dropped."""
    return {"apiVersion": "networking.k8s.io/v1", "kind": "NetworkPolicy",
            "metadata": {"name": f"{DENY_POLICY}-{name}"},
            "spec": {"podSelector": {"matchLabels": match_labels}, "policyTypes": ["Ingress"]}}


def _kubectl(args: list[str], stdin: str | None = None) -> str:
    return subprocess.run(["kubectl", "--context", CONTEXT, "-n", NAMESPACE, *args], input=stdin, check=True,
                          capture_output=True, text=True, encoding="utf-8", timeout=120).stdout


def container_index(deployment: dict, name: str) -> int:
    containers = deployment["spec"]["template"]["spec"]["containers"]
    return next((i for i, c in enumerate(containers) if c["name"] == name), 0)


def restore_patch(saved: dict) -> list[dict]:
    """JSON patch that puts back the saved replicas and container resources."""
    return [{"op": "replace", "path": "/spec/replicas", "value": saved["replicas"]},
            {"op": "replace", "path": f"/spec/template/spec/containers/{saved['container_index']}/resources",
             "value": saved["resources"]}]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--case", required=True, choices=sorted(FAULTS))
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--on", action="store_true")
    group.add_argument("--off", action="store_true")
    args = parser.parse_args()

    spec, (kind, extra) = CASES[args.case], FAULTS[args.case]
    deployment = spec.root_service
    restore_path = LABELS / f"{args.case}-restore.json"
    if args.on:
        current = json.loads(_kubectl(["get", "deployment", deployment, "-o", "json"]))
        index = container_index(current, deployment)
        container = current["spec"]["template"]["spec"]["containers"][index]
        saved = {"replicas": current["spec"].get("replicas", 1), "container_index": index,
                 "container": container["name"], "resources": container.get("resources") or {}}
        LABELS.mkdir(parents=True, exist_ok=True)
        if not restore_path.exists():  # never overwrite the original values with an already-faulty state
            restore_path.write_text(json.dumps(saved, indent=2) + "\n", encoding="utf-8")
        if kind == "scale":
            _kubectl(["scale", f"deployment/{deployment}", *extra])
        elif kind == "deny":
            # Restart so established gRPC connections (allowed before the policy) do not keep working.
            _kubectl(["apply", "-f", "-"], stdin=json.dumps(deny_policy(deployment, current["spec"]["selector"]["matchLabels"])))
            _kubectl(["rollout", "restart", f"deployment/{deployment}"])
        else:
            _kubectl(["set", "resources", f"deployment/{deployment}", "-c", container["name"], *extra])
    else:
        saved = json.loads(restore_path.read_text(encoding="utf-8"))
        if kind == "deny":
            _kubectl(["delete", "networkpolicy", f"{DENY_POLICY}-{deployment}", "--ignore-not-found"])
        _kubectl(["patch", "deployment", deployment, "--type=json", "-p", json.dumps(restore_patch(saved))])
        _kubectl(["rollout", "status", f"deployment/{deployment}", "--timeout=300s"])
        restore_path.unlink()
    now = time.time_ns() // 1000
    path = write_label(args.case, **({"t_on": now} if args.on else {"t_off": now}))
    print(f"{args.case} {'on' if args.on else 'off'} at {now} us; label {path}")


if __name__ == "__main__":
    main()
