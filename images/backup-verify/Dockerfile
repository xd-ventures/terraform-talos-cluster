# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

FROM alpine:3.24@sha256:f59abe656b692d901e184be3445e084786602108599d2a51d229c0f5a48c71bf
RUN apk add --no-cache age aws-cli coreutils zstd
LABEL org.opencontainers.image.source="https://github.com/xd-ventures/terraform-talos-cluster"
ENV HOME=/tmp
USER 1000:1000
WORKDIR /tmp
