---
title: Crossplane compositions in Python
hide:
  - navigation
  - toc
---

<div class="fp-hero" markdown>

# Write Crossplane compositions in Python

function-pythonic is a Crossplane composition function. You write one Python class that describes every resource. It works out which resources depend on each other and creates each one when its inputs exist.

[Write your first composition](get-started.md){ .md-button .md-button--primary }
[Install in a cluster](install.md){ .md-button }

</div>

<div class="fp-demo" markdown>
<div markdown>

```python title="The Python in your Composition"
--8<-- "examples/vpc/composition.yaml:python"
```

</div>
<div markdown>

=== "1. Nothing exists yet"

    The subnet needs an ID that AWS has not assigned. function-pythonic sends the VPC to Crossplane, holds the subnet back, and says why in the status of the XR.

    ```yaml
    --8<-- "tests/examples-cli/vpc/render.yaml:2:18"
    ```

=== "2. The VPC is created"

    The ID is known, so the same code now creates the subnet.

    ```yaml
    --8<-- "tests/examples-cli/vpc/render-vpc-created.yaml:21:42"
    ```

</div>
</div>

## What you get

<div class="fp-facts" markdown>

- **Missing fields do not raise.** Reading `vpc.status.atProvider.id` before the VPC exists returns an *unknown* value. Assign it like any other value. [How it works](how-it-works.md)
- **Protection on delete.** Set `self.usages = True` and function-pythonic generates a Crossplane Usage for each dependency, so the VPC cannot be deleted before its subnet. [Control dependencies](dependencies.md)
- **Readiness for common kinds.** Deployments, Jobs, Services, Ingresses, and others are checked by their own rules. Everything else uses its `Ready` condition. [How readiness is decided](how-it-works.md#readiness)
- **Local rendering without a cluster.** `function-pythonic render` runs your composition as a Python process, so you can use your own debugger. [Render and debug locally](render.md)
- **Real Python modules.** Keep classes in `.py` files, test them, and load them from a ConfigMap or a mounted volume. [Share Python code](python-packages.md)
- **The rest of Crossplane's function API.** Read existing cluster resources, request schemas, set conditions and events, and write connection details. [Composite API](composite.md)

</div>

## Is it a good fit?

Use function-pythonic when your compositions have logic: loops, values computed from other resources, or code that several compositions share. If a composition copies a few fields into one resource, function-patch-and-transform needs less to learn.

If you are moving from Go templates, the [examples](examples.md#from-function-go-templating) reimplement the function-go-templating examples in Python.
