# Plan: zapotocnylubos.monitoring

An Ansible role that gives a fleet one place to see every machine's metrics and logs, and alerts when something is
wrong, from the first apply, without anyone writing rules. The same role serves a homelab of three machines and a
company's servers: the defaults are the homelab, the company is variables.

It is written to satisfy the observability rules of `zapolu/standards` (O1 to O11, H7, H9, and the reporting half of
B4), but it names no company and depends on nothing of Zapolu's.

Revision 2, after two reviews (architecture and operations; Ansible, security and testing). What changed and why is
at the end.

## Shape

One role, two parts, switched per host:

```yaml
# group_vars/all.yml: every machine reports
monitoring_agent: true
monitoring_center_url: https://monitor.example.ts.net:8427
monitoring_agent_token: "{{ vault_monitoring_tokens[inventory_hostname] }}"

# host_vars/monitor.yml: one machine is the center
monitoring_center: true
```

- **Agent** on every host: collects, then pushes to the center. Nothing reaches into a host from outside (O9).
- **Center** on one host: stores, shows, evaluates rules, alerts, and checks uptime from outside the services.

One role rather than two: both halves share the contract between them (URL, tokens, label names, the textfile
metrics other roles write), and one version of the role pins both sides of it.

**The center reads the fleet from the inventory, never from the play.** Its list of agents is every host in
`groups[monitoring_center_agents_group]` (default `all`) whose `hostvars[h].monitoring_agent` is true, with each
host's token from `hostvars[h].monitoring_agent_token` and label from `hostvars[h].monitoring_host_label | default(h)`.
Inventory, group and host variables are visible through `hostvars` under `--limit`, so `-l monitor` rewrites the center
with the whole fleet, not with itself. A new host's token is accepted once the center is applied again; the README
says so. The variables are therefore set in inventory, not in role parameters or play `vars`.

## Agent

Grafana Alloy, installed natively from Grafana's apt repository and run by systemd as the packaged `alloy` user.
Native, not a container: it reads the host's `/proc`, `/sys`, journal and mounts without a privileged container, and a
host without Docker (a NAS, a Proxmox node) is still covered.

**Install.** `deb822_repository` with `signed_by` pointing at the key shipped in the role, whose fingerprint the role
states. The version is pinned by `/etc/apt/preferences.d/alloy` (`Pin: version <pin>`, priority 1001) and installed as
`alloy=<pin>`, not held with `dpkg --set-selections`: a hold would fire the role's own HeldPackage alert and block
the next upgrade. The config is checked with `alloy fmt` before it is written, and changes reload Alloy
(`systemctl reload`), not restart it.

**Rights.** `alloy` joins `systemd-journal` and `adm` for the journal, and `docker` only where Docker is present.
The `docker` group is root-equivalent; the README says so plainly. A host without Docker runs Alloy unprivileged. A
systemd drop-in adds `ProtectSystem=strict`, `ReadWritePaths=/var/lib/alloy` and `MemoryMax`
(`monitoring_agent_memory_max`, default 512M). The token is a file, `/etc/alloy/token`, 0640 `root:alloy`, read with
`local.file` and `is_secret = true`; it is never in the rendered config.

What it collects:

| What                         | How                                                                    | Rule   |
| ---------------------------- | ---------------------------------------------------------------------- | ------ |
| Host metrics                 | `prometheus.exporter.unix`, without veth, overlay, nsfs, tmpfs and read-only mounts | O1, H7 |
| Per-container metrics        | `prometheus.exporter.cadvisor` where Docker is present, container id labels dropped, only the series the dashboards use | O1 |
| The journal                  | `loki.source.journal`                                                   | O2, H7 |
| Every container's logs       | `loki.source.docker` with `discovery.docker`, where Docker is present   | O2, H7 |
| Apps' own `/metrics`         | `prometheus.scrape` of `monitoring_agent_scrape_targets`, on loopback   | O6, O9 |
| Host state, backups, others  | The node exporter's textfile collector over `/var/lib/monitoring/textfile` | H9, B4 |
| Network traffic              | Host metrics; the anomaly is a rule at the center                       | O5     |

**Labels.** Every series and log stream carries `host` and the labels in `monitoring_labels` (for example
`environment`, `project`). Log streams add only `unit` for the journal and `compose_project`, `compose_service` for
containers. Anything per request, such as a client IP in Caddy's access logs (O7), stays a field in the log line,
never a stream label.

**The textfile contract.** Any role or script on the host reports by writing `*.prom` files into the textfile
directory, atomically (a temporary file, then a rename). The role documents and alerts on these names:

| Metric                                         | Written by                     | Alerts when                          |
| ---------------------------------------------- | ------------------------------ | ------------------------------------ |
| `host_reboot_required`                         | this role's timer              | 1 for longer than 7 days             |
| `host_packages_held{package}`                  | this role's timer              | held for longer than 7 days          |
| `host_upgrades_pending{package}`               | this role's timer              | a watched package (default: `docker-ce`, `containerd.io`, `linux-image-*`) has an upgrade waiting longer than 7 days |
| `host_services_outdated{service}`              | this role's timer (needrestart) | for longer than 7 days               |
| `backup_last_run_timestamp_seconds{backup}`       | a backup job                   | older than `monitoring_backup_max_age` |
| `backup_last_success_timestamp_seconds{backup}`   | a backup job                   | older than `monitoring_backup_max_age` |
| `backup_last_run_success{backup}`                 | a backup job                   | 0                                    |

A systemd timer in the role writes the `host_*` files every 15 minutes (H9). `host_upgrades_pending` covers what
`apt-mark showhold` does not: packages that unattended-upgrades leaves out. The backup names are the interface a
later backup role implements (B4); this role only alerts on them.

**Heartbeats (O8: a log line from every input).** A quiet host may log nothing for an hour, so silence proves
nothing. The role's timer writes a heartbeat line to the journal every minute (`logger -t monitoring-heartbeat`), and
where Docker is present a tiny pinned container (`monitoring-heartbeat`, busybox, 8 MB limit) prints one to its log
every minute. The center alerts on a missing heartbeat per host and input, not on silence.

**When the center is down.** Alloy's remote-write WAL keeps metrics on disk for hours and sends them when the center
returns. Logs are buffered in memory only, but the journal and Docker sources resume from their saved positions, so
a gap is recovered as far back as the journal and Docker's capped logs reach. The README states both limits.

## Center

One Docker Compose project, built the way the Pangolin role is, with the differences the images need:

| Service         | Image (pinned)                         | Runs as | Does                                                                          | Rule |
| --------------- | -------------------------------------- | ------- | ----------------------------------------------------------------------------- | ---- |
| VictoriaMetrics | `victoriametrics/victoria-metrics`     | 65534   | Stores metrics, `monitoring_metrics_retention` (13 months). Scrapes the center's own services. | O1 |
| VictoriaLogs    | `victoriametrics/victoria-logs`        | 65534   | Stores logs, 90 days and a disk cap. Takes Alloy's Loki-protocol pushes.       | O2, O11 |
| vmauth          | `victoriametrics/vmauth`               | 65534   | The only ingest port. One bearer token per host; forces that host's `host` label on its metrics and logs. | O1, O2 |
| vmalert         | `victoriametrics/vmalert`              | 65534   | Evaluates every rule, metric (MetricsQL) and log (LogsQL, `type: vlogs`) alike. | O4, O5, O8 |
| Alertmanager    | `prom/alertmanager`                    | nobody  | Routes, groups and inhibits. Email by default, webhooks for the rest.         | O3, O4 |
| Gatus           | `ghcr.io/twin/gatus`                   | 65534   | Uptime checks from the center, certificate and domain expiry. Its `/metrics` is scraped, so its alerts take the one path. | O3, O10 |
| Grafana         | `grafana/grafana`                      | 472     | Provisioned data sources (with the VictoriaLogs plugin at a pinned version) and dashboards. | O1, O6 |

Every service drops all capabilities and gets `no-new-privileges`, a memory limit and capped logs. Root filesystems
are read-only where the image allows it, with a tmpfs `/tmp`. State lives in directories the role creates under
`monitoring_center_dir/data`, owned by each service's uid, not in named volumes (which Docker creates root-owned).
Every service has a health check, except Gatus, whose image is built from scratch: the role waits for its `/health`
from Ansible instead.

**Secrets** are files under `monitoring_center_dir/secrets`, mounted through Compose `secrets`, written with
`diff: false` and `no_log`, mode 0440, owned by root and the group of the service that reads it (bind-mounted secrets
keep host ownership, and these services are not root). vmauth reads the tokens, Alertmanager the SMTP password
(`smtp_auth_password_file`), Grafana the admin password (`GF_SECURITY_ADMIN_PASSWORD__FILE`). Grafana applies that
password only when its database is created, so when the variable changes the role runs
`grafana cli admin reset-admin-password` itself.

**Applying changes.** Each service carries a `config_hash` label, the checksum of its rendered files, so Compose
recreates exactly the services whose configuration changed, and a first run restarts nothing it just created.
Dashboards and rule files have fixed uids and names; ones no longer configured are removed, the way the Pangolin role
removes unused secrets.

**Published ports.** Two, on `monitoring_center_bind_address`, which defaults to `127.0.0.1`: Docker publishes past a
host firewall, so a default of every address would make Grafana and the ingest port public on any host with a public
address.

- the ingest port (vmauth, 8427), which agents push to;
- Grafana (3000).

The role refuses a non-loopback bind address without TLS unless `monitoring_center_allow_plain_http: true` is set,
for a homelab LAN. The other services are reached through Grafana; `monitoring_center_publish_internal: true`
publishes their UIs on loopback for debugging.

**Reaching the center.** Documented as recipes, none of them built into the role:

1. **Tailscale serve** (the company's way, and the easiest homelab way): the center stays on loopback, and
   `tailscale serve` exposes the two ports on the tailnet with its certificate. Who may reach them is the tailnet's
   access policy, outside this role (H7's "VPN rule").
2. **TLS on vmauth and Grafana** from certificate files (`monitoring_center_tls_cert`, `_key`); agents trust a private
   CA with `monitoring_center_ca_cert`.
3. **Behind the user's own proxy** (Pangolin, Caddy).

**Tokens and spoofing.** One token per host, from that host's `monitoring_agent_token`, so a compromised host's token
is revoked alone. vmauth gives each token its own backends with the host forced: metrics through
`/api/v1/write?extra_label=host=<label>`, logs through VictoriaLogs' `extra_fields=host=<label>`. A host cannot
write series or logs as another host, or hide another host's outage. (VictoriaLogs' forced field is checked in
milestone 2 before it is relied on.)

**Self-monitoring.** VictoriaMetrics scrapes vmauth, VictoriaLogs, vmalert, Alertmanager, Gatus and itself, and
the center's host runs an agent like any other host. Meta-alerts fire when rule evaluation fails, a notification
fails to send, or the ingest rate drops to zero.

**Disk.** VictoriaMetrics gets `-storage.minFreeDiskSpaceBytes` and VictoriaLogs
`-retention.maxDiskSpaceUsageBytes`, so a full disk degrades to dropped samples, not a crashed center. DiskFull on the
center's own host warns first.

## Alerts

Shipped as rule files, on for every host the moment it reports.

**Absence is rendered per host.** A host that stops pushing leaves no series to fire on, so the role writes one rule
per expected host: `absent_over_time(up{host="<label>"}[5m])` for metrics, and the same for each heartbeat input.
"Expected hosts" are the inventory's agents (see Shape): a new server is alerted on from its first apply, a removed
one stops alerting.

| Alert                       | Condition (defaults are variables)                                              |
| --------------------------- | ------------------------------------------------------------------------------- |
| HostDown                    | no metrics from an expected host for 5 minutes                                  |
| HeartbeatMissing{input}     | no heartbeat line from a host's journal or Docker input for 5 minutes (O8)       |
| DiskFull                    | over 80 % used; or over 50 % and predicted full within 24 hours, for 1 hour     |
| CpuHigh                     | over 90 % for 30 minutes                                                        |
| MemoryHigh                  | over 90 % for 30 minutes                                                        |
| NetworkAnomaly              | outbound traffic over 3× the highest of the same hour on the past 7 days, above a floor, for 15 minutes; physical interfaces only. Silent until 7 days of history exist (O5) |
| ClockSkew                   | time not synchronised, or offset over 50 ms                                     |
| SystemdUnitFailed           | a failed unit for 5 minutes                                                     |
| OomKill                     | an OOM kill in the last 5 minutes                                               |
| ContainerRestarting         | a container restarted more than 3 times in 15 minutes                           |
| AgentSendFailing            | Alloy failing to send, or its WAL growing, for 15 minutes                       |
| RebootPending, HeldPackage, UpgradePending, OutdatedService | the textfile metrics (H9)             |
| BackupFailed, BackupMissed  | the backup textfile metrics (O4, B4)                                            |
| EndpointDown                | a Gatus check failing for 2 minutes (O3)                                        |
| CertificateExpiring         | under 14 days (O10)                                                             |
| DomainExpiring              | under 30 days (O10)                                                             |
| RuleEvaluationFailing, NotificationFailing, IngestStopped | the center's own health                 |
| Watchdog                    | always firing; sent to the dead-man URL every minute (O8)                       |

**Inhibition.** HostDown mutes that host's other alerts, so a dead host is one alert, not five.

Users add rules with `monitoring_center_rules` (files), and turn off or retune a default with
`monitoring_center_alert_overrides` (per alert: `enabled`, `for`, thresholds).

**Notifications.** Alertmanager sends email (`monitoring_alert_email_to`, `monitoring_smtp_*`) and webhooks
(`monitoring_alert_webhooks`). Alertmanager has no ntfy receiver; ntfy is a webhook to ntfy's Alertmanager template,
shown as a recipe. Gatus's own alerting stays off, so every alert takes one path and is grouped and inhibited the same
way.

**The monitoring is monitored (O8).** The always-firing Watchdog goes to `monitoring_center_deadman_url`
(healthchecks.io, Better Stack, anything that alerts when pings stop) with `repeat_interval: 1m`; the outside check's
period is set a few minutes longer. If the center dies, vmalert stalls or Alertmanager cannot send, the pings stop.
The role warns when the URL is empty. The outcome half of O8 is HostDown and HeartbeatMissing, evaluated by vmalert,
not by the log store.

## Uptime

`monitoring_uptime_checks` lists Gatus endpoints (HTTP, TCP, DNS, ICMP). The center's Grafana and ingest port are
always checked, so the list is never empty. Certificate expiry is a condition on HTTPS checks.

Domain expiry has its own list, `monitoring_domains` (apex domains, checked every 6 hours), because it goes through
RDAP or WHOIS, refuses intervals under 5 minutes, and means nothing for a name under `ts.net`.

O3 asks for a check on every configured service. The role cannot know a fleet's services, so it makes the list easy
to derive: a company inventory builds `monitoring_uptime_checks` from its stacks, which the README shows.

## Dashboards (O6)

Written for this role, not copied from grafana.com, so their license and queries match the labels the agent sends:

- Overview: every host in one table (up, CPU, memory, disk, network, firing alerts), grouped by `project`.
- Host: one host in detail, with its containers and its logs.
- Uptime: Gatus checks, certificate and domain expiry.
- Center: the stack's own health.

A project adds its own with `monitoring_center_dashboards` (JSON files from the playbook), each in a folder of its
own; its `/metrics` arrive through the agent's scrape targets.

## Variables

Options required only when a part is on are `required: false` in `argument_specs.yml`, with "required when …" in
their description and `no_log` where secret. `tasks/agent.yml` and `tasks/center.yml` each begin with an assert, as
the Pangolin role does: URL scheme, token length, the admin password, SMTP settings when email is on, unique host
labels across the fleet, and the bind address rule.

| Variable                              | Default                         |
| ------------------------------------- | ------------------------------- |
| `monitoring_agent`                    | `false`                         |
| `monitoring_center`                   | `false`                         |
| `monitoring_center_url`               | required with the agent         |
| `monitoring_agent_token`              | required with the agent (in Vault, at least 32 characters) |
| `monitoring_center_ca_cert`           | `""`                            |
| `monitoring_host_label`               | `{{ inventory_hostname }}`      |
| `monitoring_labels`                   | `{}`                            |
| `monitoring_agent_scrape_targets`     | `[]` (`{name, url}`)            |
| `monitoring_agent_docker`             | detected                        |
| `monitoring_agent_heartbeat`          | `true`                          |
| `monitoring_agent_watched_packages`   | `docker-ce`, `containerd.io`, `linux-image-*` |
| `monitoring_agent_memory_max`         | `512M`                          |
| `monitoring_alloy_version`            | pinned                          |
| `monitoring_center_dir`               | `/srv/monitoring`               |
| `monitoring_center_project_name`      | `monitoring`                    |
| `monitoring_center_bind_address`      | `127.0.0.1`                     |
| `monitoring_center_allow_plain_http`  | `false`                         |
| `monitoring_center_tls_cert`, `_key`  | `""`                            |
| `monitoring_center_agents_group`      | `all`                           |
| `monitoring_metrics_retention`        | `13M`                           |
| `monitoring_logs_retention`           | `90d`                           |
| `monitoring_logs_max_disk`            | `20GiB`                         |
| `monitoring_grafana_admin_password`   | required with the center        |
| `monitoring_alert_email_to`, `monitoring_smtp_*` | email, off when empty |
| `monitoring_alert_webhooks`           | `[]`                            |
| `monitoring_center_deadman_url`       | `""` (warns when empty)         |
| `monitoring_uptime_checks`            | `[]`                            |
| `monitoring_domains`                  | `[]`                            |
| `monitoring_backup_max_age`           | `26h`                           |
| `monitoring_center_evaluation_interval` | `1m`                          |
| `monitoring_center_alert_overrides`   | `{}`                            |
| image pins for each center service    | current releases                |

Test-speed settings (evaluation interval, each alert's `for`, Alertmanager's `group_wait`, Gatus's interval, Alloy's
scrape interval) are variables, so Molecule can make alerts fire in seconds.

## Testing

Molecule, like the Pangolin role: the CI runner is both the center and an agent, on `ubuntu-24.04`, a platform the
role lists. Converge sets a 10-second evaluation interval, `for: 0s` and a 1-second `group_wait`, and verify polls with
retries. Verify proves outcomes, not that containers run:

1. The runner's host metrics are queryable with its `host` label.
2. A journal line written by `logger` during verify is found in VictoriaLogs.
3. A container's log line is found in VictoriaLogs.
4. A local `/metrics` target's series arrive.
5. A textfile metric written by verify arrives; a backup metric with an old timestamp makes BackupMissed fire.
6. Watchdog fires, and Alertmanager delivers it to a stub webhook receiver in the scenario (delivery, not just firing).
7. A Gatus check against a closed port makes EndpointDown fire.
8. Grafana's data sources report healthy, and the dashboards are provisioned.
9. A wrong token is refused by vmauth, and a token cannot write another host's `host` label.
10. A second converge changes nothing.

A second scenario, `agent-only`, sets `monitoring_agent_docker: false` and points the agent at a stub ingest endpoint
(a small Python server) that asserts it received metric and log pushes carrying the bearer token.

Expected time on one runner: 8 to 12 minutes, most of it pulling images.

## Milestones

1. **Done.** Scaffold: tooling, CI, release workflow, argument specs, defaults, the asserts, empty scenarios, this plan.
2. **Done.** Center storage and ingest: VictoriaMetrics, VictoriaLogs, vmauth with forced labels, Grafana with data sources.
3. **Done.** Agent: Alloy install and rights, host metrics, journal, container logs, scrape targets, textfile collector, the
   H9 timer, heartbeats.
4. **Done.** Alerting: vmalert, Alertmanager, the default rules, per-host absence, inhibition, Watchdog to the dead-man URL.
5. **Done.** Uptime: Gatus, its alerts, certificate and domain expiry.
6. **Done.** Dashboards.
7. **README done; release waiting.** README with recipes (homelab over Tailscale serve, a company with per-project labels, TLS, ntfy), CHANGELOG,
   1.0.0.

## Established while building

Tried against the pinned images before relying on them:

- vmauth appends the request path to `url_prefix`, so a forced label is a bare backend with a query string
  (`http://victoriametrics:8428/?extra_label=host=<label>`). Metric labels in the body, a client's own `extra_label`,
  and log fields in the stream, in `extra_fields` or in a `VL-Extra-Fields` header all end up as the token's host.
- A token reaches only the push paths; queries through the ingest port are refused. With `-httpInternalListenAddr`,
  vmauth's `/metrics` and `/debug/pprof` are not on the public port either.
- VictoriaLogs' image has no shell, so it has no health check of its own; the role checks `/health` from the
  victoriametrics container.
- A textfile metric's label named `job` collides with the scrape's own and becomes `exported_job`, so the backup
  metrics name their job `backup`. Alloy names its exporters' jobs `integrations/*` whatever `job_name` says, so the
  agent relabels them to `node`, `cadvisor` and `alloy`.
- A numeric `user` without a group runs with group 0, so each service runs as `uid:gid` to read its group-owned
  secrets.
- vmalert takes one datasource URL, so log rules run in a second vmalert (`vmalert-logs`) that only records each
  host's heartbeat counts into VictoriaMetrics; every alert is evaluated by the first.
- vmalert's own remote writes count as `promremotewrite` ingest, so IngestStopped counts vmauth's requests instead.
- Grafana's apt repository lags GitHub's releases: Alloy 1.23.0 was released but only 1.22.1 was installable.
- Ubuntu 24.04's Python 3.12 is too old for ansible-core 2.22 on the controller; `bin/setup` gets 3.13 from uv.
- vmauth's `-tls` covers its internal port too, so with TLS its health check, the center's scrape of it and Gatus'
  check use https.
- Alloy's packaged unit reloads with `env kill`, which minimal Debian lacks (no procps); the role reloads through
  Alloy's `/-/reload`, which also refuses a config Alloy cannot load.
- `extra_fields` keeps `host` out of the log stream: the field is set, but streams of different hosts with the same
  other labels share one stream. Queries by host work; compression is somewhat worse.
- Logs are retried for minutes, not hours: Alloy's journal and Docker positions advance on read, so a longer outage
  of the center loses the logs written during it.
- Grafana 13 runs read-only as 472 with the VictoriaLogs plugin installed at start (`GF_PLUGINS_PREINSTALL_SYNC`),
  which needs grafana.com reachable on the first start.

## Out of scope

- Traces, high availability, multi-tenancy, Kubernetes.
- Backups themselves: only the textfile contract and its alerts. Backing up the center's own data (Grafana's
  database, Alertmanager's silences) is noted in the README.
- Drift detection (E1, E2): a scheduled `--check` belongs in CI, not in this role.
- Firewall flow logs (O7): the agent ships the journal; logging dropped packets to it is the firewall's job.
- Journal and Docker log retention on each host (O11): the baseline's settings; the README says what to set.
- The VPN's access policy that lets hosts reach the center (H7).
- A public reverse proxy.

## Decisions from the reviews

| Question or finding                         | Decision                                                                   |
| ------------------------------------------- | -------------------------------------------------------------------------- |
| Loki or VictoriaLogs                        | VictoriaLogs. One rule engine (vmalert), so log silence is not judged by the log store; a forced host field per token; a disk cap; less memory. |
| Expected hosts and tokens from the play     | From the inventory through `hostvars`, so `--limit` cannot drop hosts.     |
| Absence of a host or its logs               | One rendered rule per host and input, against heartbeats, not silence.     |
| Bind address                                | Loopback by default; Tailscale serve, TLS or a proxy to reach it.          |
| Host label spoofing                         | Forced per token in vmauth.                                                |
| Alloy as root                               | The `alloy` user, in `docker` only where Docker is present.               |
| Alloy pinned by a hold                      | An apt preference, so the role's HeldPackage alert stays quiet.            |
| Secrets unreadable by non-root containers   | 0440, group of the reading service.                                        |
| Handlers versus recreates                   | A `config_hash` label per service.                                         |
| Grafana admin password set only once        | The role resets it when the variable changes.                              |
| Services without a shell for health checks  | Gatus waited on from Ansible.                                              |
| ntfy                                        | A webhook recipe; Alertmanager has no ntfy receiver.                       |
| NetworkAnomaly firing on weekly jobs        | Against the week's highest, outbound, physical interfaces, a floor, 15 minutes. |
| Missing alerts                              | Clock skew, failed units, OOM kills, restart loops, the agent failing to send, the center's own health. |
| One role or two                             | One.                                                                       |
| CI platform                                 | `ubuntu-24.04`, which the role lists.                                      |
| Tokens per host in Vault                    | Derived: `sha256("monitoring:" + monitoring_token_secret + ":" + label)` on the controller, the same on both sides; a host's own `monitoring_agent_token` overrides it, to replace one. |
| A lite center                               | Two switches, not a mode: `monitoring_logs` (both sides, checked to agree) and `monitoring_uptime`. Without both, five containers. |
