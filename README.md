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
- **Alerts in Grafana**: under Alerting, the firing alerts, silences made and lifted there, and vmalert's rules with
  their state. Each link of an alert's mail leads to Grafana: its View in Grafana button to the alert groups with
  Alertmanager selected, each alert's Source, also in a webhook's message, to Explore with its query from an hour
  before it became active.
- **The monitoring is monitored**: a Watchdog pings a dead-man URL every minute, and each host writes a heartbeat to
  its journal and its Docker logs, so a quiet host is told apart from one whose logs stopped arriving.
- **Sign-in through your identity provider**, optionally: people sign in to Grafana with an OpenID Connect issuer,
  only the emails you list get in, each with the role of its list, and someone taken off the lists or moved to
  another is signed out at the next run. The local admin stays as the way in while the issuer is down. See [Signing in through an
  issuer](#signing-in-through-an-issuer).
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
- On an agent that runs Docker: the Compose plugin too, for the heartbeat container, which compose_app deploys like
  the center.
- A network path from the agents to the center's ingest port (see [Reaching the center](#reaching-the-center)).

## Install

```yaml
# requirements.yml
roles:
  - name: zapotocnylubos.monitoring
    src: git+https://github.com/zapotocnylubos/ansible-role-monitoring.git
    version: v1.8.0
  # The center and the Docker heartbeat are deployed with it.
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
- **A proxy in another Compose stack**: it joins the center's network, `monitoring`, and reaches
  `monitoring-vmauth-1:8427` and `monitoring-grafana-1:3000`. Set `monitoring_center_ingest_port` and
  `monitoring_center_grafana_port` empty and nothing is published; an empty Grafana port needs
  `monitoring_center_external_url`.

When people open Grafana at another address than the bind address, set it so alerts link to it:

```yaml
monitoring_center_external_url: https://monitor.example.com
```

## Options

Every variable, in [`defaults/main.yml`](defaults/main.yml) with a comment and in
[`meta/argument_specs.yml`](meta/argument_specs.yml). Pinned versions are in `defaults/main.yml`, where Renovate updates
them.

### Which parts run, and what is shared

| Variable                  | Default        | What it does                                                                        |
| ------------------------- | -------------- | ----------------------------------------------------------------------------------- |
| `monitoring_agent`        | `false`        | Run the agent on this host. In inventory.                                           |
| `monitoring_center`       | `false`        | Run the center on this host. In inventory.                                          |
| `monitoring_agent_remove` | `false`        | Remove everything the agent installed, with `monitoring_agent: false`.              |
| `monitoring_host_label`   | inventory name | The `host` label of this host's data. Unique across the fleet.                      |
| `monitoring_labels`       | `{}`           | Extra labels on all of a host's data, such as `project`.                            |
| `monitoring_token_secret` | required       | The fleet's secret, 32+ characters, from which hosts' tokens are derived. In Vault. |
| `monitoring_logs`         | `true`         | Collect logs, on the center and the agents. In `group_vars/all`.                    |
| `monitoring_uptime`       | `true`         | Run Gatus for uptime checks and certificate and domain expiry.                      |

### Agent

| Variable                            | Default                           | What it does                                                                  |
| ----------------------------------- | --------------------------------- | ----------------------------------------------------------------------------- |
| `monitoring_center_url`             | required                          | Where agents push to: the center's ingest port.                               |
| `monitoring_agent_token`            | `""`                              | One host's own token, 32+ characters, instead of the derived one. In Vault.   |
| `monitoring_center_ca_cert`         | `""`                              | A PEM CA the agent trusts for the center's TLS. Empty: the system's.          |
| `monitoring_alloy_version`          | pinned                            | Grafana Alloy's package version.                                              |
| `monitoring_agent_scrape_targets`   | `[]`                              | Your apps' local `/metrics` endpoints, as `{name, url}`.                      |
| `monitoring_agent_scrape_interval`  | `30s`                             | How often the agent scrapes; 10s or longer.                                   |
| `monitoring_agent_docker`           | `""`                              | Collect container metrics and logs. Empty: when the Docker socket exists.     |
| `monitoring_agent_heartbeat`        | `true`                            | A heartbeat line to the journal and Docker logs every minute (with logs).     |
| `monitoring_agent_heartbeat_image`  | pinned                            | The Docker heartbeat's image.                                                 |
| `monitoring_agent_watched_packages` | Docker, containerd, runc, kernels | Packages left out of unattended upgrades whose waiting upgrades are reported. |
| `monitoring_agent_memory_max`       | `512M`                            | The agent's systemd `MemoryMax`.                                              |

### Center

| Variable                                     | Default             | What it does                                                                      |
| -------------------------------------------- | ------------------- | --------------------------------------------------------------------------------- |
| `monitoring_center_dir`                      | `/srv/monitoring`   | Where the center's stack lives.                                                   |
| `monitoring_center_project_name`             | `monitoring`        | Its Compose project name, and its network's.                                      |
| `monitoring_center_agents_group`             | `all`               | The inventory group whose hosts with the agent are the fleet.                     |
| `monitoring_center_bind_address`             | `127.0.0.1`         | Where the center publishes Grafana and the ingest port.                           |
| `monitoring_center_ingest_port`              | `8427`              | The ingest port agents push to; empty publishes none.                             |
| `monitoring_center_grafana_port`             | `3000`              | Grafana's port; empty publishes none, and needs `monitoring_center_external_url`. |
| `monitoring_center_allow_plain_http`         | `false`             | Allow a non-loopback bind address without TLS.                                    |
| `monitoring_center_tls_cert`                 | `""`                | A PEM certificate for vmauth and Grafana. Empty: plain HTTP.                      |
| `monitoring_center_tls_key`                  | `""`                | Its PEM private key. In Vault.                                                    |
| `monitoring_center_external_url`             | bind address        | Where people open Grafana; an alert links to its Explore.                         |
| `monitoring_center_publish_internal`         | `false`             | Publish the internal services on loopback, for debugging.                         |
| `monitoring_grafana_admin_password`          | required            | Grafana's admin password, 12+ characters. In Vault.                               |
| `monitoring_grafana_oidc`                    | `{}`                | Sign-in through an OpenID Connect issuer, and who may in; see below.              |
| `monitoring_grafana_environment`             | `{}`                | Extra `GF_*` settings for Grafana.                                                |
| `monitoring_metrics_retention`               | `13M`               | How long metrics are kept.                                                        |
| `monitoring_metrics_min_free_disk`           | `1GiB`              | VictoriaMetrics stops taking samples below this much free disk.                   |
| `monitoring_logs_retention`                  | `90d`               | How long logs are kept.                                                           |
| `monitoring_logs_max_disk`                   | `20GiB`             | The most disk logs may use.                                                       |
| `monitoring_alert_email_to`                  | `""`                | Where alert emails go. Empty: no email.                                           |
| `monitoring_smtp_host`                       | required with email | The SMTP server.                                                                  |
| `monitoring_smtp_port`                       | `587`               | The SMTP port.                                                                    |
| `monitoring_smtp_from`                       | required with email | The sender address.                                                               |
| `monitoring_smtp_username`                   | `""`                | The SMTP user.                                                                    |
| `monitoring_smtp_password`                   | `""`                | The SMTP password. In Vault.                                                      |
| `monitoring_smtp_hello`                      | sender's domain     | The name the center greets the mail server with.                                  |
| `monitoring_smtp_require_tls`                | `true`              | False never uses STARTTLS: in the clear but on 465, and with no username.         |
| `monitoring_alert_webhooks`                  | `[]`                | Webhook receivers, as `{name, url}` with an optional `token` and `send_resolved`. |
| `monitoring_center_deadman_url`              | `""`                | A dead-man check the Watchdog pings every minute.                                 |
| `monitoring_uptime_checks`                   | `[]`                | Gatus endpoints to check from the center.                                         |
| `monitoring_uptime_interval`                 | `1m`                | How often each uptime check runs.                                                 |
| `monitoring_domains`                         | `[]`                | Domains whose registration expiry is watched.                                     |
| `monitoring_backup_max_age`                  | `26h`               | How old the last backup may be before BackupMissed.                               |
| `monitoring_center_absence_window`           | `5m`                | How long a host may be silent before HostDown or HeartbeatMissing.                |
| `monitoring_center_evaluation_interval`      | `1m`                | How often the rules are evaluated.                                                |
| `monitoring_center_alert_overrides`          | `{}`                | Turn off or retune a default alert: `enabled`, `for`, `threshold`.                |
| `monitoring_center_rules`                    | `[]`                | Your own vmalert rule files, on the controller.                                   |
| `monitoring_center_dashboards`               | `[]`                | Your own dashboards: a path, or `{path, folder}`.                                 |
| `monitoring_alertmanager_group_wait`         | `30s`               | Alertmanager's `group_wait`.                                                      |
| `monitoring_alertmanager_group_interval`     | `5m`                | Alertmanager's `group_interval`.                                                  |
| `monitoring_alertmanager_repeat_interval`    | `4h`                | Alertmanager's `repeat_interval`.                                                 |
| `monitoring_victoriametrics_image`           | pinned              | VictoriaMetrics' image.                                                           |
| `monitoring_victorialogs_image`              | pinned              | VictoriaLogs' image.                                                              |
| `monitoring_vmauth_image`                    | pinned              | vmauth's image.                                                                   |
| `monitoring_vmalert_image`                   | pinned              | vmalert's image.                                                                  |
| `monitoring_alertmanager_image`              | pinned              | Alertmanager's image.                                                             |
| `monitoring_gatus_image`                     | pinned              | Gatus' image.                                                                     |
| `monitoring_grafana_image`                   | pinned              | Grafana's image.                                                                  |
| `monitoring_victorialogs_datasource_version` | pinned              | Grafana's VictoriaLogs plugin.                                                    |
| `monitoring_victoriametrics_memory_limit`    | `1g`                | VictoriaMetrics' memory limit.                                                    |
| `monitoring_victorialogs_memory_limit`       | `1g`                | VictoriaLogs' memory limit.                                                       |
| `monitoring_vmauth_memory_limit`             | `128m`              | vmauth's memory limit.                                                            |
| `monitoring_vmalert_memory_limit`            | `256m`              | Each vmalert's memory limit.                                                      |
| `monitoring_alertmanager_memory_limit`       | `128m`              | Alertmanager's memory limit.                                                      |
| `monitoring_gatus_memory_limit`              | `64m`               | Gatus' memory limit.                                                              |
| `monitoring_grafana_memory_limit`            | `512m`              | Grafana's memory limit.                                                           |
| `monitoring_log_max_size`                    | `10m`               | The size of each container log file Docker keeps.                                 |
| `monitoring_log_max_file`                    | `3`                 | How many container log files Docker keeps.                                        |
| `monitoring_wait_timeout`                    | `300`               | Seconds to wait for every service to be healthy.                                  |

### Signing in through an issuer

With `monitoring_grafana_oidc`, Grafana's sign-in sends people to the issuer and back, signed in. Only the emails in
its lists get in, each with the role of its list; anyone else ends on Grafana's login page with its refusal. The
issuer's addresses are given each, since Grafana reads no discovery document:

```yaml
monitoring_center_external_url: https://grafana.example.com   # the address people use; the issuer sends them back to it
monitoring_grafana_oidc:
  name: Google                       # the sign-in button's label
  client_id: grafana
  client_secret: "{{ vault_grafana_oidc_secret }}"
  auth_url: https://id.example.com/auth
  token_url: https://id.example.com/token
  api_url: https://id.example.com/userinfo
  jwks_url: https://id.example.com/keys
  admin_emails:
    - ada@example.com
  editor_emails: []
  viewer_emails:
    - grace@example.com
```

The issuer sends people back to `<monitoring_center_external_url>/login/generic_oauth`, which it must allow, exactly.
With [`zapotocnylubos.identity`](https://github.com/zapotocnylubos/ansible-role-identity) as the issuer, Grafana is one
of its `identity_clients` and its secret is derived:

```yaml
# group_vars/all.yml, beside identity's variables
identity_clients:
  - id: grafana
    name: Grafana
    redirect_uris:
      - https://grafana.example.com/login/generic_oauth
```

```yaml
# the center's host
monitoring_grafana_oidc:
  client_id: grafana
  client_secret: "{{ ('client:grafana:1:' ~ identity_secret) | hash('sha256') }}"
  auth_url: "{{ identity_url }}/auth"
  token_url: "{{ identity_url }}/token"
  api_url: "{{ identity_url }}/userinfo"
  jwks_url: "{{ identity_url }}/keys"
  admin_emails: "{{ people | selectattr('roles', 'contains', 'grafana-admin') | map(attribute='email') | list }}"
```

- **Opening Grafana**, or any link to it such as an alert's, signs the person in at the issuer and lands them on that
  page. Grafana checks the ID token's signature against the issuer's keys and knows people by the issuer's subject,
  never by matching an email to an existing account, and only when the issuer has verified the email. Their role
  follows the lists at each sign-in.
- **Taking someone off the lists**, or moving them to another, signs them out on the next run of the play: their next
  sign-in is refused, or gives them the new list's role. Listed again, they simply sign in. A person suspended at the
  issuer is signed out at Grafana's next token refresh, when their token expires.
- **Signing out** lands on Grafana's login form, which does not sign the person straight back in. The issuer may still
  have its own session, so the sign-in button can take them back without a password.
- **While the issuer is down**, people already signed in stay until their token needs refreshing. Then the local
  admin is the way in: `/login?disableAutoLogin`, as `admin` with `monitoring_grafana_admin_password`.
- **One device at a time** stays refreshed with an issuer that keeps one refresh token per person and app, as Dex
  does: a second device's sign-in signs the first out at its next refresh.
- **Accounts:** the first sign-in makes a new Grafana user. A local user of the same login as a person's email blocks
  their sign-in; rename or remove it. Service account tokens a person made stay when they are taken off the lists:
  review them as the local admin, under Administration. Turning `monitoring_grafana_oidc` off leaves the users it made in Grafana, unable
  to sign in.
- Grafana's address, which it builds its links and the issuer's way back from, is set from
  `monitoring_center_external_url`, or the bind address and port; a center bound to every address needs
  `monitoring_center_external_url`. The `GF_AUTH_GENERIC_OAUTH_*` settings are the role's, refused in
  `monitoring_grafana_environment`.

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
  CertificateExpiring:
    threshold: 21d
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

It stops and purges Alloy and removes the agent's repository, timers, heartbeat and files. What other roles share
stays: reports other jobs wrote into the textfile directory, compose_app's `/etc/compose-app` and
`/var/backups/compose-app`, the `python3-yaml` and `zstd` packages, and the heartbeat's busybox image. Apply the center afterwards, or simply drop the host from the inventory, to stop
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
- **Alerts in Grafana** come from vmalert's rule files, the role's and `monitoring_center_rules`, not from rules made in
  Grafana, which would reach no one. Its list leaves out the heartbeat's recording rules. Explore and silences are
  for Editors and Admins. A mail's View in Grafana opens the alert groups with Alertmanager selected. Opened from
  Grafana's menu, its Alerting pages may show Grafana's own Alertmanager, which receives nothing: pick "Alertmanager"
  in their Alertmanager picker first, or a silence made there silences nothing. A silenced Watchdog stops the dead-man
  pings, so the outside check fires.
- **`monitoring_smtp_require_tls: false`** never uses STARTTLS, so on any port but 465 mail crosses in the clear:
  only for a relay on a network you trust. A `monitoring_smtp_username` is refused with it, since its password would
  cross in the clear too.
- **`monitoring_center_publish_internal`** publishes the internal services for debugging on fixed loopback ports:
  8428, 9428, 8880, 9093 and 8080.
- **Check mode** works on a host the agent has not run on yet, given `python3-apt`, which Ansible's apt module needs
  for it; it skips what needs Alloy installed.
- **The center is deployed by
  [`zapotocnylubos.compose_app`](https://github.com/zapotocnylubos/ansible-role-compose-app)**, like every other stack
  on the host. Its secrets are in `/etc/compose-app/monitoring/`, readable by root only. Before every change it dumps
  Grafana's settings and Alertmanager's silences to `/var/backups/compose-app/monitoring/`, keeping the newest three.
  Both stop for the dump, some 10 to 30 seconds, and those that ran start again; see [Upgrading and rolling
  back](#upgrading-and-rolling-back). A full backup is still stopping the center and copying `/srv/monitoring/data`,
  where they live. An agent's Docker heartbeat is its stack too, `monitoring-agent` in `/var/lib/monitoring/heartbeat`.

## Keeping it current

Every version is pinned in [`defaults/main.yml`](defaults/main.yml). [Renovate](https://docs.renovatebot.com/)
(`renovate.json`) proposes each update as a pull request, Alloy's from Grafana's apt repository, which lags GitHub's
releases, and CI tests it before you merge. Install the Renovate GitHub app on the repository to turn it on. The
apt key is the one thing it does not update.

## Upgrading and rolling back

An upgrade is a new `version:` in `requirements.yml`, installed and applied to the center and the agents; the
CHANGELOG says what each release does to a running host. The way back is the same with the previous version: the
images and Alloy's package it pins are installed again.

Before it changes a running center, the role dumps Grafana's settings, dashboards made in it and users included, and
Alertmanager's silences. When the new version changed that data, as a Grafana upgrade may, the way back is the dump
the upgrade's first run took. Copy it aside right away: only the newest three are kept, and every later change of the
center takes another. The dumps are root's, named by the UTC time they were taken, so the one wanted is the first named
after the upgrade's first run started:

```sh
sudo ls -l /var/backups/compose-app/monitoring/
started=20261218T120000         # when the upgrade's first run started, UTC
dump=$(sudo ls -1 /var/backups/compose-app/monitoring/ | awk -v t="$started" '$0 >= t' | head -1)
sudo cp "/var/backups/compose-app/monitoring/$dump" /root/monitoring-before-upgrade.zst
```

It is surely the upgrade's first only while a dump named before `started` is still listed. Restore it with Grafana
and Alertmanager stopped, replacing their data:

```sh
sudo docker compose --project-directory /srv/monitoring stop grafana alertmanager
sudo zstd -dc /root/monitoring-before-upgrade.zst \
  | sudo tar -C /srv/monitoring/data -x --numeric-owner --recursive-unlink
```

Then put the previous version back and apply: the center starts them on the old images, so the new Grafana never runs
on the old data. To restore the dump without a rollback, start them instead:
`sudo docker compose --project-directory /srv/monitoring start`. The metrics and logs are not in the dump; a version
that changes how they are stored says so in the CHANGELOG.

## Development

```sh
bin/setup                      # the locked tools in .venv and the pinned collections
.venv/bin/yamllint . && .venv/bin/ansible-lint
.venv/bin/molecule test --all  # needs Docker: each host is a privileged container booted with systemd
bin/dashboards                 # regenerates files/dashboards after editing it
bin/check-email-template       # compares the mail's template with the pinned Alertmanager's, as CI does
```

Each scenario runs check mode on a fresh host and on a converged one, and a second run that changes nothing. They
test:

- `default`, the center and its agent on Debian 13 with Docker: every service healthy; a token that only pushes, whose
  `host` label is forced, and a wrong one refused; the agent's host, systemd, container, app, textfile and host state
  metrics and its journal, Docker and heartbeat logs arriving; every rule loading; Watchdog, BackupFailed, BackupMissed,
  InteractiveLogin, EndpointDown and a project's rule firing, and HostDown not; delivery to a webhook and the dead-man
  URL; an alert's link opening Grafana's Explore with its expression, whose query brings data back through Grafana; an
  alert's mail, taken by a mail server in the clear, every link of which Grafana answers, each one its alert groups with
  Alertmanager selected or Explore, whose query shows the failed backup; the rules listed in Grafana; the uptime checks;
  every dashboard query; a project's dashboard in its folder; the data sources, Alertmanager's too; past the absence
  window, the Watchdog pinging the dead-man URL every minute, every journal heartbeat labelled with its unit, sixty more
  in a row too, and both heartbeats arriving without HeartbeatMissing, DockerHeartbeatMissing or HostDown, then the
  journal's heartbeat stopped firing HeartbeatMissing alone, and resolving it when it runs again; a dump of Grafana's
  and Alertmanager's data before a change, every service running after it, the README's rollback restoring a Grafana
  setting and a silence from it, its dump leaving the stopped Grafana stopped until the apply starts it; a failed dump
  starting again the services that ran; and a rotated token, admin password and dead-man URL reaching vmauth, Grafana
  and Alertmanager.
- `center-lite`, without logs and uptime checks: five healthy services; a token derived from the secret; no log
  route, heartbeat or uptime dashboard, and only the VictoriaMetrics and Alertmanager data sources; the mail
  greeting and STARTTLS required; a mail login without STARTTLS refused; empty ports publishing nothing, and an empty
  Grafana port without `monitoring_center_external_url` refused.
- `center-sso`, with a test issuer: an alert's Explore link, signed out, signing in and landing on that query as Admin;
  a Viewer; a person in no list ending on the login page, refused, without a loop; staying signed in past several
  token lifetimes; a second device's sign-in signing the first out at its refresh; a person the issuer refuses
  signed out at their refresh, with the issuer still answering; sign-out landing on the login form; a person dropped
  from the lists signed out by the next run, with no session left, and refused, and let in again when listed again;
  an admin moved to the viewers signed out and a Viewer at the next sign-in; the local admin at the login form, not
  redirected, with the issuer stopped; the client secret as a file, not in Grafana's environment; and refusals of a
  missing address, an email in capitals or in two lists, no emails, an address without a scheme, a list given as one
  string, a generic OAuth setting in `monitoring_grafana_environment` and a center on every address without
  `monitoring_center_external_url`.
- `center-tls`: Grafana and the ingest port over HTTPS from outside the host; a push stored under its agent's label;
  vmauth scraped over TLS; Gatus reporting the certificate's expiry of both HTTPS checks, and CertificateExpiring firing
  for both with its threshold retuned above the certificate's lifetime; Alertmanager at `/` under an external URL with a
  path, and an alert's link keeping that path without its trailing slash; HostDown for a silent host; and a new
  certificate reaching both services.
- `agent-only`, on Ubuntu 24.04 with Docker and on Debian 12 and 13 without: pushes with the host's token; every journal
  heartbeat labelled with its unit, sixty in a row too; the host state report, its timer active with its next run set
  and its last run passed; Alloy in the docker group only with Docker; the Docker heartbeat healthy, taking over the one
  of before 1.5, its last health checks all passing within its memory limit; turning Docker off removing it and its
  files, and a second run changing nothing; and removing the agent removing its package, user, units and files, and a
  second removal changing nothing.

## License

MIT
