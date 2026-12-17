#!/usr/bin/env bash
cd $(dirname $(realpath $0))
exec function-pythonic render --observed-resources vpc-created.yaml xr.yaml composition.yaml
