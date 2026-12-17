# Function input

The `input` of a Composition pipeline step has `apiVersion: pythonic.fn.crossplane.io/v1alpha1` and `kind: Composite`.

Set either `composite` or `inlined`.

| Field | Type | Description |
| --- | --- | --- |
| `composite` | String | A Python script that defines one `BaseComposite` subclass, or the full path of a class, such as `example.greetings.GreetingComposite`. A value with a line break is a script. |
| `inlined` | String | The name of the field in the XR's `spec` that holds the script or class path. If it is set, `composite` is ignored. See [Inline code in an XR](inlined.md). |
| `parameters` | Object | Values for the class, available as `self.parameters`. |
| `step` | String | A name for this step's entry in the pipeline context. The default is a hash of the script. |
| `writeConnectionSecretToRef.name` | String | The name of the connection Secret. Crossplane v2 only. Without it, no Secret is composed. |
| `writeConnectionSecretToRef.namespace` | String | The namespace of the connection Secret. Required for a cluster-scoped XR. |
| `writeConnectionSecretToRef.resourceName` | String | The composed resource name of the Secret. The default is `connection-secret`. |
| `packages` | Object | A directory tree of Python files, loaded when `--packages-compositions` is set. See [Share Python code](python-packages.md#load-modules-from-other-resources). |

## Names available in a script

A script can use these names without an import. A module imports them from `crossplane.pythonic`.

| Name | Description |
| --- | --- |
| `BaseComposite` | The class to extend. See [Composite API](composite.md). |
| `Map`, `List`, `Unknown` | Create a value. |
| `Yaml`, `YamlAll`, `Json` | Parse a string into a value. |
| `B64Encode`, `B64Decode` | Encode or decode a base64 string. |
| `append` | The index that adds to the end of a list. |

[Values and messages](protobuf.md#top-level-helpers) describes the helpers.
