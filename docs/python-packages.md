# Share Python code

Inline scripts are fine for short compositions. For longer code, write Python modules. You can then use your editor, run tests, and use one class in several compositions.

## Refer to a class by its path

Write the class in a module. A module must import `BaseComposite`:

```python title="greetings.py"
from crossplane.pythonic import BaseComposite


class GreetingComposite(BaseComposite):
    def compose(self):
        cm = self.resources.greeting("ConfigMap", "v1")
        cm.data.greeting = f"Hello, {self.parameters.who}!"
```

Then set `composite` to the full path of the class. Values under `parameters` are in `self.parameters`, so each composition can configure the class:

```yaml
- step: greet
  functionRef:
    name: function-pythonic
  input:
    apiVersion: pythonic.fn.crossplane.io/v1alpha1
    kind: Composite
    composite: example.greetings.GreetingComposite
    parameters:
      who: World
```

An inline script can also import from your modules.

## Choose how to deliver the modules

| Source | Use it when | Updates without a restart |
| --- | --- | --- |
| [ConfigMap](#load-modules-from-configmaps) | You deploy with kubectl, Kustomize, or GitOps | Yes |
| [Secret](#load-modules-from-other-resources) | The package has private or binary files | Yes |
| [EnvironmentConfig](#load-modules-from-other-resources) | You want a whole directory tree in one resource | Yes |
| [Composition](#load-modules-from-other-resources) | The code ships in a Crossplane Configuration package | Yes |
| [Mounted volume](#mount-modules-as-files) | You want no extra Kubernetes permissions | No |

## Load modules from ConfigMaps

1. Label the ConfigMap with `function-pythonic.package`. The label value is the Python package. Each key is a file in it:

    ```yaml
    apiVersion: v1
    kind: ConfigMap
    metadata:
      namespace: crossplane-system
      name: example-greetings
      labels:
        function-pythonic.package: example
    data:
      greetings.py: |
        from crossplane.pythonic import BaseComposite

        class GreetingComposite(BaseComposite):
            def compose(self):
                cm = self.resources.greeting('ConfigMap', 'v1')
                cm.data.greeting = f"Hello, {self.parameters.who}!"
    ```

    This ConfigMap makes the module `example.greetings`. An empty label value puts the files at the top level.

2. Give the function a service account and the `--packages-configmaps` option:

    ```yaml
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
                - --packages-configmaps
              serviceAccountName: function-pythonic
      serviceAccountTemplate:
        metadata:
          name: function-pythonic
    ```

    [Install in a cluster](install.md#set-command-line-options) shows how to attach it to the Function.

3. Allow the service account to watch ConfigMaps:

    ```yaml
    apiVersion: rbac.authorization.k8s.io/v1
    kind: ClusterRole
    metadata:
      name: function-pythonic
    rules:
    - apiGroups: ['']
      resources: [configmaps]
      verbs: [list, watch, patch]
    - apiGroups: ['']
      resources: [events]
      verbs: [create]
    ---
    apiVersion: rbac.authorization.k8s.io/v1
    kind: ClusterRoleBinding
    metadata:
      name: function-pythonic
    roleRef:
      apiGroup: rbac.authorization.k8s.io
      kind: ClusterRole
      name: function-pythonic
    subjects:
    - kind: ServiceAccount
      namespace: crossplane-system
      name: function-pythonic
    ```

!!! warning

    Anyone who can create a labelled ConfigMap in a watched namespace can run code in the function pod. By default, all namespaces are watched.

To watch only some namespaces, add `--packages-namespace` once for each namespace. A Role in each of those namespaces can then replace the ClusterRole.

## Load modules from other resources

These sources use the same label. Each needs its own option and permission to `list`, `watch`, and `patch` that kind.

| Kind | Option | Where the code goes |
| --- | --- | --- |
| Secret | `--packages-secrets` | `data`, as in a ConfigMap, base64 encoded |
| EnvironmentConfig | `--packages-environmentconfigs` | `data`, as a directory tree |
| Composition | `--packages-compositions` | `packages` in the function input, as a directory tree |

In a directory tree, a nested map is a directory. The label value is not used, but the label must be present:

```yaml
apiVersion: apiextensions.crossplane.io/v1beta1
kind: EnvironmentConfig
metadata:
  name: example-code
  labels:
    function-pythonic.package: 'true'
data:
  example:
    network:
      subnets.py: |
        def cidr(index):
            return f"10.0.{index * 16}.0/20"
```

This makes the module `example.network.subnets`.

EnvironmentConfigs and Compositions are cluster scoped, so you cannot combine their options with `--packages-namespace`.

## Mount modules as files

Mount a volume into the `package-runtime` container, and add the mount path with `--python-path`:

```yaml
--8<-- "examples/filing-system/runtime.yaml"
```

Restart the function to load changed files. The [filing-system example](https://github.com/crossplane-contrib/function-pythonic/tree/main/examples/filing-system) is complete.
