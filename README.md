# Ansible role: monitoring

[![CI](https://github.com/zapotocnylubos/ansible-role-monitoring/actions/workflows/ci.yml/badge.svg)](https://github.com/zapotocnylubos/ansible-role-monitoring/actions/workflows/ci.yml)

> **In development.** The center stores metrics and logs and shows them in Grafana; the agent, the alerts, the uptime
> checks and the dashboards are not written yet. The design and the milestones are in [`docs/plan.md`](docs/plan.md).

One place to see every machine's metrics and logs, and alerts when something is wrong, from the first apply, without
writing rules. For a homelab of three machines or a company's servers.

- **Agent** on every host: [Grafana Alloy](https://grafana.com/docs/alloy/) collects host and container metrics,
  the journal, every container's logs and your apps' `/metrics`, and pushes them to the center.
- **Center** on one host, on Docker Compose: VictoriaMetrics and VictoriaLogs store, vmalert and Alertmanager alert,
  Gatus checks uptime and certificate and domain expiry, Grafana shows it all.

## How it will be used

```yaml
# group_vars/all.yml: every machine reports
monitoring_agent: true
monitoring_center_url: https://monitor.example.ts.net:8427
monitoring_agent_token: "{{ vault_monitoring_tokens[inventory_hostname] }}"
```

```yaml
# host_vars/monitor.yml: one machine is the center
monitoring_center: true
monitoring_grafana_admin_password: "{{ vault_grafana_admin_password }}"
monitoring_alert_email_to: ops@example.com
monitoring_center_deadman_url: https://hc-ping.com/<uuid>
```

```yaml
# playbook.yml
- name: Monitoring
  hosts: all
  become: true
  roles:
    - zapotocnylubos.monitoring
```

Set these in inventory, not as role parameters: the center reads every agent's label and token through `hostvars`,
so applying with `--limit monitor` still knows the whole fleet.

## Developing

```sh
bin/setup                      # the locked tools in .venv and the pinned collections
.venv/bin/yamllint . && .venv/bin/ansible-lint
.venv/bin/molecule test        # on a disposable machine with Docker: it applies the role to itself
```

## License

MIT
