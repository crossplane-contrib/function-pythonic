import argparse
import logging
import pathlib
import sys


class Command:
    name: str | None = None
    command: str | None = None
    help: str | None = None
    description: str | None = None

    @classmethod
    def create(
        cls, subparsers: argparse._SubParsersAction[argparse.ArgumentParser]
    ) -> None:
        if cls.name is not None:
            parser: argparse.ArgumentParser = subparsers.add_parser(
                cls.name, help=cls.help, description=cls.description
            )
            parser.set_defaults(command=cls)
            cls.add_parser_arguments(parser)

    @classmethod
    def add_parser_arguments(cls, parser: argparse.ArgumentParser) -> None:
        pass

    @classmethod
    def add_function_arguments(cls, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--debug",
            "-d",
            action="store_true",
            help="Emit debug logs.",
        )
        parser.add_argument(
            "--log-name-width",
            type=int,
            default=40,
            metavar="WIDTH",
            help="Width of the logger name in the log output, default 40.",
        )
        parser.add_argument(
            "--logger-level",
            action="append",
            default=[],
            metavar="LOGGER=LEVEL",
            help="Logger level, for example: botocore.hooks=INFO",
        )
        parser.add_argument(
            "--python-path",
            action="append",
            default=[],
            metavar="DIRECTORY",
            help="Filing system directories to add to the python path.",
        )
        parser.add_argument(
            "--render-unknowns",
            "-u",
            action="store_true",
            help="Render resources with unknowns, useful during local development.",
        )
        parser.add_argument(
            "--allow-oversize-protos",
            action="store_true",
            help="Allow oversized protobuf messages",
        )
        parser.add_argument(
            "--crossplane-v1",
            action="store_true",
            help="Enable Crossplane V1 compatibility mode",
        )
        parser.add_argument(
            "--usages-replay-deletion",
            action=argparse.BooleanOptionalAction,
            default=True,
            help="Default replayDeletion value for generated Usages (default: %(default)s)",
        )

    def __init__(self, args: argparse.Namespace | None = None) -> None:
        self.args = args if args is not None else argparse.Namespace()
        self.initialize()

    def initialize(self) -> None:
        pass

    def initialize_function(self) -> None:
        formatter = Formatter(self.args.log_name_width)
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(formatter)
        logger = logging.getLogger()
        logger.handlers = [handler]
        logger.setLevel(logging.DEBUG if self.args.debug else logging.INFO)
        # Suppress noisy libraries, these can be overriden using --logger-level
        logging.getLogger("asyncio").setLevel(logging.INFO)
        logging.getLogger("grpc").setLevel(logging.INFO)
        logging.getLogger("httpcore").setLevel(logging.INFO)
        logging.getLogger("httpx").setLevel(logging.WARNING)
        logging.getLogger("kr8s").setLevel(logging.INFO)
        for logger_levels in self.args.logger_level:
            for logger_level in logger_levels.split(","):
                logger_level = logger_level.split("=")
                if len(logger_level) == 2:
                    logging.getLogger(logger_level[0]).setLevel(logger_level[1].upper())

        for path in reversed(self.args.python_path):
            sys.path.insert(0, str(pathlib.Path(path).expanduser().resolve()))

        if self.args.allow_oversize_protos:
            from google.protobuf.internal import api_implementation

            c_module = getattr(api_implementation, "_c_module", None)
            if c_module:
                c_module.SetAllowOversizeProtos(True)

    async def run(self) -> None:
        raise NotImplementedError()


class Formatter(logging.Formatter):
    def __init__(self, name_width: int):
        super().__init__(
            f"[{{asctime}}.{{msecs:03.0f}}] {{sname:{name_width}.{name_width}}} [{{levelname:8.8}}] {{message}}",
            "%Y-%m-%d %H:%M:%S",
            "{",
        )
        self.name_width = name_width

    def format(self, record: logging.LogRecord):
        sname = record.name
        extra = len(sname) - self.name_width
        if extra > 0:
            names = sname.split(".")
            for ix, name in enumerate(names):
                if len(name) > extra:
                    names[ix] = name[extra:]
                    break
                names[ix] = name[:1]
                extra -= len(name) - 1
            sname = ".".join(names)
        record.sname = sname
        return super().format(record)
