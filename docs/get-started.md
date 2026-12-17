# Your first composition

In this tutorial you render two compositions on your own machine. The first sets a status field. The second creates a VPC and a subnet that depends on it. You do not need a cluster or an AWS account.

## Before you begin

Install Python 3.15. Then install function-pythonic into a virtual environment:

```shell
python3.15 -m venv .venv
source .venv/bin/activate
pip install crossplane-function-pythonic
```

Check the installation:

```shell
function-pythonic version
```

The command prints the installed version.

## Render a greeting

1. Create `xr.yaml`. This file is the composite resource (XR), which is what a user of your API creates:

    ```yaml title="xr.yaml"
    --8<-- "examples/hello-world/xr.yaml"
    ```

2. Create `composition.yaml`. The Python goes in the `composite` field of the function input:

    ```yaml title="composition.yaml"
    --8<-- "examples/hello-world/composition.yaml"
    ```

3. Render the composition:

    ```shell
    function-pythonic render xr.yaml composition.yaml
    ```

    After a few log lines, you see the XR with your greeting in its status:

    ```yaml hl_lines="18"
    --8<-- "tests/examples-cli/hello-world/render.yaml"
    ```

`self.spec` is the spec of the XR. `self.status` is the status that the composition writes back. An inline script has `BaseComposite` available without an import, and it must define exactly one subclass of it.

## Create resources that depend on each other

1. Replace `xr.yaml`:

    ```yaml title="xr.yaml"
    --8<-- "examples/vpc/xr.yaml"
    ```

2. Replace the class in `composition.yaml`. Keep the indentation of the old one:

    ```python
    --8<-- "examples/vpc/composition.yaml:python"
    ```

    `self.resources.vpc` names a composed resource `vpc`. Calling it sets the kind and API version. The subnet takes its `vpcId` from the status of the VPC.

3. Render again with the same command:

    ```shell
    function-pythonic render xr.yaml composition.yaml
    ```

    The output has a VPC but no subnet. The log says `Desired resources with unknowns: subnet`, because the VPC has no ID yet.

## Simulate the created VPC

In a cluster, Crossplane calls the function again after the provider creates the VPC. Locally, you supply that observed state in a file.

1. Create `vpc-created.yaml`:

    ```yaml title="vpc-created.yaml"
    --8<-- "examples/vpc/vpc-created.yaml"
    ```

2. Render with the observed state:

    ```shell
    function-pythonic render --observed-resources vpc-created.yaml xr.yaml composition.yaml
    ```

    The output now includes the subnet, with the VPC's ID filled in:

    ```yaml
    --8<-- "tests/examples-cli/vpc/render-vpc-created.yaml"
    ```

You wrote the composition once and never said which resource comes first.

## Next steps

- [Install function-pythonic in a cluster](install.md) to run the composition with Crossplane.
- Read [how it works](how-it-works.md) to learn what an unknown value is.
- Look through the [examples](examples.md) for a complete EKS network and cluster.
