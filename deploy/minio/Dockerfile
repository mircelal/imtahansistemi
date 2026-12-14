# Docker Hub-dakı minio/minio imici silinib. Eyni server binarını mənbədən yığırıq
# ki, mövcud volume və MINIO_ROOT_* dəyişənləri olduğu kimi qalsın.
FROM golang:1.25-alpine AS build
RUN apk add --no-cache git
WORKDIR /src
ARG MINIO_REF=RELEASE.2025-10-15T17-29-55Z
RUN git clone --depth 1 --branch "${MINIO_REF}" https://github.com/minio/minio.git .
RUN go build -trimpath -ldflags "-s -w" -o /out/minio

FROM alpine:3.21
RUN apk add --no-cache curl ca-certificates
COPY --from=build /out/minio /usr/bin/minio
EXPOSE 9000 9001
ENTRYPOINT ["minio"]
CMD ["server", "/data", "--console-address", ":9001"]
