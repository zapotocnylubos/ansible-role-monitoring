# Changelog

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
