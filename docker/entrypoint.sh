#!/bin/sh
# Extract the DNS resolver from the container's resolv.conf so nginx can
# dynamically resolve the "backend" service name.  Works on both Docker
# (127.0.0.11) and Podman (network gateway, e.g. 10.89.x.1).
RESOLVER=$(awk '/^nameserver/{print $2; exit}' /etc/resolv.conf)
RESOLVER=${RESOLVER:-127.0.0.11}

sed -i "s/__RESOLVER__/${RESOLVER}/g" /etc/nginx/conf.d/default.conf

exec nginx -g 'daemon off;'
