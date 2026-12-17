# Read existing resources

A composition can read cluster resources that it did not create. Crossplane fetches them, so the function pod needs no Kubernetes permissions of its own. The Crossplane service account must be allowed to read them.

## Read one resource by name

Call an entry of `self.requireds` with the kind, the API version, and the name. The result is a list, so take its first item:

```python
vpc = self.requireds.vpc(
    "VPC", "ec2.aws.m.upbound.io/v1beta1", namespace="network", name="shared"
)[0]

subnet = self.resources.subnet("Subnet", "ec2.aws.m.upbound.io/v1beta1")
subnet.spec.forProvider.vpcId = vpc.status.atProvider.id
```

The name after `self.requireds` is your own label for the request. On the first pass the VPC is unknown. Crossplane fetches it and calls the function again. If the VPC does not exist, the subnet is held back in the same way as for a composed resource.

## Read all resources with a label

Pass `labels` instead of a name, and loop over the result:

```python
zones = self.requireds.zones(
    "ConfigMap", "v1", namespace="network", labels={"role": "zone"}
)
for zone in zones:
    subnet = self.resources[f"subnet-{zone.metadata.name}"](
        "Subnet", "ec2.aws.m.upbound.io/v1beta1"
    )
    subnet.spec.forProvider.availabilityZone = zone.data.zone
```

## Read a schema

`self.schemas` returns the OpenAPI schema of a kind. It needs a Crossplane version that supports it:

```python
if self.capabilities.schemas:
    schema = self.schemas.vpc("VPC", "ec2.aws.m.upbound.io/v1beta1")
    if schema.properties.spec:
        self.logger.info("The VPC schema is available")
```

## Read credentials

Credentials that the Composition step lists under `credentials` are in `self.credentials`:

```python
token = self.credentials.registry.token
```

## Supply the resources when you render locally

Without a cluster, put the resources in a YAML file and pass `--required-resources resources.yaml`. To read them from a live cluster, pass `--kube-context`. See [Render and debug locally](render.md).
