#!/usr/bin/env python3
"""Runs every query of every provisioned dashboard tagged `monitoring` through Grafana, and fails on any error.

Usage: check_dashboards.py GRAFANA_URL USER PASSWORD HOST
"""
import base64
import json
import sys
import time
import urllib.request

url, user, password, host = sys.argv[1:5]
auth = "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()
variables = {"$host": host, "$project": ".*", "$__rate_interval": "1m", "${__value.raw}": host}


def call(path, body=None):
    request = urllib.request.Request(url + path, data=json.dumps(body).encode() if body else None,
                                     headers={"Authorization": auth, "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def substitute(text):
    for name, value in variables.items():
        text = text.replace(name, value)
    return text


boards = call("/api/search?tag=monitoring&type=dash-db")
failures, queries = [], 0
now = int(time.time() * 1000)
for board in boards:
    dashboard = call(f"/api/dashboards/uid/{board['uid']}")["dashboard"]
    for panel in dashboard.get("panels", []):
        for target in panel.get("targets", []):
            query = dict(target, expr=substitute(target["expr"]))
            queries += 1
            try:
                result = call("/api/ds/query", {"from": str(now - 3600_000), "to": str(now), "queries": [query]})
                answer = result["results"][target["refId"]]
                if answer.get("error") or answer.get("status", 200) != 200:
                    failures.append(f"{dashboard['title']} / {panel['title']}: {answer.get('error')}")
            except Exception as error:  # noqa: BLE001 - every failure is reported, none is fatal on its own
                failures.append(f"{dashboard['title']} / {panel['title']}: {error}")

print(json.dumps({"dashboards": len(boards), "queries": queries, "failures": failures}))
sys.exit(1 if failures or not boards else 0)
