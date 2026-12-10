import pytest
import yaml

from tests.e2e.harness import Cluster, Package, condition

pytestmark = pytest.mark.e2e


def status(xr) -> dict:
    return xr.to_dict().get("status", {})


def test_function_runs_package(crossplane: Cluster, package: Package):
    expected = f"{crossplane.registry_ip}:5000/function-pythonic@{package.digest}"
    crossplane.until(
        lambda: (
            [
                status["imageID"]
                for pod in crossplane.function_pods()
                for status in pod.raw.get("status", {}).get("containerStatuses", [])
            ]
            == [expected]
        ),
        f"function pod running {expected}",
    )


def test_inlined(crossplane: Cluster, package: Package):
    xr = crossplane.apply_example("inlined")
    crossplane.until(lambda: condition(xr, "Ready") == "True", "ready", xr)
    assert status(xr)["composite"] == "Hello, World!"


def test_conditions(crossplane: Cluster, package: Package):
    xr = crossplane.apply_example("function-go-templating/conditions")
    crossplane.until(lambda: condition(xr, "DatabaseReady") == "True", "conditions", xr)
    assert condition(xr, "TestCondition") == "False"
    assert condition(xr, "ConditionTrue") == "True"
    assert condition(xr, "Ready") == "True"


def test_context(crossplane: Cluster, package: Package):
    """Crossplane fetches the required EnvironmentConfig for the function."""
    xr = crossplane.apply_example("function-go-templating/context")
    crossplane.until(lambda: status(xr).get("fromEnv") == "e", "fromEnv", xr)


def test_from_yaml(crossplane: Cluster, package: Package):
    xr = crossplane.apply_example("function-go-templating/functions/fromYaml")
    crossplane.until(lambda: status(xr).get("dummy") == "value2", "dummy", xr)


def test_to_yaml(crossplane: Cluster, package: Package):
    xr = crossplane.apply_example("function-go-templating/functions/toYaml")
    crossplane.until(lambda: "dummy" in status(xr), "dummy", xr)
    assert (
        yaml.safe_load(status(xr)["dummy"]) == xr.to_dict()["spec"]["complexDictionary"]
    )


def test_get_credential_data(crossplane: Cluster, package: Package):
    """Crossplane passes the step's Secret credentials to the function."""
    xr = crossplane.apply_example("function-go-templating/functions/getCredentialData")
    crossplane.until(lambda: status(xr).get("username") == "foo", "username", xr)


def test_get_resource_condition(crossplane: Cluster, package: Package):
    xr = crossplane.apply_example(
        "function-go-templating/functions/getResourceCondition"
    )
    crossplane.until(lambda: "nonResource" in status(xr), "status", xr)
    assert status(xr)["nonResource"]["status"] == "Unknown"
    assert status(xr)["compositeNotFound"]["type"] == "Other"
    # No composed resource is named project, so its condition is unknown.
    assert status(xr)["composedCondition"]["status"] == "Unknown"
    assert status(xr)["compositeCondition"]["type"] == "Ready"


def test_include(crossplane: Cluster, package: Package):
    xr = crossplane.apply_example("function-go-templating/functions/include")
    crossplane.until(
        lambda: len(crossplane.composed(xr, "deployments")) == 2, "deployments", xr
    )
    for deployment in crossplane.composed(xr, "deployments"):
        assert deployment.raw["metadata"]["labels"]["some-text"] == "value1"
        assert deployment.raw["spec"]["replicas"] == 3


def test_recursive(crossplane: Cluster, package: Package):
    """The outer XR composes two XRs of its own kind. The inner composition
    composes an S3 Bucket, which needs a provider, so only the inner XRs are
    checked."""
    xr = crossplane.apply_example("function-go-templating/recursive")
    crossplane.until(
        lambda: len(crossplane.composed(xr, "xrecursives.example.crossplane.io")) == 2,
        "inner XRs",
        xr,
    )
    inner = crossplane.composed(xr, "xrecursives.example.crossplane.io")
    assert sorted(x.raw["spec"]["region"] for x in inner) == ["us-west-1", "us-west-2"]
    assert {x.raw["spec"]["compositionRef"]["name"] for x in inner} == {
        "example-recursive-real"
    }


def test_get_started_app(crossplane: Cluster, package: Package):
    xr = crossplane.apply_example("get-started-app")
    crossplane.until(lambda: "address" in status(xr), "address", xr)
    [service] = crossplane.composed(xr, "services")
    assert status(xr)["address"] == service.raw["spec"]["clusterIP"]
    [deployment] = crossplane.composed(xr, "deployments")
    assert (
        deployment.raw["spec"]["template"]["spec"]["containers"][0]["image"] == "nginx"
    )
