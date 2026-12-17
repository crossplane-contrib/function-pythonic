# Control dependencies

Assigning a value from one resource to another already creates a dependency, as [How it works](how-it-works.md#unknown-values) explains. This page covers the cases where you need more control.

## Wait for a resource you take no value from

Use `addDependency` when a resource must wait for another one but does not read any of its fields. A Helm release that needs CRDs from a second release is a common case:

```python
crds = self.resources.crds("Release", "helm.crossplane.io/v1beta1")
crds.spec.forProvider.chart.repository = "oci://public.ecr.aws/karpenter"
crds.spec.forProvider.chart.name = "karpenter-crd"
crds.spec.forProvider.chart.version = "1.8.6"
crds.spec.forProvider.namespace = "karpenter"

karpenter = self.resources.karpenter("Release", "helm.crossplane.io/v1beta1")
karpenter.addDependency(crds)
karpenter.spec.forProvider.chart.repository = "oci://public.ecr.aws/karpenter"
karpenter.spec.forProvider.chart.name = "karpenter"
karpenter.spec.forProvider.chart.version = "1.8.6"
karpenter.spec.forProvider.namespace = "karpenter"
```

The `karpenter` release is held back until `crds` is ready. Set `crds.ready` before the call if the [automatic readiness check](how-it-works.md#readiness) is not the right test.

To wait for a field instead of readiness, pass the field as the second argument: `karpenter.addDependency(crds, crds.status.atProvider.state)`. The field must be a string, because it is stored in an annotation.

## Decide what happens when a value disappears

A resource may already exist when one of its inputs becomes unknown. By default, function-pythonic keeps the observed value of that field and reports a warning.

To stop the composition with a fatal result instead, set `unknownsFatal`:

```python
self.unknownsFatal = True  # every resource
subnet.unknownsFatal = False  # except this one
```

## Protect dependencies on delete

Crossplane does not delete composed resources in dependency order. A [Usage](https://docs.crossplane.io/latest/managed-resources/usages/) blocks the deletion of a resource that another one still uses. To generate Usages from the dependencies in your code, set `usages`:

```python
self.usages = True  # every resource
subnet.usages = False  # except this one
```

With `self.usages = True`, the [VPC example](get-started.md#create-resources-that-depend-on-each-other) gets a Usage that protects the VPC while the subnet exists. Usages also cover dependencies on [existing resources](required-resources.md).

### Choose whether a blocked deletion is replayed

Generated Usages set `spec.replayDeletion` to `true`. Crossplane then repeats a blocked deletion when the Usage is removed.

!!! warning

    A Usage is also removed during normal reconciliation. This happens when `compose` stops reading the dependent field, or when the observed name of the protected resource changes. If someone tried to delete the protected resource earlier, removing the Usage deletes it.

To avoid the replay, turn it off at one of these levels:

| Setting | Applies to | Default |
| --- | --- | --- |
| `--usages-replay-deletion` or `--no-usages-replay-deletion` | All compositions | `--usages-replay-deletion` |
| `self.usagesReplayDeletion` | All resources of the composite | The command line value |
| `resource.usagesReplayDeletion` | All Usages generated for the resource | The composite's value |

You cannot set it for a single dependency.
