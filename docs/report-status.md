# Report status

## Write status fields

Assign to `self.status`. If the value is unknown, the field is left out until the value exists:

```python
self.status.vpcId = vpc.status.atProvider.id
```

`self.status` holds what this reconciliation writes. To read the status that the XR already has, use `self.observed.status`.

## Set a condition

Call a condition with a reason, a message, and a status:

```python
self.conditions.DatabaseReady("Available", "The database accepts connections", True)
```

The name after `self.conditions` is the condition type. On Crossplane v1, pass `claim=True` to copy the condition to the claim.

## Send an event

Crossplane turns each result into an event on the XR:

```python
self.results.info("Resized", "Storage was increased")
self.results.warning("Deprecated", "spec.size is replaced by spec.storage")
```

`self.results.fatal` also stops the composition. Crossplane applies none of the changes from that run:

```python
if self.spec.replicas and int(self.spec.replicas) > 10:
    self.results.fatal("TooManyReplicas", "spec.replicas must be 10 or less")
```

## Control readiness

To tie a resource's readiness to a different condition, use `setReadyCondition`:

```python
cluster.setReadyCondition("Synced")
```

You can also assign `resource.ready` or `self.ready`. The value can be `True`, `False`, or `None`, where `None` means undecided.

## Write connection details

Assign to `self.connection`, and read the details of a composed resource from its `connection`:

```python
self.connection.username = database.connection.username
self.connection.password = database.connection.password
```

Unknown values are skipped. On Crossplane v2, also name the Secret that stores the details, with the `writeConnectionSecretToRef` [function input](function-input.md) or in code:

```python
self.connectionSecret.name = f"{self.metadata.name}-connection"
```

Set the Secret's name before you assign to `self.connection`. A cluster-scoped XR must also set `self.connectionSecret.namespace`.

On Crossplane v1, the Secret comes from the XR's `spec.writeConnectionSecretToRef`.

## Change how often Crossplane calls again

`self.ttl` is the number of seconds that Crossplane may wait before it calls the function again. The default is 60:

```python
self.ttl = 300
```
