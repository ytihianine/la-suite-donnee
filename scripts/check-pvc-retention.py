#!/usr/bin/env python3
"""Check that the StatefulSets of a rendered chart delete their PVCs with them.

Reads the multi-document output of `helm template` on stdin and takes the chart
name as its only argument. Exits with an error naming the chart and each
StatefulSet that requests volumes (volumeClaimTemplates) without
spec.persistentVolumeClaimRetentionPolicy.whenDeleted set to Delete: Kubernetes
would keep those PVCs, and their data, after the application is deleted.
"""

import sys
from collections.abc import Iterable, Iterator

import yaml


def statefulsets_keeping_volumes(documents: Iterable[object]) -> Iterator[str]:
    """Yield the name of each StatefulSet whose PVCs survive its deletion."""
    for document in documents:
        if not isinstance(document, dict) or document.get("kind") != "StatefulSet":
            continue
        spec = document.get("spec") or {}
        if not spec.get("volumeClaimTemplates"):
            continue
        policy = spec.get("persistentVolumeClaimRetentionPolicy") or {}
        if policy.get("whenDeleted") != "Delete":
            yield document["metadata"]["name"]


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(f"usage: {argv[0]} <chart> < rendered-manifests", file=sys.stderr)
        return 2
    chart = argv[1]
    names = list(statefulsets_keeping_volumes(yaml.safe_load_all(sys.stdin)))
    for name in names:
        print(
            f"ERROR: {chart}: StatefulSet {name} keeps its PVCs when it is deleted:"
            " set persistentVolumeClaimRetentionPolicy.whenDeleted to Delete",
            file=sys.stderr,
        )
    return 1 if names else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
