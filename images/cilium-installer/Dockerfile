# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

FROM quay.io/cilium/cilium-cli:v0.20.3@sha256:55a110d613a2dd88cacc5995ac2ee2b832c0e331db8f7c64a584a2ce0b534788 AS cli
FROM registry.k8s.io/kubectl:v1.36.7@sha256:3f2cf571aa96e47b5df0c4770aef92322e9c6542ca8c3c412a5cb6c108a24ecc AS kubectl
FROM alpine:3.24@sha256:f59abe656b692d901e184be3445e084786602108599d2a51d229c0f5a48c71bf

LABEL org.opencontainers.image.source="https://github.com/xd-ventures/terraform-talos-cluster"
COPY --from=cli /usr/local/bin/cilium /usr/local/bin/cilium
COPY --from=kubectl /bin/kubectl /usr/local/bin/kubectl
ENV HOME=/tmp
USER 65532:65532
WORKDIR /tmp
