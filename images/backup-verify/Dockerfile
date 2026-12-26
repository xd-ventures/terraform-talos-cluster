# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

FROM alpine:3.25@sha256:deacde40308b959536d03736c06b3d40e090189155a25fe244ec5c606cf9dc2e
RUN apk add --no-cache age aws-cli coreutils zstd
LABEL org.opencontainers.image.source="https://github.com/xd-ventures/terraform-talos-cluster"
ENV HOME=/tmp
USER 1000:1000
WORKDIR /tmp
