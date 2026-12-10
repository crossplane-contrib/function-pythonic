import hashlib
import shutil
import subprocess
from collections.abc import Generator
from pathlib import Path

import pytest
import requests
import yaml
from pytest_kind.cluster import KindCluster

from tests.e2e.harness import (
    CLUSTER,
    CONTAINER_CLI,
    CROSSPLANE_CLI,
    CROSSPLANE_VERSION,
    HERE,
    REGISTRY,
    Cluster,
    Function,
    Package,
    build_xpkg,
    condition,
    run,
)


@pytest.fixture(scope="session")
def xpkg(request) -> Path:
    path = request.config.getoption("e2e_xpkg")
    return Path(path) if path else build_xpkg()


@pytest.fixture(scope="session")
def cluster(request) -> Generator[Cluster]:
    """A kind cluster with a registry on its network, reused if it exists."""
    kind_path = shutil.which("kind")
    kind = KindCluster(CLUSTER, kind_path=Path(kind_path) if kind_path else None)
    kind.create(config_file=HERE / "kind.yaml")
    if not run(CONTAINER_CLI, "ps", "-q", "--filter", f"name=^{REGISTRY}$"):
        subprocess.run(
            [CONTAINER_CLI, "rm", "-f", REGISTRY], check=False, capture_output=True
        )
        run(
            CONTAINER_CLI,
            "run",
            "-d",
            "--name",
            REGISTRY,
            "--network",
            "kind",
            "-p",
            "127.0.0.1::5000",
            "registry:2",
        )
    ip = run(
        CONTAINER_CLI,
        "inspect",
        "-f",
        '{{(index .NetworkSettings.Networks "kind").IPAddress}}',
        REGISTRY,
    )
    port = (
        run(CONTAINER_CLI, "port", REGISTRY, "5000/tcp")
        .splitlines()[0]
        .rsplit(":", 1)[1]
    )
    for node in run(kind.kind_path, "get", "nodes", "--name", CLUSTER).split():
        run(CONTAINER_CLI, "exec", "-i", node, "sh", "-c",
            f"mkdir -p /etc/containerd/certs.d/{ip}:5000 && cat >/etc/containerd/certs.d/{ip}:5000/hosts.toml",
            input=f'[host."http://{ip}:5000"]\n')  # fmt: skip
    yield Cluster(kind, ip, port)
    if not request.config.getoption("keep_cluster"):
        kind.delete()
        subprocess.run(
            [CONTAINER_CLI, "rm", "-f", REGISTRY], check=False, capture_output=True
        )


@pytest.fixture(scope="session")
def crossplane(cluster: Cluster) -> Cluster:
    run(
        "helm",
        "repo",
        "add",
        "crossplane-stable",
        "https://charts.crossplane.io/stable",
        "--force-update",
    )
    run("helm", "upgrade", "--install", "crossplane", "crossplane-stable/crossplane",
        "--kubeconfig", cluster.kind.kubeconfig_path,
        "--namespace", "crossplane-system", "--create-namespace",
        "--version", CROSSPLANE_VERSION,
        "--set", "args={--debug,--enable-operations}",
        "--wait")  # fmt: skip
    return cluster


@pytest.fixture(scope="session")
def package(crossplane: Cluster, xpkg: Path) -> Package:
    """Push the xpkg and install it as function-pythonic."""
    tag = hashlib.sha256(xpkg.read_bytes()).hexdigest()[:12]
    run(CROSSPLANE_CLI, "xpkg", "push", "--package-files", xpkg,
        f"localhost:{crossplane.registry_port}/function-pythonic:{tag}")  # fmt: skip
    response = requests.head(
        f"http://localhost:{crossplane.registry_port}/v2/function-pythonic/manifests/{tag}",
        headers={
            "Accept": "application/vnd.docker.distribution.manifest.v2+json, application/vnd.oci.image.manifest.v1+json"
        },
    )
    response.raise_for_status()
    package = Package(
        f"{crossplane.registry_ip}:5000/function-pythonic:{tag}",
        response.headers["Docker-Content-Digest"],
    )

    crossplane.apply(HERE / "manifests" / "crossplane-rbac.yaml")
    crossplane.apply(HERE / "manifests" / "function.yaml")
    function = Function(
        yaml.safe_load((HERE / "manifests" / "function-package.yaml").read_text()),
        api=crossplane.api,
    )
    function.raw["spec"]["package"] = package.reference
    if function.exists():
        function.patch({"spec": function.raw["spec"]})
    else:
        function.create()
    # On a reused cluster the conditions may still describe the previous package.
    crossplane.until(
        lambda: (
            function.raw.get("status", {}).get("currentIdentifier") == package.reference
            and condition(function, "Installed") == "True"
            and condition(function, "Healthy") == "True"
        ),
        f"function {package.reference} installed and healthy",
        function,
    )
    return package
