# sigrok-cli with the decoders of sigrok's development version, at one commit. Run it with --network none.
FROM ubuntu:26.04
RUN apt-get update && apt-get install -y --no-install-recommends sigrok-cli git ca-certificates && rm -rf /var/lib/apt/lists/*
RUN git clone -q https://github.com/sigrokproject/libsigrokdecode /srd && git -C /srd checkout -q 71f4514
ENV SIGROKDECODE_DIR=/srd/decoders
USER nobody
