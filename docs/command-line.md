# Command line

## grpc

Runs the function as a server. The function package runs this command. To change its options in a cluster, use a [DeploymentRuntimeConfig](install.md#set-command-line-options). `--tls-certs-dir` defaults to the `TLS_SERVER_CERTS_DIR` environment variable, which Crossplane sets.

```text
--8<-- "tests/cli-help/grpc.txt"
```

## render

Renders a composition on your machine. See [Render and debug locally](render.md).

```text
--8<-- "tests/cli-help/render.txt"
```

## version

Prints the version of function-pythonic.
