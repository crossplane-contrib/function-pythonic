FROM ghcr.io/astral-sh/uv:0.14.0 AS requirements

COPY pyproject.toml uv.lock /
RUN ["/uv", "export", "--frozen", "--no-dev", "--no-emit-project", "--extra", "packages", "--extra", "pip-install", "--output-file", "/requirements.txt"]

FROM python:3.15-slim-trixie AS image

COPY --from=requirements /requirements.txt /root/
WORKDIR /
RUN pip install --root-user-action ignore --no-cache-dir --require-hashes --requirement /root/requirements.txt

COPY dist/*.whl /root/
RUN \
  set -eux && \
  pip install --root-user-action ignore --no-cache-dir --no-deps /root/*.whl && \
  rm -rf /root/*.whl /root/requirements.txt && \
  groupadd --gid 2000 pythonic && \
  useradd --uid 2000 --gid pythonic --home-dir /opt/pythonic --create-home --shell /usr/sbin/nologin pythonic && \
  mkdir --parents $(HOME=/opt/pythonic python -c 'import site;print(site.USER_SITE)') && \
  chown pythonic:pythonic --recursive /opt/pythonic

USER pythonic:pythonic
WORKDIR /opt/pythonic
EXPOSE 9443
ENTRYPOINT ["function-pythonic", "grpc"]
