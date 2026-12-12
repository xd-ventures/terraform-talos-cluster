# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

FROM quay.io/cilium/cilium-cli:v0.20.3@sha256:55a110d613a2dd88cacc5995ac2ee2b832c0e331db8f7c64a584a2ce0b534788 AS cli
FROM registry.k8s.io/kubectl:v1.36.7@sha256:3f2cf571aa96e47b5df0c4770aef92322e9c6542ca8c3c412a5cb6c108a24ecc AS kubectl
FROM alpine:3.25@sha256:69447917796609cfd4bc55d0e4989e311549510ca3c5ee4eb768e25dce5f78bc

LABEL org.opencontainers.image.source="https://github.com/xd-ventures/terraform-talos-cluster"
COPY --from=cli /usr/local/bin/cilium /usr/local/bin/cilium
COPY --from=kubectl /bin/kubectl /usr/local/bin/kubectl
ENV HOME=/tmp
USER 65532:65532
WORKDIR /tmp
