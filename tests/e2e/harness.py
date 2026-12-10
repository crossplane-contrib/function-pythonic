"""Helpers that install an xpkg build into a kind cluster running Crossplane.

The xpkg is pushed to a plain-HTTP registry on the kind network and referenced
by IP: go-containerregistry (Crossplane) speaks HTTP to RFC 1918 addresses, and
a hosts.toml on each node does the same for containerd.
"""

import copy
import os
import platform
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

import kr8s
import pytest
import yaml
from kr8s.objects import APIObject, Pod, new_class, objects_from_files
from pytest_kind import cluster as pytest_kind_cluster
from pytest_kind.cluster import KindCluster

pytest_kind_cluster.KIND_VERSION = os.environ.get("KIND_VERSION", "v0.33.0")

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
EXAMPLES = ROOT / "examples"
CLUSTER = "pythonic-e2e"
REGISTRY = f"{CLUSTER}-registry"
CROSSPLANE_VERSION = os.environ.get("E2E_CROSSPLANE_VERSION", "2.5.0")
CROSSPLANE_CLI = os.environ.get("CROSSPLANE_CLI", "crossplane")
CONTAINER_CLI = os.environ.get("CONTAINER_CLI", "docker")
TIMEOUT = float(os.environ.get("E2E_TIMEOUT", "300"))
FUNCTION_PODS = {"pkg.crossplane.io/function": "function-pythonic"}

# kr8s assumes unknown kinds are namespaced. It finds registered kinds through
# __subclasses__(), which holds weak references, so each class must stay bound.
KINDS = [
    new_class(kind, version, namespaced=False, asyncio=False)
    for kind, version in [
        ("Function", "pkg.crossplane.io/v1"),
        ("DeploymentRuntimeConfig", "pkg.crossplane.io/v1beta1"),
        ("CompositeResourceDefinition", "apiextensions.crossplane.io/v1"),
        ("CompositeResourceDefinition", "apiextensions.crossplane.io/v2"),
        ("Composition", "apiextensions.crossplane.io/v1"),
        ("EnvironmentConfig", "apiextensions.crossplane.io/v1beta1"),
    ]
]
Function = KINDS[0]


def register_xr_kind(xrd: dict) -> None:
    """Register the composite kind an XRD defines, with its scope."""
    spec = xrd["spec"]
    namespaced = (
        xrd["apiVersion"].endswith("/v2")
        and spec.get("scope", "Namespaced") == "Namespaced"
    )
    for version in spec["versions"]:
        KINDS.append(
            new_class(
                spec["names"]["kind"],
                f"{spec['group']}/{version['name']}",
                namespaced=namespaced,
                plural=spec["names"]["plural"],
                asyncio=False,
            )
        )


def run(*args: str | Path, **kwargs) -> str:
    return subprocess.run(
        [str(arg) for arg in args], check=True, capture_output=True, text=True, **kwargs
    ).stdout.strip()


def condition(obj: APIObject, type: str) -> str | None:
    for c in obj.raw.get("status", {}).get("conditions", []):
        if c["type"] == type:
            return c["status"]
    return None


class Cluster:
    """The kind cluster under test, and helpers that fail with diagnostics."""

    def __init__(self, kind: KindCluster, registry_ip: str, registry_port: str):
        self.kind = kind
        self.api = kr8s.api(kubeconfig=str(kind.kubeconfig_path))
        self.registry_ip = registry_ip
        self.registry_port = registry_port

    def apply(self, path: Path) -> list[APIObject]:
        """Create or merge-patch every object in a manifest file."""
        objects = objects_from_files(path, api=self.api)
        for obj in objects:
            spec = copy.deepcopy(obj.raw)
            if obj.exists():
                obj.patch(spec)
            else:
                obj.create()
        return objects

    def apply_example(self, name: str) -> APIObject:
        """Install an example from the examples directory and return its XR.

        The XRD, extra resources, and compositions are created or patched,
        then the XR is deleted and recreated, so a reused cluster can't pass on
        what an earlier run left behind."""
        directory = EXAMPLES / name
        for path in (directory / "definition.yaml", directory / "xrd.yaml"):
            if not path.is_file():
                continue
            for doc in yaml.safe_load_all(path.read_text()):
                if doc and doc["kind"] == "CompositeResourceDefinition":
                    register_xr_kind(doc)
        for file in ("definition.yaml", "xrd.yaml", "resources.yaml"):
            if (directory / file).is_file():
                self.apply(directory / file)
        definitions = [
            obj
            for file in ("definition.yaml", "xrd.yaml")
            if (directory / file).is_file()
            for obj in objects_from_files(directory / file, api=self.api)
        ]
        for obj in definitions:
            if obj.kind == "CompositeResourceDefinition":
                self.until(
                    lambda obj=obj: condition(obj, "Established") == "True",
                    f"{obj.name} established",
                    obj,
                )
        for path in sorted(directory.glob("composition*.yaml")):
            self.apply(path)
        [xr] = objects_from_files(directory / "xr.yaml", api=self.api)
        if xr.exists():
            xr.delete()
            self.until(lambda: not xr.exists(), f"{xr.name} deleted")
        [xr] = objects_from_files(directory / "xr.yaml", api=self.api)
        xr.create()
        self.until(lambda: condition(xr, "Synced") == "True", f"{xr.name} synced", xr)
        return xr

    def composed(self, xr: APIObject, kind: str) -> list[APIObject]:
        """The resources of a kind that xr composed."""
        # An XR carries the composite label naming itself.
        return [
            obj
            for obj in kr8s.get(
                kind,
                namespace=xr.namespace or kr8s.ALL,
                label_selector={"crossplane.io/composite": xr.name},
                api=self.api,
            )
            if obj.raw["metadata"]["uid"] != xr.raw["metadata"]["uid"]
        ]

    def function_pods(self) -> list[Pod]:
        return list(
            kr8s.get(
                "pods",
                namespace="crossplane-system",
                label_selector=FUNCTION_PODS,
                api=self.api,
            )
        )

    def until(
        self, predicate: Callable[[], bool], what: str, *objects: APIObject
    ) -> None:
        """Poll predicate, refreshing objects first, until it holds or TIMEOUT
        passes. A timeout fails the test with the state of objects and the
        function."""
        deadline = time.monotonic() + TIMEOUT
        while True:
            try:
                for obj in objects:
                    obj.refresh()
                if predicate():
                    return
            except kr8s.NotFoundError:
                pass
            if time.monotonic() > deadline:
                pytest.fail(
                    f"timed out waiting for {what}\n{self.diagnostics(*objects)}"
                )
            time.sleep(2)

    def diagnostics(self, *objects: APIObject) -> str:
        out = []
        for obj in objects:
            out.append(
                f"--- {obj.kind} {obj.name}\n{yaml.safe_dump(obj.to_dict().get('status', {}))}"
            )
            events = kr8s.get(
                "events",
                namespace=obj.namespace or "default",
                field_selector={
                    "involvedObject.kind": obj.kind,
                    "involvedObject.name": obj.name,
                },
                api=self.api,
            )
            out.extend(f"{e.raw.get('reason')}: {e.raw.get('message')}" for e in events)
        for pod in self.function_pods():
            restarts = [
                s.get("restartCount")
                for s in pod.raw.get("status", {}).get("containerStatuses", [])
            ]
            out.append(
                f"--- pod {pod.name} {pod.raw['status'].get('phase')} restarts={restarts}"
            )
            out.extend(pod.logs(tail_lines=200))
        return "\n".join(out)


def build_xpkg() -> Path:
    """Build an xpkg for this machine's architecture the way CI does."""
    arch = {"arm64": "arm64", "aarch64": "arm64", "x86_64": "amd64", "amd64": "amd64"}[
        platform.machine().lower()
    ]
    dist = ROOT / "dist"
    for path in [
        *dist.glob("*.whl"),
        dist / f"runtime-{arch}.tar",
        dist / f"{arch}.xpkg",
    ]:
        path.unlink(missing_ok=True)
    run("uv", "run", "poe", "generate-protoc", cwd=ROOT)
    run("uv", "build", "--wheel", "--quiet", cwd=ROOT)
    run(CONTAINER_CLI, "build", "--quiet", "--platform", f"linux/{arch}", "--target", "image",
        "-t", "function-pythonic-runtime:e2e", ".", cwd=ROOT)  # fmt: skip
    run(
        CONTAINER_CLI,
        "save",
        "-o",
        dist / f"runtime-{arch}.tar",
        "function-pythonic-runtime:e2e",
    )
    run(CROSSPLANE_CLI, "xpkg", "build", f"--package-file={dist / f'{arch}.xpkg'}", "--package-root=package/",
        f"--embed-runtime-image-tarball={dist / f'runtime-{arch}.tar'}", cwd=ROOT)  # fmt: skip
    return dist / f"{arch}.xpkg"


class Package:
    def __init__(self, reference: str, digest: str):
        self.reference = reference
        self.digest = digest
