# Composite API

A composition is a subclass of `BaseComposite` with a `compose` method. The method can be `async`:

```python
from crossplane.pythonic import BaseComposite


class BucketComposite(BaseComposite):
    async def compose(self):
        bucket = self.resources.bucket("Bucket", "s3.aws.m.upbound.io/v1beta1")
        bucket.spec.forProvider.region = self.spec.region
        self.status.bucketArn = bucket.status.atProvider.arn
```

In the tables on this page, a *value* is a wrapped Kubernetes field that can be unknown. See [Values and messages](protobuf.md).

## `BaseComposite`

### The composite resource

| Field | Type | Description |
| --- | --- | --- |
| `self.apiVersion` | Value | The observed API version. |
| `self.kind` | Value | The observed kind. |
| `self.metadata` | Value | The observed metadata. |
| `self.spec` | Value | The observed spec. |
| `self.status` | Value | The desired status. To read the observed status, use `self.observed.status`. |
| `self.conditions` | [Conditions](#conditions) | The conditions of the composite. |
| `self.results` | [Results](#results) | The results to report as events. |
| `self.connection` | [Connection](#connection-details) | The connection details to write. |
| `self.connection.observed` | Map | The observed connection details. |
| `self.connectionSecret` | Value | The `name`, `namespace`, and `resourceName` of the connection Secret. |
| `self.ready` | Boolean or value | The readiness of the composite. `None` means undecided. |
| `self.observed` | Value | The whole observed composite. |
| `self.desired` | Value | The whole desired composite. |

### Resources and inputs

| Field | Type | Description |
| --- | --- | --- |
| `self.resources` | [Resources](#composed-resources) | The composed resources. |
| `self.requireds` | [Requireds](#required-resources) | Existing cluster resources to read. |
| `self.schemas` | [Schemas](#schemas) | OpenAPI schemas to read. |
| `self.parameters` | Value | The `parameters` of the [function input](function-input.md). |
| `self.credentials` | [Credentials](#credentials) | The credentials of the pipeline step. |
| `self.context` | Value | The pipeline context, shared with later steps. |
| `self.environment` | Value | The `apiextensions.crossplane.io/environment` entry of the context. |
| `self.capabilities` | [Capabilities](#capabilities) | What this version of Crossplane supports. |

### Settings

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `self.ttl` | Number | `60` | Seconds that Crossplane may cache this response instead of calling the function again. Must be an `int` or a `float`, so convert a value with `int()` first. Other types raise `TypeError`. |
| `self.autoReady` | Boolean | `True` | Check the [readiness](how-it-works.md#readiness) of composed resources. |
| `self.usages` | Boolean | `False` | Generate [Usages](dependencies.md#protect-dependencies-on-delete) for dependencies. |
| `self.usagesReplayDeletion` | Boolean | `--usages-replay-deletion` | The `replayDeletion` of generated Usages. |
| `self.unknownsFatal` | Boolean | `False` | Stop the composition when an existing resource gets an unknown value. |

### Low-level access

| Field | Type | Description |
| --- | --- | --- |
| `self.request` | [Message](protobuf.md#message) | The RunFunctionRequest. Read only. |
| `self.response` | [Message](protobuf.md#message) | The RunFunctionResponse. |
| `self.logger` | Logger | A Python logger that writes to the function's output. |

### Operations

A Crossplane Operation can also run a class. There is no composite resource in that case. These fields apply:

| Field | Type | Description |
| --- | --- | --- |
| `self.output` | Value | The output of the operation step. |
| `self.watched` | [Required resource](#one-required-resource) | The resource that triggered a WatchOperation. |

## Composed resources

`self.resources` holds the composed resources by name. `self.resources.vpc` and `self.resources['vpc']` are the same resource. It supports `len`, `in`, `del`, and iteration over `(name, resource)` pairs.

### Define a resource

Call a resource to set its type:

```python
self.resources.vpc(kind, apiVersion, namespace, name)
```

All arguments are optional. You can swap the first two. The call clears what was set before and returns the resource.

### `Resource`

| Field | Type | Description |
| --- | --- | --- |
| `resource.name` | String | The name in `self.resources`. |
| `resource.apiVersion`, `resource.kind` | Value | The desired type. |
| `resource.metadata` | Value | The desired metadata. |
| `resource.spec` | Value | The desired spec. |
| `resource.data` | Value | The desired data, for ConfigMaps and Secrets. |
| `resource.type` | Value | The desired type of a Secret. |
| `resource.externalName` | Value | The `crossplane.io/external-name` annotation. If the desired resource does not set it, the observed annotation is copied. |
| `resource.status` | Value | The observed status. Read only. |
| `resource.conditions` | [Conditions](#conditions) | The observed conditions. Read only. |
| `resource.connection` | Map | The observed connection details. |
| `resource.observed` | Value | The whole observed resource. It is falsy until the resource exists. |
| `resource.desired` | Value | The whole desired resource. |
| `resource.ready` | Boolean or value | The readiness. See [How it works](how-it-works.md#readiness). |

These settings override the composite's setting for one resource. Their default is `None`, which means to use the composite's value: `resource.autoReady`, `resource.usages`, `resource.usagesReplayDeletion`, and `resource.unknownsFatal`.

`resource.addDependency(other, field)`

:   Holds this resource back until `other` is ready. If you pass `field`, it waits for that field of `other` instead, which must be a string. The dependency is recorded in a `pythonic.dependency/<name>` annotation.

`resource.setReadyCondition(type='Ready')`

:   Sets `resource.ready` from the observed condition of that type.

## Required resources

`self.requireds` holds requests for existing resources by name. [Read existing resources](required-resources.md) shows how to use it.

Call an entry to set the request. The call returns the entry:

```python
vpcs = self.requireds.vpcs(kind, apiVersion, namespace, name, labels)
```

All arguments are optional, and you can swap the first two. A request is sent when both the kind and the API version are set.

The entry acts as a list of the resources that were found. It supports indexes, `len`, and iteration. It is falsy when nothing was found.

| Field | Type | Description |
| --- | --- | --- |
| `vpcs.name` | String | The name in `self.requireds`. |
| `vpcs.apiVersion`, `vpcs.kind` | String | The type to match. |
| `vpcs.namespace` | String | The namespace to match. |
| `vpcs.matchName` | String | The resource name to match. |
| `vpcs.matchLabels` | Map | The labels to match. |

### One required resource

Each item in the list, such as `vpc = vpcs[0]`, is read only.

| Field | Type | Description |
| --- | --- | --- |
| `vpc.name` | String | The name in `self.requireds`. |
| `vpc.apiVersion`, `vpc.kind` | Value | The type. |
| `vpc.metadata` | Value | The metadata. The resource's own name is `vpc.metadata.name`. |
| `vpc.spec`, `vpc.status` | Value | The spec and the status. |
| `vpc.data`, `vpc.type` | Value | The data and the type of a ConfigMap or Secret. |
| `vpc.conditions` | [Conditions](#conditions) | The conditions. |
| `vpc.connection` | Map | The connection details. |
| `vpc.observed` | Value | The whole resource. |

## Schemas

`self.schemas` holds requests for OpenAPI schemas by name. Call an entry with the kind and the API version:

```python
schema = self.schemas.vpc("VPC", "ec2.aws.m.upbound.io/v1beta1")
```

Attributes and keys read the schema itself, so `schema.properties.spec` is the schema of the spec. The entry is falsy until Crossplane supplies the schema. `schema.name`, `schema.apiVersion`, and `schema.kind` are the request.

## Conditions

`self.conditions`, `resource.conditions`, and the `conditions` of a required resource hold conditions by type. Only the composite's conditions can be changed. For the others, an assignment raises `ValueError`.

Iteration yields the conditions, sorted by type. The composite's conditions include the ones that are only observed.

Call a condition to set it:

```python
self.conditions.DatabaseReady(reason, message, status, claim)
```

| Field | Type | Description |
| --- | --- | --- |
| `condition.type` | String | The condition type. |
| `condition.status` | Boolean | `True`, `False`, or `None` for an unknown status. |
| `condition.reason` | String | A PascalCase reason for programs to read. |
| `condition.message` | String | Details for people to read. |
| `condition.lastTransitionTime` | datetime | The last change of the status. Read only. |
| `condition.claim` | Boolean | Also set the condition on the claim, if the XR has one. |

## Results

`self.results` reports results, which Crossplane turns into events. These methods add one and return it:

```python
self.results.info(reason, message, claim)
self.results.warning(reason, message, claim)
self.results.fatal(reason, message, claim)
```

After a fatal result, Crossplane applies none of the changes from this run. `compose` keeps running. `self.results` supports indexes, `len`, and iteration.

| Field | Type | Description |
| --- | --- | --- |
| `result.info`, `result.warning`, `result.fatal` | Boolean | The severity. |
| `result.reason` | String | A PascalCase reason for programs to read. |
| `result.message` | String | Details for people to read. |
| `result.claim` | Boolean | Also report the result on the claim, if the XR has one. |

## Connection details

`self.connection` holds the composite's connection details by key. Values are strings. `None` and unknown values are ignored. Call it to replace all details: `self.connection(username='admin')`.

On Crossplane v2, function-pythonic composes a Secret with the details when `self.connectionSecret.name` is set:

- The composed resource name is `self.connectionSecret.resourceName`, or `connection-secret`.
- The type of the Secret is `connection.crossplane.io/v1alpha1`.
- A cluster-scoped XR without `self.connectionSecret.namespace` gets a fatal `ConnectionNoNamespace` result.

On Crossplane v1, `self.connectionSecret` is the XR's `spec.writeConnectionSecretToRef`. Changing it raises `NotImplementedError`.

## Credentials

`self.credentials` holds the credentials of the pipeline step by name. Each credential holds its data by key:

```python
password = self.credentials.registry.password
```

Both support `len`, `in`, and iteration over `(name, value)` pairs.

## Capabilities

`self.capabilities` is falsy when the Crossplane version does not report capabilities. Each field is then `None`.

| Field | Crossplane can |
| --- | --- |
| `capabilities.requireds` | Fetch required resources. |
| `capabilities.credentials` | Pass credentials from Secrets. |
| `capabilities.conditions` | Apply conditions to the XR. |
| `capabilities.schemas` | Return OpenAPI schemas. |
