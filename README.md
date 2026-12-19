# Ansible role: monitoring

[![CI](https://github.com/zapotocnylubos/ansible-role-monitoring/actions/workflows/ci.yml/badge.svg)](https://github.com/zapotocnylubos/ansible-role-monitoring/actions/workflows/ci.yml)

One place to see every machine's metrics and logs, and alerts when something is wrong, from the first apply, without
writing a rule. From one server to a fleet: the defaults fit a small setup, and a larger one is a few variables
(TLS, labels per project, more retention).

- **Agent** on every host: [Grafana Alloy](https://grafana.com/docs/alloy/) sends host and container metrics, the
  journal, every container's logs and your apps' own `/metrics` to the center.
- **Center** on one host, on Docker Compose: VictoriaMetrics and VictoriaLogs store, vmalert and Alertmanager alert,
  Gatus checks uptime, certificates and domains, Grafana shows it all.

## What you get

- **Alerts from the first apply**: a host down, a disk filling, CPU or memory high, a failed systemd unit, an OOM
  kill, a container restarting, clock skew, unusual outbound traffic, a failed or missed backup, a reboot or an
  upgrade waiting for a week, an interactive login, an endpoint down, a certificate or domain expiring.
- **The monitoring is monitored**: a Watchdog pings a dead-man URL every minute, and each host writes a heartbeat to
  its journal and its Docker logs, so a quiet host is told apart from one whose logs stopped arriving.
- **One token per host**, derived from a single secret, which can only push, and whose `host` label is forced: a
  compromised host cannot query the monitoring or pose as another host.
- **As small as you need**: without logs and uptime checks, the center is five containers.
- **Dashboards**: an overview of every host, one host in detail with its containers and logs, uptime, and the center's
  own health.
- **Hardened**: every container drops all capabilities and runs as a non-root user on a read-only filesystem; Alloy
  runs as its own user under a systemd sandbox; nothing is published beyond loopback unless you say so.
- Pinned versions, tested together in CI on every change; safe to run again.

## Requirements

- Debian 12 or 13, or Ubuntu 24.04, on every host.
- On the center: Docker Engine with the Compose plugin (for example with
  [`zapotocnylubos.docker`](https://github.com/zapotocnylubos/ansible-role-docker)), and disk for the retention you choose.
  Each service has a memory limit, a variable; a small fleet uses well under them. With logs, the first start
  downloads Grafana's VictoriaLogs plugin from grafana.com.
- On an agent that runs Docker: the Compose plugin too, for the heartbeat container.
- A network path from the agents to the center's ingest port (see [Reaching the center](#reaching-the-center)).

## Install

```yaml
# requirements.yml
roles:
  - name: zapotocnylubos.monitoring
    src: git+https://github.com/zapotocnylubos/ansible-role-monitoring.git
    version: v1.4.0
  # The center is deployed with it.
  - name: zapotocnylubos.compose_app
    src: git+https://github.com/zapotocnylubos/ansible-role-compose-app.git
    version: v1.0.0

collections:
  - name: community.docker
    version: ">=3.8.0"
```

## Quick start

Set the variables **in inventory** (`group_vars`, `host_vars`), not as role parameters: the center reads every
agent's label through `hostvars`, so applying with `--limit monitor` still knows the whole fleet.

```yaml
# group_vars/all.yml: every machine reports
monitoring_agent: true
monitoring_center_url: http://192.168.1.10:8427
monitoring_token_secret: "{{ vault_monitoring_token_secret }}"
```

```yaml
# host_vars/monitor.yml: one machine is the center
monitoring_center: true
# On a trusted LAN; see Reaching the center for TLS or a VPN.
monitoring_center_bind_address: 0.0.0.0
monitoring_center_allow_plain_http: true
monitoring_grafana_admin_password: "{{ vault_grafana_admin_password }}"
monitoring_alert_email_to: ops@example.com
monitoring_smtp_host: smtp.example.com
monitoring_smtp_from: monitoring@example.com
monitoring_smtp_username: monitoring@example.com
monitoring_smtp_password: "{{ vault_smtp_password }}"
monitoring_center_deadman_url: https://hc-ping.com/your-check-uuid
```

```yaml
# playbook.yml
- name: Monitoring
  hosts: all
  become: true
  roles:
    - zapotocnylubos.monitoring
```

The secret is made once, for the whole fleet, and kept in Vault:

```sh
openssl rand -hex 32   # into vault_monitoring_token_secret
```

Each host's token is derived from it and the host's label, on the controller, so a host only ever holds its own
token. A new host is accepted once the center has been applied with it in the inventory, so apply the center too
when you add a host. To replace one host's token, as when the host is compromised, give it its own
`monitoring_agent_token` (32 characters or more) and apply it and the center; changing the secret replaces them all.

### Reaching the center

By default the center publishes Grafana and the ingest port on `127.0.0.1` only. Pick how agents get in:

- **A trusted LAN**: `monitoring_center_bind_address: 0.0.0.0` and `monitoring_center_allow_plain_http: true`,
  as in the example above. Tokens travel unencrypted, so only where you trust the network.
- **TLS from the role**: set `monitoring_center_tls_cert` and `monitoring_center_tls_key`; see the TLS recipe.
- **Whatever you already run in front**: keep the center on loopback and forward to `127.0.0.1:8427` and
  `127.0.0.1:3000` with your reverse proxy or VPN (Caddy, Traefik, WireGuard, `tailscale serve`, ...).

When people open Grafana at another address than the bind address, set it so alerts link to it:

```yaml
monitoring_center_external_url: https://monitor.example.com
```

## Options

The ones you are most likely to change. Every option is in [`defaults/main.yml`](defaults/main.yml) and described in
[`meta/argument_specs.yml`](meta/argument_specs.yml).

| Variable                            | Default     | What it does                                                  |
| ----------------------------------- | ----------- | ------------------------------------------------------------- |
| `monitoring_agent`                  | `false`     | Run the agent on this host.                                   |
| `monitoring_center`                 | `false`     | Run the center on this host.                                  |
| `monitoring_center_url`             | required    | Where agents push to.                                         |
| `monitoring_token_secret`           | required    | The fleet's secret, from which hosts' tokens are derived. In Vault. |
| `monitoring_agent_token`            | `""`        | One host's own token instead of the derived one. In Vault.    |
| `monitoring_logs`                   | `true`      | Collect logs. In `group_vars/all`, so the center and agents agree. |
| `monitoring_uptime`                 | `true`      | Run Gatus for uptime checks and certificate and domain expiry. |
| `monitoring_labels`                 | `{}`        | Labels on all of a host's data, such as `project`.            |
| `monitoring_agent_scrape_targets`   | `[]`        | Your apps' local `/metrics` endpoints.                        |
| `monitoring_center_bind_address`    | `127.0.0.1` | Where the center publishes Grafana and the ingest port.       |
| `monitoring_center_external_url`    | bind address | Where people open Grafana; alerts link to it.                |
| `monitoring_grafana_admin_password` | required    | Grafana's admin password. In Vault.                           |
| `monitoring_alert_email_to`         | `""`        | Where alert emails go, with the `monitoring_smtp_*` settings. |
| `monitoring_alert_webhooks`         | `[]`        | Webhook receivers: ntfy, chat bridges, anything.              |
| `monitoring_center_deadman_url`     | `""`        | A dead-man check the Watchdog pings every minute.             |
| `monitoring_uptime_checks`          | `[]`        | Gatus endpoints to check from the center.                     |
| `monitoring_domains`                | `[]`        | Domains whose registration expiry is watched.                 |
| `monitoring_center_alert_overrides` | `{}`        | Turn off or retune a default alert.                           |
| `monitoring_metrics_retention`      | `13M`       | How long metrics are kept.                                    |
| `monitoring_logs_retention`         | `90d`       | How long logs are kept, with `monitoring_logs_max_disk`.      |
| `monitoring_agent_remove`           | `false`     | Remove the agent from a host (with `monitoring_agent: false`). |

## Recipes

**TLS without a VPN.** Give the center a certificate and key (both, or it stays on plain HTTP and loopback). Agents
then push to an `https://` URL with the certificate's name, and trust a private CA with `monitoring_center_ca_cert`:

```yaml
# host_vars/monitor.yml
monitoring_center_bind_address: 0.0.0.0
monitoring_center_tls_cert: "{{ lookup('file', 'monitor.crt') }}"
monitoring_center_tls_key: "{{ vault_monitor_key }}"
monitoring_center_external_url: https://monitor.example.com:3000
```

```yaml
# group_vars/all.yml
monitoring_center_url: https://monitor.example.com:8427
monitoring_center_ca_cert: "{{ lookup('file', 'ca.crt') }}"   # only for a private CA
```

A non-loopback address without TLS is refused, unless you set `monitoring_center_allow_plain_http: true` for a home
LAN.

**Projects on a larger setup.** Label each host, and the overview filters and groups by project:

```yaml
# group_vars/shop.yml
monitoring_labels:
  project: shop
  environment: production
```

**Your app's own metrics.** The agent scrapes them on the host itself, so `/metrics` never needs to be public:

```yaml
monitoring_agent_scrape_targets:
  - name: shop
    url: http://127.0.0.1:9100/metrics
```

**Email through Google Workspace.** Its SMTP relay sends as any address of your domain, so the sender needs no
mailbox. In the Admin console, under Gmail → Routing → SMTP relay service, allow only addresses in your domains and
require SMTP authentication and TLS; the user signs in with an app password.

```yaml
monitoring_smtp_host: smtp-relay.gmail.com
monitoring_smtp_from: monitoring@example.com
monitoring_smtp_username: you@example.com
monitoring_smtp_password: "{{ vault_google_app_password }}"
```

The relay refuses a client that greets it as `localhost`, which Alertmanager does by default; the center greets with
the sender's domain instead, or with `monitoring_smtp_hello`.

**ntfy.** ntfy renders Alertmanager's webhooks with its `alertmanager` template:

```yaml
monitoring_alert_webhooks:
  - url: https://ntfy.example.com/alerts?template=alertmanager
    token: "{{ vault_ntfy_token }}"
```

Every alert goes to every receiver, the email and each webhook alike; there is no routing by severity or project
yet.

**Uptime, certificates and domains.** Checks run from the center, and the center's own ports are always checked:

```yaml
monitoring_uptime_checks:
  - name: shop
    url: https://shop.example.com/health
    conditions:
      - "[STATUS] == 200"
monitoring_domains:
  - example.com
```

Each check needs a name, a url and conditions. CertificateExpiring watches every HTTPS check, and DomainExpiring
every listed domain, checked every six hours.

**Retune or turn off an alert.**

```yaml
monitoring_center_alert_overrides:
  DiskFull:
    threshold: 90
  NetworkAnomaly:
    enabled: false
```

**Your own rules and dashboards.** Rule files are in vmalert's (Prometheus') format. A dashboard goes in the Projects
folder, or in one you name:

```yaml
monitoring_center_rules:
  - files/shop-rules.yml
monitoring_center_dashboards:
  - files/shop.json
  - path: files/billing.json
    folder: Billing
```

**Report backups.** Any job writes a file to `/var/lib/monitoring/textfile/`, atomically (write, then rename):

```text
backup_last_run_timestamp_seconds{backup="db"} 1797510000
backup_last_success_timestamp_seconds{backup="db"} 1797510000
backup_last_run_success{backup="db"} 1
```

BackupFailed fires on a failed run, and BackupMissed when the last success is older than `monitoring_backup_max_age`
(26 hours).

**Remove the agent from a host.**

```yaml
# host_vars/old-server.yml
monitoring_agent: false
monitoring_agent_remove: true
```

It stops and purges Alloy and removes the agent's repository, timers, heartbeat and files; reports other jobs wrote
into the textfile directory stay. Apply the center afterwards, or simply drop the host from the inventory, to stop
alerting on it.

**A small center.** Leave out what you do not need. Without logs, there is no VictoriaLogs, no log shipping from
the agents and no heartbeat; without uptime checks, there is no Gatus. What stays is the core: metrics from every
host and container, HostDown, every metric alert, backups, the Watchdog and the dashboards.

```yaml
# group_vars/all.yml: the center and the agents must agree on logs
monitoring_logs: false
monitoring_uptime: false
```

Turning one off on a running center removes its containers and alerts; its data stays in `/srv/monitoring/data`
until you delete it. Lower the limits too, for example:

```yaml
monitoring_victoriametrics_memory_limit: 512m
monitoring_victorialogs_memory_limit: 512m
monitoring_grafana_memory_limit: 256m
monitoring_metrics_retention: 3M
monitoring_logs_retention: 30d
```

## What it alerts on

| Alert                                                       | When                                                       |
| ----------------------------------------------------------- | ---------------------------------------------------------- |
| HostDown                                                    | an inventory host with the agent sends no metrics for 5 minutes |
| HeartbeatMissing, DockerHeartbeatMissing                    | a host's journal or Docker logs stop arriving (with logs)  |
| DiskFull, DiskFillingUp                                     | over 80 %, or over 50 % and full within a day              |
| CpuHigh, MemoryHigh                                         | over 90 % for 30 minutes                                   |
| NetworkAnomaly                                              | outbound traffic 3× the past week's highest; silent the first week |
| ClockSkew, SystemdUnitFailed, OomKill, ContainerRestarting  | what they say                                              |
| AgentSendFailing                                            | an agent drops some of its data                            |
| RebootPending, HeldPackage, UpgradePending, OutdatedService | waiting for a week                                         |
| BackupFailed, BackupMissed                                  | the backup metrics above                                   |
| InteractiveLogin                                            | someone logged in to a shell over SSH, for 15 minutes      |
| EndpointDown, CertificateExpiring, DomainExpiring           | a check down; under 14 or 30 days left (with uptime)       |
| RuleEvaluationFailing, NotificationFailing, IngestStopped   | the center itself                                          |
| Watchdog                                                    | always, sent only to the dead-man URL                      |

A host that is down mutes its other alerts. Thresholds and durations are in [`files/alerts.yml`](files/alerts.yml).

## Good to know

- **The docker group.** On a host with Docker, Alloy joins the `docker` group to read container logs and metrics,
  which is root-equivalent. On a host without Docker it runs unprivileged.
- **When the center is down**, agents keep metrics in a write-ahead log for hours and send them on its return. Logs
  are retried for some minutes and then dropped: an outage longer than that loses the logs written during it.
- **Log retention on the hosts** (the journal, Docker's capped logs) is your baseline's, such as [`zapotocnylubos.baseline`](https://github.com/zapotocnylubos/ansible-role-baseline); the
  center keeps 90 days.
- **Grafana's apt key**, shipped with the role, expires on 2027-08-22; a release before then ships the next one.
- **The admin password** is set by the role whenever the variable changes.
- **OutdatedService** needs `needrestart` on the host; the role does not install it, since it changes how apt
  restarts services. [`zapotocnylubos.baseline`](https://github.com/zapotocnylubos/ansible-role-baseline) installs it.
- **InteractiveLogin** needs a report of logins in the textfile directory, which [`zapotocnylubos.baseline`](https://github.com/zapotocnylubos/ansible-role-baseline) writes:
  `host_interactive_login_last_timestamp_seconds{user="alice"}`. Ansible runs and `scp` do not count.
- **`monitoring_center_publish_internal`** publishes the internal services for debugging on fixed loopback ports:
  8428, 9428, 8880, 9093 and 8080.
- **Check mode on a new host** fails until the agent's first real run has installed `python3-apt` and
  `python3-debian`.
- **The center is deployed by [`zapotocnylubos.compose_app`](https://github.com/zapotocnylubos/ansible-role-compose-app)**,
  like every other stack on the host. Its secrets are in `/etc/compose-app/monitoring/`, readable by root only. Before
  every change it dumps Grafana's settings and Alertmanager's silences to `/var/backups/compose-app/monitoring/`,
  keeping the newest three. A full backup is still stopping the center and copying `/srv/monitoring/data`, where they
  live.

## Keeping it current

Every version is pinned in [`defaults/main.yml`](defaults/main.yml). [Renovate](https://docs.renovatebot.com/)
(`renovate.json`) proposes each update as a pull request, Alloy's from Grafana's apt repository, which lags GitHub's
releases, and CI tests it before you merge. Install the Renovate GitHub app on the repository to turn it on. The
apt key is the one thing it does not update.

## Development

```sh
bin/setup                      # the locked tools in .venv and the pinned collections
.venv/bin/yamllint . && .venv/bin/ansible-lint
.venv/bin/molecule test        # on a disposable machine with Docker: it applies the role to itself
bin/dashboards                 # regenerates files/dashboards after editing it
```

## License

MIT
