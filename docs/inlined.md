# Inline code in an XR

Some jobs run once, such as a setup step. For these, you can put the Python in the XR and share one Composition between all of them.

!!! warning

    Anyone who can create this XR can run Python in the function pod and create any resource that Crossplane can create. Limit access to the kind.

1. Create the API. The XR needs a string field for the code:

    ```yaml title="definition.yaml"
    --8<-- "examples/inlined/definition.yaml"
    ```

2. Create a Composition that sets `inlined` instead of `composite`. Its value, `composite`, is the name of the field in the XR's `spec`:

    ```yaml title="composition.yaml"
    --8<-- "examples/inlined/composition.yaml"
    ```

3. Create an XR with the code in that field:

    ```yaml title="xr.yaml"
    --8<-- "examples/inlined/xr.yaml"
    ```
