# Render and debug locally

`function-pythonic render` does the work of `crossplane render` in one Python process, without Docker. Every step of the Composition must have `functionRef.name: function-pythonic`.

```shell
pip install crossplane-function-pythonic
function-pythonic render xr.yaml composition.yaml
```

The [command line reference](command-line.md#render) lists all options.

## See what is missing

By default, a resource with unknown values is left out of the output, as it is in a cluster. To print it anyway, add `--render-unknowns`. Each missing value is printed as `UNKNOWN:` and the path that it comes from, such as `UNKNOWN:vpc.status.atProvider.id`:

```shell
function-pythonic render --render-unknowns xr.yaml composition.yaml
```

Add `--debug` to log each dependency and unknown.

## Render a later reconciliation

Put the resources that already exist in a file, and pass it with `--observed-resources`:

```shell
function-pythonic render --observed-resources observed.yaml xr.yaml composition.yaml
```

Each resource needs the `crossplane.io/composition-resource-name` annotation, with the name from your code:

```yaml
--8<-- "examples/vpc/vpc-created.yaml"
```

## Render a Python file or class

The second argument can also be a `.py` file, or the path of a class. You do not need a Composition:

```shell
function-pythonic render xr.yaml network.py
function-pythonic render --python-path src xr.yaml example.network.NetworkComposite
```

## Supply credentials

Put the Secrets that the pipeline steps name under `credentials` in the `--required-resources` file.

## Use data from a live cluster

With `--kube-context`, the command reads [required resources](required-resources.md) and connection Secrets from that cluster. The first argument can then name an XR in the cluster, as `kind:apiVersion:namespace:name`. For a cluster-scoped XR, use `kind:apiVersion:name`:

```shell
function-pythonic render --kube-context dev Network:example.crossplane.io/v1:default:demo
```

Without a second argument, the command uses the CompositionRevision that the XR refers to. Observed resources still come only from `--observed-resources`.

The command only reads from the cluster.

## Use a debugger

Add `breakpoint()` to your `compose` method, and run `function-pythonic render` as usual. Python stops at that line and opens `pdb`.

In an editor, create a launch configuration that runs the module `crossplane.pythonic.main` with the `render` arguments. Code in a `.py` file is easier to step through than an inline script, because the debugger can show its source.
