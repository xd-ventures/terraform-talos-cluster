# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

FROM alpine:3.25@sha256:69447917796609cfd4bc55d0e4989e311549510ca3c5ee4eb768e25dce5f78bc
RUN apk add --no-cache age aws-cli coreutils zstd
LABEL org.opencontainers.image.source="https://github.com/xd-ventures/terraform-talos-cluster"
ENV HOME=/tmp
USER 1000:1000
WORKDIR /tmp
