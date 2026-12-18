# How it works

Crossplane calls a composition function again and again. On each call it sends the XR and the resources that exist now (the *observed* state). The function returns the resources that should exist (the *desired* state).

function-pythonic creates an instance of your class for each call and runs its `compose` method. Your code describes everything as if it could all be created at once. function-pythonic then decides what is safe to send back.

```mermaid
flowchart LR
    A[Observed state] --> B[compose]
    B -- asks for more --> A
    B --> C[Checks]
    C --> D[Desired state]
```

1. `compose` runs. If it asks for existing resources or schemas that it does not have yet, Crossplane fetches them and calls the function again.
2. function-pythonic generates [Usages](dependencies.md#protect-dependencies-on-delete), if you turned them on.
3. It holds back the resources that have unknown values.
4. It checks which resources are ready.
5. Crossplane applies the desired state. When something changes, the cycle starts again.

## Unknown values

In most languages, reading `vpc.status.atProvider.id` before the VPC exists is an error. Here the read returns an *unknown* value. The unknown remembers the path that it came from.

You can assign an unknown to a field of another resource. After `compose` returns, function-pythonic looks for unknowns in each composed resource:

| The resource | What happens |
| --- | --- |
| Has no unknowns | It is sent to Crossplane. |
| Has unknowns and does not exist yet | It is held back until a later call. |
| Has unknowns and already exists | Each unknown field keeps its observed value, and a warning is reported. |

Set `unknownsFatal` to stop the composition in the last case. See [Control dependencies](dependencies.md#decide-what-happens-when-a-value-disappears).

The composite's `ResourcesComposed` condition lists the resources that have unknowns.

## Keep unknowns intact

An unknown does its job only while it is still an unknown. Converting it to a plain Python value erases it. An f-string converts it, so this line does not make the subnet wait. Until the VPC exists, the tag contains `<<UNKNOWN>>`:

```python
subnet.spec.forProvider.tags.Name = f"{vpc.status.atProvider.id}-public"
```

To compute with a value, test that it is present first. To keep the dependency, assign the unknown itself when it is missing:

```python
vpcId = vpc.status.atProvider.id
if vpcId:
    subnet.spec.forProvider.tags.Name = f"{vpcId}-public"
else:
    subnet.spec.forProvider.tags.Name = vpcId  # still unknown, so the subnet waits
```

Without the `else` branch, the subnet is created at once without the tag, and the tag is added later.

Truthiness means *present*, not *true*. A stored `false`, `0`, or `""` is truthy. Test flags with `self.spec.enabled == True`. The [truthiness table](protobuf.md#truthiness-and-conversions) lists every case.

## Readiness

Crossplane marks an XR ready when all its composed resources are ready. function-pythonic sets the readiness of each resource that your code does not set.

- ConfigMaps, Secrets, Namespaces, ServiceAccounts, and RBAC resources are ready when they exist.
- CronJobs, DaemonSets, Deployments, HorizontalPodAutoscalers, Ingresses, Jobs, PersistentVolumeClaims, Pods, ReplicaSets, Services, and StatefulSets each have their own check.
- All other kinds are ready when their `Ready` condition is true.

Assign `resource.ready` to decide for yourself, or set `autoReady` to `False` on the resource or the composite to turn the checks off. With the checks off, a resource is ready only when your code says so.

## Repeated passes

`compose` can run more than once for one reconciliation. When it asks for an [existing resource](required-resources.md) or a schema, Crossplane fetches it and calls the function again. Your class is created again each time, so do not keep state on `self` between calls.

Python modules and inline classes are cached. Module-level code runs once, and then again when a [package](python-packages.md) changes.
