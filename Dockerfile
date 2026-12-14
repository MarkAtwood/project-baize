# Baize in one container: the API, the engine and the web client, all served
# by one binary on one port. `docker run -p 8080:8080 baize` is the whole of
# the setup.
#
# Base images are named in full, registry included, because podman refuses a
# short name with no search registry configured and docker does not mind
# either way: one spelling that builds under both.

# ---------------------------------------------------------- the web client
FROM docker.io/library/node:22-bookworm-slim AS web
WORKDIR /src/client
# Dependencies first, so a change to the source does not reinstall them.
COPY client/package.json client/package-lock.json ./
RUN npm ci
COPY client/tsconfig.json ./
COPY client/src ./src
COPY client/web ./web
RUN npm run build

# --------------------------------------------------------------- the server
FROM docker.io/library/rust:1.85-bookworm AS server
WORKDIR /src
# The crates are separate, with no workspace root, so each is copied whole.
# There is no cargo-chef dependency-caching stage here on purpose: it needs a
# second manifest-only copy of every crate, and this build is a few minutes.
#
# ponytail: no dependency layer caching, so any source change recompiles the
# dependency tree. The upgrade path is cargo-chef, worth adding when CI build
# time becomes the thing being waited on.
COPY engine ./engine
COPY server ./server
RUN cargo build --release --manifest-path server/Cargo.toml --locked

# -------------------------------------------------------------- the runtime
FROM docker.io/library/debian:bookworm-slim AS runtime
# ca-certificates so an operator can put this behind a proxy that needs TLS;
# the server itself makes no outbound connections.
RUN apt-get update \
 && apt-get install --no-install-recommends -y ca-certificates curl \
 && rm -rf /var/lib/apt/lists/*

# The server reads games/ and writes the data directory, so it runs as nobody
# and owns neither: the catalogue, the schema and the registry are read-only
# and the data directory is the one writable place.
WORKDIR /app
COPY --from=server /src/server/target/release/baize-server /usr/local/bin/baize-server
COPY --from=web /src/client/dist ./client/dist
COPY games ./games
COPY schema ./schema
COPY registry ./registry
RUN mkdir -p /app/data && chown nobody:nogroup /app/data
USER nobody

ENV BAIZE_BIND_ADDR=[::]:8080
ENV BAIZE_DATA_DIR=/app/data
EXPOSE 8080
VOLUME ["/app/data"]

# The server answers /health as soon as it is listening, and nothing else it
# does can make that answer wrong: there is no database behind it.
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD curl -fsS "http://127.0.0.1:8080/health" || exit 1

ENTRYPOINT ["baize-server"]
