---
name: deploy-checklist
description: NexStream sunucu işleri — yeni sunucu kurulumu, sertifika, izleme (Grafana/Prometheus/Loki) ve yedek. Sadece gerçekten deploy/yedek/izleme erişimi gerektiğinde kullan.
---

Adımlar `DEPLOY.md`'de; önce onu oku.

- Grafana: `https://nexstreamnews.com/grafana/`. Loglar: Explore → Loki → `{service="worker"}` (app, worker, scheduler, embedder, frontend, nginx, backup).
- Alarmlar: `infra/grafana/provisioning/alerting/rules.yml`. Ölçümler `nexstream_` önekli.
- Yedek her gün 03:00 UTC, 7 gün saklanır; `docker exec nexstream_backup ls -la /backups` ile doğrula.
