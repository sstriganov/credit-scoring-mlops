set -eu
case "${API_KEY:-}" in
    *[!A-Za-z0-9_-]*|'') echo "Invalid API_KEY" >&2; exit 1 ;;
esac
if [ "${#API_KEY}" -lt 32 ] || [ "${#API_KEY}" -gt 128 ]; then
    echo "Invalid API_KEY length" >&2
    exit 1
fi

umask 077
envsubst '${API_KEY}' < /opt/frontend/nginx.conf > /tmp/nginx.conf
unset API_KEY
exec nginx -c /tmp/nginx.conf -g 'daemon off;'
