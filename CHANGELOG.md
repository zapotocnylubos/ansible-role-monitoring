# Changelog

## 1.12.0 (2026-12-28)

- Container metrics arrive again from hosts where Docker keeps its images in containerd, the default since Docker 29:
  there, the agent was refused by containerd and reported the machine's totals alone, so Container CPU and Container
  memory stayed empty and ContainerRestarting never fired. A systemd socket, `monitoring-containerd.socket`, now passes
  its connections on to containerd, whose settings do not change.
- The Host dashboard has a table of the host's containers, with their CPU, memory, share of their memory limit, uptime
  and restarts, and their network traffic; without container data, its panels say so.
- ContainerMetricsMissing fires when a host's Docker heartbeat arrives, but no container's metrics. On a host whose
  Docker still uses the older `overlay2` store it fires until that is changed: see the README's Good to know.
- A container's disk usage is no longer asked for: the agent may not read it.
- On upgrade, the agent restarts on every host with Docker, and ContainerRestarting fires for a container that has
  been restarting unseen. A center dumps Grafana's and Alertmanager's data, stopping both for some 10 to 30 seconds,
  and recreates the services whose settings changed.
- On the way back to an earlier version, which does not know the socket, remove it on each host with Docker:
  `sudo systemctl disable --now monitoring-containerd.socket && sudo rm /etc/systemd/system/monitoring-containerd.*`

## 1.11.1 (2026-12-28)

- A host that goes down sends one alert, HostDown, and no longer HeartbeatMissing and DockerHeartbeatMissing with it,
  when it goes or when it is back. These two now fire only while the host still sends metrics, after some 10 minutes
  without its logs instead of 5.
- On upgrade, a center dumps Grafana's and Alertmanager's data, stopping both for some 10 to 30 seconds, and recreates
  vmalert. Agents do not change.

## 1.11.0 (2026-12-28)

- `monitoring_alert_routes` sends the alerts its matchers match, such as those of one group of uptime checks, to an email
  and webhooks of their own instead of the others.
- Alerts of uptime checks are notified per `group`, which their subject names: two groups down at once are two mails.
- On upgrade, a center dumps Grafana's and Alertmanager's data, stopping both for some 10 to 30 seconds, and recreates
  Alertmanager; an uptime alert firing then is notified again. Agents do not change.

## 1.10.0 (2026-12-26)

- `monitoring_agent_otlp: true` makes a host's agent receive the metrics local programs push over OTLP, at
  `http://127.0.0.1:4318`, for tools too short-lived to scrape. Attributes that name a person are dropped.
- On upgrade nothing changes until it is set.

## 1.9.2 (2026-12-26)

- A host with a dash or a dot in its label, such as `web-1`, no longer stops every metric alert: vmalert refused the
  rule `DockerHeartbeatMissing`, which names the fleet's hosts, and did not start.
- On upgrade, a center with such a host gets its rules back; on any other nothing changes.

## 1.9.1 (2026-12-26)

- Grafana 13.3.4, which fixes seven CVEs; VictoriaMetrics, vmauth and vmalert 1.159.0, built with a Go release that
  fixes vulnerabilities; and VictoriaLogs 1.57.0, which refuses requests that change its state from another site's page.
- On upgrade, a center dumps Grafana's and Alertmanager's data, stopping both for some 10 to 30 seconds, and recreates
  the services with a new image, for seconds; agents send again what was refused meanwhile. Agents do not change.

## 1.9.0 (2026-12-23)

Fewer options: 28 are gone, most of them never worth changing. An inventory that sets one is refused before anything
changes, with its name; take it out. What it did is fixed at its former default, or done another way:

- **TLS:** `monitoring_center_tls_cert`, `monitoring_center_tls_key`. The center speaks plain HTTP: a proxy in front
  serves HTTPS, as the README's HTTPS recipe shows, with your certificate or its own. In the same change:
  - set `monitoring_center_bind_address` back to `127.0.0.1` and take out `monitoring_center_allow_plain_http`, or
    Grafana's sign-in and the agents' tokens cross in the clear;
  - point `monitoring_center_url` and `monitoring_center_external_url` at the proxy, and with `monitoring_grafana_oidc`
    allow the new address at the issuer;
  - take out `monitoring_center_ca_cert`, unless that CA signs the proxy's certificate too: agents trust it alone;
  - add uptime checks of the proxy's names, as in the recipe: the center no longer sees its own certificate expire.

  Agents cannot push until their URL answers again: metrics wait on the agent, logs only for minutes.
- **The center's place:** `monitoring_center_dir`, `monitoring_center_project_name`. It is `/srv/monitoring`, in the
  project `monitoring`; a center found elsewhere on the host is refused. Move it before upgrading, with `/srv/monitoring`
  not there yet: `docker compose down` in its directory, after detaching a proxy that joined its network; move the
  directory to `/srv/monitoring`; take both options out; and apply the previous release. Grafana's admin password is
  then the inventory's again. A proxy joins the network `monitoring` and reaches `monitoring-grafana-1` and
  `monitoring-vmauth-1`. After another project name, delete `/etc/compose-app/<old name>`, which holds secrets, and
  `/var/backups/compose-app/<old name>`.
- **BackupMissed's age:** `monitoring_backup_max_age` is now `monitoring_center_alert_overrides: {BackupMissed:
  {threshold: 26h}}`.
- **Versions:** `monitoring_alloy_version`, `monitoring_agent_heartbeat_image`,
  `monitoring_victorialogs_datasource_version`, and `monitoring_<service>_image` for `victoriametrics`,
  `victorialogs`, `vmauth`, `vmalert`, `alertmanager`, `gatus` and `grafana`. The role pins a set tested together; the
  way back is its previous release.
- **Intervals:** `monitoring_agent_scrape_interval` (30s), `monitoring_uptime_interval` (1m; a check's own `interval`
  still counts), `monitoring_center_evaluation_interval` (1m), `monitoring_alertmanager_group_wait` (30s),
  `monitoring_alertmanager_group_interval` (5m) and `monitoring_alertmanager_repeat_interval` (4h).
- **Limits:** `monitoring_vmauth_memory_limit` (128m), `monitoring_vmalert_memory_limit` (256m),
  `monitoring_alertmanager_memory_limit` (128m), `monitoring_gatus_memory_limit` (64m), `monitoring_log_max_size`
  (10m), `monitoring_log_max_file` (3) and `monitoring_wait_timeout` (300).

On a center that set none of them, the upgrade dumps Grafana's and Alertmanager's data, stopping both for some 10 to
30 seconds, and recreates vmauth, Gatus and Alertmanager once, for seconds; agents send again what was refused
meanwhile. Agents do not change.

## 1.8.0 (2026-12-21)

- `monitoring_grafana_oidc`: Grafana signs people in through an OpenID Connect issuer, next to the local admin. Only
  the emails listed, and verified by the issuer, get in, each with the role of its list; each run signs out the
  people who signed in that way and are no longer listed, or listed in another role. Signing out lands on the login
  form.
- Nothing changes on a host without it. Turning it on recreates Grafana once and sets its root URL from
  `monitoring_center_external_url`, or the bind address and port, which its own links are built from; local users
  stay, and people signing in through the issuer are new Grafana users.

## 1.7.1 (2026-12-21)

- HeartbeatMissing no longer fires for a host whose heartbeat runs: the journal's heartbeat is written by its unit
  itself, so the journal labels every line with the unit the center counts. Sent through `logger`, which exits at
  once, about one line in fifteen to twenty was stored without its unit, and a few missed in a row fired the alert.
- The Watchdog pings the dead-man URL every minute, as the README says; it pinged every two minutes, so a dead-man
  check of a minute's period and a short grace fired while all was well.
- The dump of Grafana's and Alertmanager's data before a change of the center holds the silences of the past 15
  minutes too: Alertmanager writes them to disk only every 15 minutes and when it stops, so the dump left them out.
  On this upgrade and every later change of the center, Grafana and Alertmanager stop for the dump, some 10 to 30
  seconds, and those of them that ran start again, also when the dump fails; one stopped on purpose stays stopped.
  Meanwhile vmalert keeps evaluating and sends Alertmanager the firing alerts again once it is back; Alertmanager
  keeps its notification log, so no mail goes out twice.
- The README says how to upgrade and roll back, and how to restore Grafana's and Alertmanager's data from the dump of
  an upgrade; the tests run those commands.
- The tests watch the Watchdog's ping every minute, the heartbeats past their window and HeartbeatMissing on a stopped
  one, the certificate expiry Gatus reports and CertificateExpiring, the host state report's timer, and an alert's
  Explore query bringing data back.
- The upgrade dumps the center as above, then recreates Alertmanager once, for its new settings: for seconds it is
  away, and vmalert sends it the firing alerts again; silences are kept. On each agent it rewrites the heartbeat's
  unit and reloads systemd; nothing restarts, and the timer's next run writes the first heartbeat the new way.

## 1.7.0 (2026-12-20)

- Each link of an alert's mail leads to a Grafana page that shows what it promises: its button, now View in
  Grafana, and its footer open Grafana's alert groups with the Alertmanager data source selected; they led to
  Grafana's start page. Each alert's Source still opens Explore.
- `monitoring_smtp_require_tls`, true by default as before: false never uses STARTTLS, so on any port but 465 mail
  crosses in the clear, for a relay on a network you trust; a `monitoring_smtp_username` is refused with it.
- The upgrade recreates Alertmanager once: for seconds it is away, and vmalert sends it the firing alerts again;
  silences are kept.

## 1.6.0 (2026-12-20)

- Alerts in Grafana: a data source for Alertmanager shows the firing alerts under Alerting, where silences are made
  and lifted, and VictoriaMetrics hands rule requests on to vmalert, so Grafana lists its rules with their state.
- An alert's link, in its mail or message, opens Grafana's Explore with its query from an hour before it became
  active; it led to vmalert's own page, which Grafana does not serve, and answered 404. A trailing slash of the
  external URL is left out of the links.
- The upgrade recreates VictoriaMetrics, vmalert and Grafana once, and Alertmanager too where the external URL ends in
  a slash: for seconds no rule is evaluated, Grafana is away and agents hold their pushes, which they send on;
  silences and data are kept.

## 1.5.1 (2026-12-20)

- The Docker heartbeat's memory limit is 32 MB instead of 8 MB: its health check, which starts inside the limit, was
  killed for lack of memory about every other time, and OomKill fired on every host with Docker. The upgrade
  recreates the heartbeat container once.

## 1.5.0 (2026-12-20)

- An agent's Docker heartbeat is deployed by compose_app, which takes over the running `monitoring-agent` stack in
  `/var/lib/monitoring/heartbeat`: its container is recreated once, now with a health check. On agent hosts with
  Docker this installs `python3-yaml` and `zstd` and adds `/etc/compose-app/monitoring-agent` and
  `/var/backups/compose-app/monitoring-agent`, which turning the heartbeat off or removing the agent removes. The
  center is not touched.
- An empty `monitoring_center_ingest_port` or `monitoring_center_grafana_port` publishes nothing, for a proxy on the
  center's network; an empty Grafana port needs `monitoring_center_external_url`.
- Check mode works on a host the agent has not run on yet.

## 1.4.0 (2026-12-19)

- The center greets the mail server with the domain of `monitoring_smtp_from`, or with the new
  `monitoring_smtp_hello`, instead of Alertmanager's `localhost`, which Google's SMTP relay refuses: no alert email
  reached it. README: a recipe for email through Google Workspace.

## 1.3.0 (2026-12-18)

- The center's network is named after its project, `monitoring` by default, for a front that joins it; the old
  `<project>_default` is removed once nothing uses it. The upgrade recreates every service once.

## 1.2.1 (2026-12-18)

- Gatus's settings are written to `config.yml`, like every other YAML file; the old `config.yaml` is removed.

## 1.2.0 (2026-12-18)

- The center is deployed by the compose_app role: its secrets move to `/etc/compose-app/<project>/` (the old `secrets`
  directory is removed), Grafana's and Alertmanager's data is dumped before every change, and the port rule applies.
  Each service is still recreated only when its own files change; the upgrade recreates them all once, so none keeps
  a mount of the old directory, and Grafana's admin password is not reset.

## 1.1.1 (2026-12-18)

- The Compose plugin is watched for waiting upgrades too. Docs: Docker from the docker role.

## 1.1.0 (2026-12-18)

- InteractiveLogin: an info alert for 15 minutes after someone logs in to a shell over SSH, from the
  `host_interactive_login_last_timestamp_seconds` metric the baseline role writes.
- Debian's own `docker.io`, `containerd` and `runc` are watched for waiting upgrades, beside Docker's packages.

## 1.0.0 (2026-12-17)

- An agent on every host: Grafana Alloy 1.22.1 sends host and container metrics, the journal, container logs and
  apps' own `/metrics`, with a token derived from one fleet secret.
- A center on Docker Compose: VictoriaMetrics, VictoriaLogs, vmauth, vmalert, Alertmanager, Gatus and Grafana 13,
  with dashboards and 26 default alerts, including a host or log pipeline going silent and the center itself.
  A new center waits a whole window before reporting a host down.
- `monitoring_logs` and `monitoring_uptime` leave logs or uptime checks out; without both the center is five
  containers.
- TLS on the ingest port and Grafana, agent removal, Renovate for every pinned version.
- Molecule tests of the full stack, the agent alone on Ubuntu and Debian 12 and 13, TLS, and the smallest center.
