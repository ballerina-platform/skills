# A container for running the benchmark's build tasks: they give an AI agent a full shell.
#   docker build -t ballerina-skill-bench benchmark
#   docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -e ANTHROPIC_API_KEY -v "$PWD:/repo:ro" -v "$PWD/benchmark/results:/repo/benchmark/results" -w /repo ballerina-skill-bench \
#       python3 benchmark/bench.py run --arm main=main --arm new=my-branch --suite quick
FROM eclipse-temurin:25-jdk
ARG BALLERINA=2201.14.0
RUN apt-get update && apt-get install -y --no-install-recommends curl git python3 unzip ca-certificates \
    && curl -fsSL https://deb.nodesource.com/setup_22.x | bash - && apt-get install -y --no-install-recommends nodejs \
    && ARCH="$(dpkg --print-architecture)" && case "$ARCH" in arm64) BAL_ARCH=linux-arm-x64 ;; *) BAL_ARCH=linux-x64 ;; esac \
    && curl -fsSL -o /tmp/bal.deb "https://dist.ballerina.io/downloads/${BALLERINA}/ballerina-${BALLERINA}-swan-lake-${BAL_ARCH}.deb" \
    && apt-get install -y /tmp/bal.deb && rm -rf /tmp/bal.deb /var/lib/apt/lists/* \
    && npm install -g @anthropic-ai/claude-code
RUN useradd -m bench && git config --system --add safe.directory '*'
USER bench
ENV BENCH_IN_CONTAINER=1
