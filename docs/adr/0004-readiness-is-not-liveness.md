# 4. Readiness checks the database, liveness does not

## Status

Accepted

## Context

Kubernetes reacts very differently to the two probes:

- a failing **liveness** probe restarts the container;
- a failing **readiness** probe removes the pod from the Service endpoints, so
  it stops receiving traffic, and leaves it running.

A common mistake is to point both at the same "health" endpoint that also
checks dependencies. When the database has a problem, every pod fails
liveness, every pod restarts, and a database incident becomes a crash-looping
application on top of it. Monitoring hypervisors with Zabbix taught me the same
lesson from the other side: "host is up" and "service works" are different
triggers, and they call for different actions.

## Decision

- `/healthz` (liveness) only proves the process answers HTTP. It does not touch
  the database.
- `/readyz` (readiness) runs a query against SQLite and returns 503 if it fails.
  The store opens the file with `mode=rw`, so a missing file is an error rather
  than a new empty database.
- If the database cannot be initialised at startup, the app logs the error and
  stays up with `/readyz` failing, instead of exiting.
- Shutdown: the pod has a `preStop` sleep of 5 seconds, so endpoints and
  Traefik stop sending traffic before the app receives SIGTERM. uvicorn then
  stops accepting connections and waits up to 20 seconds for in-flight
  requests. `terminationGracePeriodSeconds: 30` covers both.

## Consequences

- Tested on k3d by making the SQLite file unreadable (`chmod 000`): the pod went
  `0/1 Ready` with 0 restarts and the ingress returned 503; after `chmod 644`
  it became Ready again on its own with its data intact.
- During a rolling update with a request every 100 ms, 646 out of 646 requests
  returned 200 (one replica, `maxSurge: 1`, `maxUnavailable: 0`).
- With a single replica, a failing readiness probe means a full outage for this
  service. That is the honest result: there is nothing healthy to route to.
- A process that is alive but deadlocked in a way that still answers
  `/healthz` would not be restarted. For this app that risk is small; a
  heavier service might add a watchdog or a startup probe.
