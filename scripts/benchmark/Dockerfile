# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

FROM docker.io/library/golang:1.26-alpine@sha256:ecb67f987aa1a57794c91d19ade7ae0209f2f0f5496aaef9e6ae85ddf92d02ab AS build
RUN apk add --no-cache git
WORKDIR /src
# etcd v3.6.7. Build both clients against the same source.
RUN git init && git fetch --depth 1 https://github.com/etcd-io/etcd.git e838ef116fc368b321ddf2e424167b15174fb80d && git checkout --detach FETCH_HEAD
RUN CGO_ENABLED=0 go build -o /out/benchmark ./tools/benchmark
RUN cd etcdctl && CGO_ENABLED=0 go build -o /out/etcdctl .

FROM docker.io/library/alpine:3.24@sha256:f59abe656b692d901e184be3445e084786602108599d2a51d229c0f5a48c71bf AS network-tools
RUN apk add --no-cache bash curl fio iperf3 iproute2 iproute2-tc iputils util-linux

FROM network-tools AS kubespan-observer
RUN apk add --no-cache tcpdump wireguard-tools-wg

FROM network-tools
COPY --from=build /out/ /usr/local/bin/
COPY netem.sh /tools/netem.sh
CMD ["sleep", "infinity"]
