"""Turn one experiment flag on or off in the flagd ConfigMap and record t_on / t_off.

Uses the operator's own kubectl credentials; the agent never runs this.

    .\\.venv\\Scripts\\python.exe -B -m scripts.experiment.inject --case cartFailure --on --configmap <name> --key <file>
"""

import argparse
import copy
import json
import subprocess
import time
from pathlib import Path

from eval.cases import CASES

LABELS = Path(__file__).parents[2] / "datasets" / "labels"


def set_flag_variant(flagd_doc: dict, flag: str, variant: str) -> dict:
    spec = flagd_doc.get("flags", {}).get(flag)
    if spec is None:
        raise ValueError(f"Flag {flag} is not in this flagd document")
    if variant not in spec.get("variants", {}):
        raise ValueError(f"Flag {flag} has no variant {variant!r}; variants: {sorted(spec.get('variants', {}))}")
    changed = copy.deepcopy(flagd_doc)
    changed["flags"][flag]["defaultVariant"] = variant
    return changed


def write_label(case: str, *, t_on: int | None = None, t_off: int | None = None, root: Path = LABELS) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    path = root / f"{case}.json"
    label = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    spec = CASES[case]
    label.update({"case": case, "flag": spec.flag, "root_service": spec.root_service, "mechanism": spec.mechanism})
    if t_on is not None:
        label.update({"t_on": t_on, "t_off": None})
    if t_off is not None:
        label["t_off"] = t_off
    path.write_text(json.dumps(label, indent=2) + "\n", encoding="utf-8")
    return path


def _kubectl(args: list[str], stdin: str | None = None) -> str:
    return subprocess.run(["kubectl", *args], input=stdin, check=True, capture_output=True, text=True, encoding="utf-8",
                          timeout=60).stdout


def flagd_pods(base: list[str], deployment: str, kubectl=_kubectl) -> list[str]:
    selector = json.loads(kubectl([*base, "get", "deployment", deployment, "-o", "json"]))["spec"]["selector"]["matchLabels"]
    labels = ",".join(f"{key}={value}" for key, value in sorted(selector.items()))
    pods = json.loads(kubectl([*base, "get", "pods", "-l", labels, "-o", "json"]))["items"]
    return sorted(pod["metadata"]["name"] for pod in pods if pod.get("status", {}).get("phase") == "Running")


def set_live_flag(base: list[str], pod: str, container: str, path: str, flag: str, variant: str, *,
                  kubectl=_kubectl, backup: Path | None = None) -> None:
    """Rewrite the flag file flagd actually serves. The chart copies the ConfigMap into an emptyDir at
    pod start, so editing only the ConfigMap never reaches flagd. Writes in place (flagd watches the
    file), then reads it back and fails unless the flag shows the requested variant."""
    read_args = [*base, "exec", pod, "-c", container, "--"]
    current = kubectl([*read_args, "cat", path])
    if backup is not None and not backup.exists():
        backup.parent.mkdir(parents=True, exist_ok=True)
        backup.write_text(current, encoding="utf-8")
    changed = json.dumps(set_flag_variant(json.loads(current), flag, variant), indent=2)
    kubectl([*base, "exec", "-i", pod, "-c", container, "--", "sh", "-c", f"cat > {path}"], stdin=changed)
    seen = json.loads(kubectl([*read_args, "cat", path]))["flags"][flag]["defaultVariant"]
    if seen != variant:
        raise RuntimeError(f"{pod}: {flag} reads back as {seen!r}, expected {variant!r}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--case", required=True, choices=sorted(CASES))
    state = parser.add_mutually_exclusive_group(required=True)
    state.add_argument("--on", action="store_true")
    state.add_argument("--off", action="store_true")
    parser.add_argument("--context", default="gke_vivid-cache-514312-p2_us-central1-a_depgraph-pilot")
    parser.add_argument("--namespace", default="depgraph-lab")
    parser.add_argument("--configmap", required=True, help="flagd ConfigMap name (see discover)")
    parser.add_argument("--key", required=True, help="data key holding the flagd JSON (see discover)")
    parser.add_argument("--deployment", default="flagd", help="flagd Deployment whose pods serve the flags")
    parser.add_argument("--container", default="flagd-ui", help="container in that pod that has sh and the flag file")
    parser.add_argument("--live-path", default="/app/data/demo.flagd.json", help="flag file inside --container")
    args = parser.parse_args()

    spec = CASES[args.case]
    base = ["--context", args.context, "-n", args.namespace]
    variant = spec.on_variant if args.on else "off"
    pods = flagd_pods(base, args.deployment)
    if not pods:
        raise SystemExit(f"No running pod for deployment {args.deployment}")
    backup = LABELS / f"flagd-backup-{time.strftime('%Y%m%d-%H%M%S')}.json"
    for pod in pods:
        set_live_flag(base, pod, args.container, args.live_path, spec.flag, variant, backup=backup)
    now = time.time_ns() // 1000  # t_on/t_off: when the served file was verified, not the ConfigMap edit
    # Keep the ConfigMap in step so a pod restart does not silently revert or re-apply the flag.
    configmap = json.loads(_kubectl([*base, "get", "configmap", args.configmap, "-o", "json"]))
    document = json.loads(configmap["data"][args.key])
    configmap["data"][args.key] = json.dumps(set_flag_variant(document, spec.flag, variant), indent=2)
    for key in ("resourceVersion", "uid", "creationTimestamp", "managedFields"):
        configmap["metadata"].pop(key, None)
    _kubectl([*base, "apply", "-f", "-"], stdin=json.dumps(configmap))
    print(f"live flag file updated in {', '.join(pods)}; backup {backup}")
    path = write_label(args.case, **({"t_on": now} if args.on else {"t_off": now}))
    print(f"{spec.flag} -> {variant} at {now} us; label {path}")
    print("flagd reloads the watched file within seconds.")


if __name__ == "__main__":
    main()
