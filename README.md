# function-pythonic

Write Crossplane compositions in Python. You write one class that describes every
resource. function-pythonic works out which resources depend on each other and creates
each one when its inputs exist.

**Documentation: <https://crossplane-contrib.github.io/function-pythonic/>**

```yaml
apiVersion: apiextensions.crossplane.io/v1
kind: Composition
metadata:
  name: networks.example.crossplane.io
spec:
  compositeTypeRef:
    apiVersion: example.crossplane.io/v1
    kind: Network
  mode: Pipeline
  pipeline:
  - step: compose-network
    functionRef:
      name: function-pythonic
    input:
      apiVersion: pythonic.fn.crossplane.io/v1alpha1
      kind: Composite
      composite: |
        class NetworkComposite(BaseComposite):
          def compose(self):
            vpc = self.resources.vpc('VPC', 'ec2.aws.m.upbound.io/v1beta1')
            vpc.spec.forProvider.region = self.spec.region
            vpc.spec.forProvider.cidrBlock = '10.0.0.0/16'

            subnet = self.resources.subnet('Subnet', 'ec2.aws.m.upbound.io/v1beta1')
            subnet.spec.forProvider.region = self.spec.region
            subnet.spec.forProvider.vpcId = vpc.status.atProvider.id
            subnet.spec.forProvider.cidrBlock = '10.0.0.0/20'

            self.status.vpcId = vpc.status.atProvider.id
```

The subnet needs the ID of the VPC. function-pythonic holds the subnet back until the VPC
has one.

## Install

```yaml
apiVersion: pkg.crossplane.io/v1
kind: Function
metadata:
  name: function-pythonic
spec:
  package: xpkg.crossplane.io/crossplane-contrib/function-pythonic:v0.7.1
```

To render compositions on your own machine, with Python 3.15:

```shell
pip install crossplane-function-pythonic
function-pythonic render xr.yaml composition.yaml
```

## Learn more

- [Write your first composition](https://crossplane-contrib.github.io/function-pythonic/get-started/)
- [Install in a cluster](https://crossplane-contrib.github.io/function-pythonic/install/), including Crossplane v1
- [Control dependencies](https://crossplane-contrib.github.io/function-pythonic/dependencies/)
- [Share Python code](https://crossplane-contrib.github.io/function-pythonic/python-packages/) from ConfigMaps and other resources
- [Composite API](https://crossplane-contrib.github.io/function-pythonic/composite/)
- [Examples](https://github.com/crossplane-contrib/function-pythonic/tree/main/examples), including all of the function-go-templating examples

## Work on the documentation

The site is built from `docs/` with [Zensical](https://zensical.org). To preview it, run
`uv run --group docs poe docs-serve`.
