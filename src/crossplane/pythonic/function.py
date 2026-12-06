"""A Crossplane composition function."""

import asyncio
import importlib
import inspect
import logging
import sys
import typing

import grpc
from google.protobuf.struct_pb2 import Struct

from crossplane.pythonic.composite import BaseComposite

from .. import pythonic
from . import protobuf
from .proto.v1 import run_function_pb2 as fnv1
from .proto.v1 import run_function_pb2_grpc as grpcv1

logger = logging.getLogger(__name__)


class FunctionRunner(grpcv1.FunctionRunnerServiceServicer):
    """A FunctionRunner handles gRPC RunFunctionRequests."""

    def __init__(self, renderUnknowns: bool = False, crossplane_v1: bool = False):
        """Create a new FunctionRunner."""
        self.renderUnknowns: bool = renderUnknowns
        self.crossplane_v1: bool = crossplane_v1
        self.clazzes: dict[str, type[pythonic.BaseComposite]] = {}

    def invalidate_module(self, module: str) -> None:
        ix = len(module)
        while ix > 0:
            module = module[:ix]
            if module in sys.modules:
                del sys.modules[module]
            ix = module.rfind(".")
        importlib.invalidate_caches()
        self.clazzes.clear()

    async def RunFunction(
        self,
        request: fnv1.RunFunctionRequest,
        context: grpc.aio.ServicerContext | None = None,
    ) -> fnv1.RunFunctionResponse:
        try:
            return await self.run_function(request)
        except Exception as e:  # noqa: BLE001
            return self.fatal(request, logger, "RunFunction", e)

    async def run_function(
        self, request: fnv1.RunFunctionRequest
    ) -> fnv1.RunFunctionResponse:
        composite: Struct = request.observed.composite.resource
        if composite and composite.fields:
            name: list[str] = list(
                reversed(str(composite["apiVersion"]).split("/")[0].split("."))
            )
            name.append(str(composite["kind"]))
            name.append(str(typing.cast(Struct, composite["metadata"])["name"]))
            logger = logging.getLogger(".".join(name))
            if "inlined" in request.input and request.input["inlined"]:  # noqa: RUF019
                if "spec" not in composite or str(
                    request.input["inlined"]
                ) not in typing.cast(Struct, composite["spec"]):
                    return self.fatal(
                        request,
                        logger,
                        f"Missing inlined spec.{request.input['inlined']}",
                    )
                composite: str = str(
                    typing.cast(Struct, composite["spec"])[
                        str(request.input["inlined"])
                    ],
                )
            else:
                if "composite" not in request.input:
                    return self.fatal(
                        request, logger, 'Missing composition input "composite"'
                    )
                composite: str = str(request.input["composite"])
            operation = False
        else:
            logger = logging.getLogger("operation")
            if "composite" not in request.input:
                return self.fatal(
                    request, logger, 'Missing operation input "composite"'
                )
            composite: str = str(request.input["composite"])
            operation = True

        # Ideally this is something the Function API provides
        if "step" in request.input:
            step = request.input["step"]
        else:
            step = str(hash(composite))

        clazz = self.clazzes.get(composite)
        if not clazz:
            if "\n" in composite:
                module = Module()
                try:
                    exec(composite, module.__dict__)  # noqa: S102
                except Exception as e:  # noqa: BLE001
                    return self.fatal(request, logger, "Exec", e)
                for field in dir(module):
                    value = getattr(module, field)
                    if (
                        inspect.isclass(value)
                        and issubclass(value, pythonic.BaseComposite)
                        and value != pythonic.BaseComposite
                    ):
                        if clazz:
                            return self.fatal(
                                request,
                                logger,
                                "Composite script has multiple BaseComposite classes",
                            )
                        clazz = value
                if not clazz:
                    return self.fatal(
                        request,
                        logger,
                        "Composite script does not have a BaseComposite class",
                    )
            else:
                composite: list[str] = composite.rsplit(".", 1)
                if len(composite) == 1:
                    return self.fatal(
                        request,
                        logger,
                        f"Composite class name does not include module: {composite[0]}",
                    )
                try:
                    module = importlib.import_module(composite[0])
                except Exception as e:  # noqa: BLE001
                    return self.fatal(request, logger, "Import module", e)
                clazz = getattr(module, composite[1], None)
                if not clazz:
                    return self.fatal(
                        request,
                        logger,
                        f"{composite[0]} does not define: {composite[1]}",
                    )
                composite: str = ".".join(composite)
                if not inspect.isclass(clazz):
                    return self.fatal(request, logger, f"{composite} is not a class")
                if not issubclass(clazz, pythonic.BaseComposite):
                    return self.fatal(
                        request,
                        logger,
                        f"{composite} is not a subclass of BaseComposite",
                    )
            self.clazzes[composite] = clazz

        if operation:
            if "\n" in composite:
                logger = logging.getLogger(f"operation.{clazz.__name__}")
            else:
                logger = logging.getLogger(f"operation.{composite}")

        try:
            composite: BaseComposite = clazz(self.crossplane_v1, request, logger)
        except Exception as e:  # noqa: BLE001
            return self.fatal(request, logger, "Instantiate", e)

        step = composite.context._pythonic[step]
        iteration = int(step.iteration) + 1
        step.iteration = iteration
        composite.context.iteration = iteration
        if iteration == 1 and not logger.isEnabledFor(logging.DEBUG):
            if len(composite.context._pythonic) == 1:
                logger.info("Starting compose")
            else:
                logger.info(
                    f"Starting compose, {ordinal(len(composite.context._pythonic))} step"
                )
        else:
            logger.debug(
                f"Starting compose, {ordinal(len(composite.context._pythonic))} step, {ordinal(iteration)} pass"
            )

        try:
            result = composite.compose()
            if asyncio.iscoroutine(result):
                await result
        except Exception as e:  # noqa: BLE001
            return self.fatal(request, logger, "Compose", e)

        schemas = self.get_schemas(step, composite)
        requireds = self.get_requireds(step, composite)
        if schemas or requireds:
            if schemas:
                logger.debug(f"Required schemas: {','.join(schemas)}")
            if requireds:
                logger.debug(f"Required resources: {','.join(requireds)}")
        else:
            self.process_usages(composite)
            self.process_unknowns(composite)
            # Perform auto ready on all resources.
            for _, resource in composite.resources:
                resource.ready  # noqa: B018
            logger.info("Completed compose")

        return typing.cast(fnv1.RunFunctionResponse, composite.response._message)

    def fatal(
        self,
        request: fnv1.RunFunctionRequest,
        logger: logging.Logger,
        message: str,
        exception: Exception | None = None,
    ) -> fnv1.RunFunctionResponse:
        if exception:
            message += " exception"
            logger.exception(message)
            m = str(exception)
            if not m:
                m = exception.__class__.__name__
            message += ": " + m
        else:
            logger.error(message)
        return fnv1.RunFunctionResponse(
            meta=fnv1.ResponseMeta(
                tag=request.meta.tag,
            ),
            results=[
                fnv1.Result(
                    severity=fnv1.SEVERITY_FATAL,
                    message=message,
                )
            ],
        )

    def get_schemas(self, step: protobuf.Value, composite: BaseComposite) -> list[str]:
        schemas: list[str] = []
        for name, schema in composite.schemas:
            if len(schema.kind) and len(schema.apiVersion):
                s = pythonic.Map(kind=schema.kind, apiVersion=schema.apiVersion)
                if s != step.schemas[name]:
                    step.schemas[name] = s
                    # Check if the schema was supplied by a bootstrap schema,
                    # Crossplane will deal with refetching if the criteria changed.
                    if not schema:
                        schemas.append(name)
        return schemas

    def get_requireds(
        self, step: protobuf.Value, composite: BaseComposite
    ) -> list[str]:
        requireds: list[str] = []
        for name, required in composite.requireds:
            if len(required.kind) and len(required.apiVersion):
                r = pythonic.Map(kind=required.kind, apiVersion=required.apiVersion)
                if len(required.namespace):
                    r.namespace = required.namespace
                if len(required.matchName):
                    r.matchName = required.matchName
                for key, value in required.matchLabels:
                    r.matchLabels[key] = value
                if r != step.requireds[name]:
                    step.requireds[name] = r
                    # Check if the required was supplied by a bootstrap requirement,
                    # Crossplane will deal with refetching if the criteria changed.
                    if not required:
                        requireds.append(name)
        return requireds

    def process_usages(self, composite: BaseComposite) -> None:
        if self.crossplane_v1:
            apiVersion = "apiextensions.crossplane.io/v1beta1"
        else:
            apiVersion = "protection.crossplane.io/v1beta1"
        for _, resource in sorted(entry for entry in composite.resources):
            dependencies = resource.desired._getDependencies
            if dependencies:
                if composite.logger.isEnabledFor(logging.DEBUG):
                    for destination, source in sorted(dependencies.items()):
                        destination = self.trimFullName(destination)
                        source = self.trimFullName(source)
                        composite.logger.debug(f"Dependency: {destination} = {source}")
                if resource.usages or (resource.usages is None and composite.usages):
                    resources = {}
                    requireds = {}
                    for destination, source in sorted(dependencies.items()):
                        name = source.split(".")
                        if (
                            len(name) > 5
                            and name[0] in ("request", "response")
                            and name[1] in ("observed", "desired")
                            and name[2] == "resources"
                            and name[4] == "resource"
                        ):
                            if name[3] not in resources:
                                resources[name[3]] = []
                            resources[name[3]].append(
                                f"{'.'.join(destination.split('.')[5:])} = {'.'.join(name[5:])}"
                            )
                        elif (
                            len(name) > 5
                            and name[0] == "request"
                            and name[1] in ("required_resources", "extra_resources")
                            and name[3].startswith("items[")
                            and name[3][-1] == "]"
                            and name[4] == "resource"
                        ):
                            key = (name[2], int(name[3][6:-1]))
                            if key not in requireds:
                                requireds[key] = []
                            requireds[key].append(
                                f"{'.'.join(destination.split('.')[5:])} = {'.'.join(name[5:])}"
                            )
                    for name, dependencies in resources.items():
                        source = composite.resources[name]
                        name: list[str] = [str(resource.name), str(source.kind)]
                        if source.metadata.namespace:
                            name.append(str(source.metadata.namespace))
                        name.append(str(source.observed.metadata.name))
                        usage = composite.resources["_".join(name)](apiVersion, "Usage")
                        usage.spec.reason = "\n".join(dependencies)
                        usage.spec.replayDeletion = True
                        usage.spec.by.apiVersion = resource.apiVersion
                        usage.spec.by.kind = resource.kind
                        usage.spec.by.resourceRef.name = resource.observed.metadata.name
                        usage.spec.of.apiVersion = source.apiVersion
                        usage.spec.of.kind = source.kind
                        usage.spec.of.resourceRef.name = source.observed.metadata.name
                        if not self.crossplane_v1:
                            if composite.metadata.namespace:
                                if (
                                    source.metadata.namespace
                                    and source.metadata.namespace
                                    != composite.metadata.namespace
                                ):
                                    usage.spec.of.resourceRef.namespace = (
                                        source.metadata.namespace
                                    )
                            elif resource.metadata.namespace:
                                usage.metadata.namespace = resource.metadata.namespace
                                if (
                                    source.metadata.namespace
                                    and source.metadata.namespace
                                    != resource.metadata.namespace
                                ):
                                    usage.spec.of.resourceRef.namespace = (
                                        source.metadata.namespace
                                    )
                            else:
                                usage.kind = "ClusterUsage"
                    for key, dependencies in requireds.items():
                        source = composite.requireds[key[0]][key[1]]
                        name: list[str] = [str(resource.name), str(source.kind)]
                        if source.metadata.namespace:
                            name.append(str(source.metadata.namespace))
                        name.append(str(source.metadata.name))
                        usage = composite.resources["_".join(name)](apiVersion, "Usage")
                        usage.spec.reason = "\n".join(dependencies)
                        usage.spec.replayDeletion = True
                        usage.spec.by.apiVersion = resource.apiVersion
                        usage.spec.by.kind = resource.kind
                        usage.spec.by.resourceRef.name = resource.observed.metadata.name
                        usage.spec.of.apiVersion = source.apiVersion
                        usage.spec.of.kind = source.kind
                        usage.spec.of.resourceRef.name = source.observed.metadata.name
                        if not self.crossplane_v1:
                            if composite.metadata.namespace:
                                if (
                                    source.metadata.namespace
                                    and source.metadata.namespace
                                    != composite.metadata.namespace
                                ):
                                    usage.spec.of.resourceRef.namespace = (
                                        source.metadata.namespace
                                    )
                            elif resource.metadata.namespace:
                                usage.metadata.namespace = resource.metadata.namespace
                                if (
                                    source.metadata.namespace
                                    and source.metadata.namespace
                                    != resource.metadata.namespace
                                ):
                                    usage.spec.of.resourceRef.namespace = (
                                        source.metadata.namespace
                                    )
                            else:
                                usage.kind = "ClusterUsage"

    def process_unknowns(self, composite: BaseComposite) -> None:
        unknownResources: list[str] = []
        warningResources: list[str] = []
        fatalResources: list[str] = []
        for name, resource in sorted(entry for entry in composite.resources):
            unknowns = resource.desired._getUnknowns
            if unknowns:
                unknownResources.append(name)
                warning = False
                fatal = False
                if resource.observed:
                    warningResources.append(name)
                    warning = True
                    if resource.unknownsFatal or (
                        resource.unknownsFatal is None and composite.unknownsFatal
                    ):
                        fatalResources.append(name)
                        fatal = True
                if composite.logger.isEnabledFor(logging.DEBUG):
                    for destination, source in sorted(unknowns.items()):
                        destination = self.trimFullName(destination)
                        source = self.trimFullName(source)
                        if fatal:
                            composite.logger.error(
                                f"Observed unknown: {destination} = {source}"
                            )
                        elif warning:
                            composite.logger.warning(
                                f"Observed unknown: {destination} = {source}"
                            )
                        else:
                            composite.logger.debug(
                                f"Desired unknown: {destination} = {source}"
                            )
                if resource.observed:
                    resource.desired._patchUnknowns(resource.observed)
                elif self.renderUnknowns:
                    resource.desired._renderUnknowns(self.trimFullName)
                else:
                    del composite.resources[name]

        if fatalResources:
            level = composite.logger.error
            reason = "FatalUnknowns"
            message = f"Observed resources with unknowns: {','.join(fatalResources)}"
            status = False
            result = composite.results.fatal
        elif warningResources:
            level = composite.logger.warning
            reason = "ObservedUnknowns"
            message = f"Observed resources with unknowns: {','.join(warningResources)}"
            status = False
            result = composite.results.warning
        elif unknownResources:
            level = composite.logger.info
            reason = "DesiredUnknowns"
            message = f"Desired resources with unknowns: {','.join(unknownResources)}"
            status = False
            result = composite.results.info
        else:
            level = None
            reason = "AllComposed"
            message = "All resources are composed"
            status = True
            result = None
        if not composite.logger.isEnabledFor(logging.DEBUG) and level:
            level(message)
        composite.conditions.ResourcesComposed(reason, message, status)
        if result:
            result(reason, message)

    def trimFullName(self, name: str) -> str:
        name: list[str] = name.split(".")
        for values in (
            ("request", "observed", "composite", "resource"),
            ("response", "desired", "composite", "resource"),
            ("request", "observed", "resources", None, "resource"),
            ("response", "desired", "resources", None, "resource"),
            ("request", "required_resources", None, "items", None, "resource"),
            ("request", "extra_resources", None, "items", None, "resource"),
        ):
            if len(values) < len(name):
                ix = 0
                for iv, value in enumerate(values):
                    if value and value != name[ix]:
                        if (
                            not name[ix].startswith(f"{value}[")
                            or iv + 1 >= len(values)
                            or values[iv + 1]
                        ):
                            break
                        continue
                    ix += 1
                else:
                    ix = 0
                    for value in values:
                        if value:
                            if value == name[ix]:
                                del name[ix]
                            elif ix:
                                name[ix - 1] += name[ix][len(value) :]
                                del name[ix]
                            else:
                                name[ix] = name[ix][len(value) :]
                        else:
                            ix += 1
                    break
        return ".".join(name)


def ordinal(ix: int) -> str:
    if 11 <= (ix % 100) <= 13:
        suffix = "th"
    else:
        suffix = ["th", "st", "nd", "rd", "th"][min(ix % 10, 4)]
    return str(ix) + suffix


class Module:
    def __init__(self):
        self.BaseComposite = pythonic.BaseComposite
        self.append = pythonic.append
        self.Map = pythonic.Map
        self.List = pythonic.List
        self.Unknown = pythonic.Unknown
        self.Yaml = pythonic.Yaml
        self.YamlAll = pythonic.YamlAll
        self.Json = pythonic.Json
        self.B64Encode = pythonic.B64Encode
        self.B64Decode = pythonic.B64Decode
