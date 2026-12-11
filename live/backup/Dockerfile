# The same main version as the database, for pg_dump
FROM postgres:16-alpine

RUN apk add --no-cache bash openssl rclone ca-certificates tzdata tar

COPY backup restore nightly /usr/local/bin/
RUN chmod +x /usr/local/bin/backup /usr/local/bin/restore /usr/local/bin/nightly

ENTRYPOINT []
CMD ["nightly"]
