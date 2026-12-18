# Examples

Every example is in the [examples directory](https://github.com/crossplane-contrib/function-pythonic/tree/main/examples). The test suite renders each one that has an `xr.yaml`. To render an example yourself, run the `render.sh` in its directory.

## Start here

| Example | Shows |
| --- | --- |
| [hello-world](https://github.com/crossplane-contrib/function-pythonic/tree/main/examples/hello-world) | The smallest composition |
| [vpc](https://github.com/crossplane-contrib/function-pythonic/tree/main/examples/vpc) | A dependency, before and after the first resource exists |
| [get-started-app](https://github.com/crossplane-contrib/function-pythonic/tree/main/examples/get-started-app) | The Deployment and Service from the Crossplane documentation |

## Cloud infrastructure

| Example | Shows |
| --- | --- |
| [eks-cluster](https://github.com/crossplane-contrib/function-pythonic/tree/main/examples/eks-cluster) | A full AWS network and EKS cluster, with helper methods and Usages |
| [aks-cluster](https://github.com/crossplane-contrib/function-pythonic/tree/main/examples/aks-cluster) | An AKS cluster on Crossplane v1, with its classes in ConfigMaps |
| [import-existing-vpc](https://github.com/crossplane-contrib/function-pythonic/tree/main/examples/import-existing-vpc) | Asynchronous calls to AWS to find and import a VPC |

## Features

| Example | Shows |
| --- | --- |
| [usages-extra](https://github.com/crossplane-contrib/function-pythonic/tree/main/examples/usages-extra) | A Usage for a resource that the composition did not create |
| [connections](https://github.com/crossplane-contrib/function-pythonic/tree/main/examples/connections) | Connection details and credentials |
| [connection-details-composition](https://github.com/crossplane-contrib/function-pythonic/tree/main/examples/connection-details-composition) | Connection details on Crossplane v2 |
| [helm-copy-secret](https://github.com/crossplane-contrib/function-pythonic/tree/main/examples/helm-copy-secret) | A vcluster Helm release whose kubeconfig is copied into an Argo CD cluster Secret, with the class in a ConfigMap |
| [filing-system](https://github.com/crossplane-contrib/function-pythonic/tree/main/examples/filing-system) | A class in a mounted file |
| [inlined](https://github.com/crossplane-contrib/function-pythonic/tree/main/examples/inlined) | Code in the XR |

## From function-go-templating

These examples do the same work as the examples of function-go-templating. Compare the two if you are moving from Go templates.

| Example | Shows |
| --- | --- |
| [inline](https://github.com/crossplane-contrib/function-pythonic/tree/main/examples/function-go-templating/inline) | Resources created in a loop |
| [conditions](https://github.com/crossplane-contrib/function-pythonic/tree/main/examples/function-go-templating/conditions) | Custom conditions |
| [context](https://github.com/crossplane-contrib/function-pythonic/tree/main/examples/function-go-templating/context) | The pipeline context and environment |
| [required-resources](https://github.com/crossplane-contrib/function-pythonic/tree/main/examples/function-go-templating/required-resources) | Existing cluster resources |
| [recursive](https://github.com/crossplane-contrib/function-pythonic/tree/main/examples/function-go-templating/recursive) | A composition that creates its own kind |
| [functions](https://github.com/crossplane-contrib/function-pythonic/tree/main/examples/function-go-templating/functions) | The equivalent of each template function |

## From function-sequencer

[function-sequencer](https://github.com/crossplane-contrib/function-pythonic/tree/main/examples/function-sequencer) delays resources by hand. You rarely need this, because [dependencies are automatic](dependencies.md).
