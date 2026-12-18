# Install in a cluster

## Install the function

Apply this Function to a cluster that runs Crossplane v2:

```yaml title="function.yaml"
apiVersion: pkg.crossplane.io/v1
kind: Function
metadata:
  name: function-pythonic
spec:
  package: xpkg.crossplane.io/crossplane-contrib/function-pythonic:v0.7.1
```

```shell
kubectl apply -f function.yaml
kubectl wait --for=condition=Healthy --timeout=5m function/function-pythonic
```

Compositions refer to the function by this name in `functionRef.name`.

## Set command line options

Several features are turned on with a [command line option](command-line.md#grpc). To pass options, create a DeploymentRuntimeConfig. This one turns on debug logs:

```yaml title="runtime.yaml"
apiVersion: pkg.crossplane.io/v1beta1
kind: DeploymentRuntimeConfig
metadata:
  name: function-pythonic
spec:
  deploymentTemplate:
    spec:
      selector: {}
      template:
        spec:
          containers:
          - name: package-runtime
            args:
            - --debug
```

Then refer to it from the Function:

```yaml title="function.yaml" hl_lines="7 8"
apiVersion: pkg.crossplane.io/v1
kind: Function
metadata:
  name: function-pythonic
spec:
  package: xpkg.crossplane.io/crossplane-contrib/function-pythonic:v0.7.1
  runtimeConfigRef:
    name: function-pythonic
```

The other pages on this site show only the `args` to add to this DeploymentRuntimeConfig.

## Run on Crossplane v1

On Crossplane v1, add the `--crossplane-v1` option:

```yaml
args:
- --crossplane-v1
```

The option changes how function-pythonic requests existing resources, writes connection details, and creates Usages.

## Install extra Python packages

To install packages from PyPI when the function starts, pass `pip install` arguments as one value:

```yaml
args:
- --pip-install
- --quiet aiobotocore==2.23.2
```

The function pod needs network access to the package index each time it starts.

## Render deeply nested resources

The Protobuf library limits a resource to about 30 levels of nested fields. To remove the limit, add this option:

```yaml
args:
- --allow-oversize-protos
```
