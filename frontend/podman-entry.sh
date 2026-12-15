#!/bin/sh
set -eu
resolver=$(awk '$1=="nameserver"{print $2;exit}' /etc/resolv.conf)
case "$resolver" in *:*) resolver="[$resolver]";; esac
test -n "$resolver"
sed "s|__DNS__|$resolver|" /etc/nginx/resilience.conf.template > /tmp/resilience-site.conf
sed 's|/etc/nginx/conf.d/\*.conf|/tmp/resilience-site.conf|' /etc/nginx/nginx.conf > /tmp/resilience-nginx.conf
grep -q '/tmp/resilience-site.conf' /tmp/resilience-nginx.conf
exec nginx -c /tmp/resilience-nginx.conf "$@"
