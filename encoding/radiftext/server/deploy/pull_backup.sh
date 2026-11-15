#!/bin/sh
# Copies the server's nightly backups (database and page images) off the cluster, to ./radif-backups or $1.
set -e
pod=$(kubectl -n radif get pods -l app=radif-server -o name --field-selector=status.phase=Running | head -1 | cut -d/ -f2)
kubectl -n radif cp "$pod:/data/backups" "${1:-./radif-backups}"
ls -la "${1:-./radif-backups}"
