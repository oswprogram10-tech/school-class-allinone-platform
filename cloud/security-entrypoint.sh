#!/bin/sh
# Updates only malware definitions. Installer approval remains blocked until a
# current database exists. The API must not be held up by mirror availability.
freshclam --user=app --datadir=/var/lib/clamav --log=/tmp/thinkgrow-freshclam.log --daemon --checks=12 || true
exec "$@"
