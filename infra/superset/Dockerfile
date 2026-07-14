# Apache Superset に PostgreSQL ドライバ(psycopg2)を追加したローカル用イメージ。
# 公式 4.1.x イメージは DB ドライバを同梱しないため拡張が必要。
FROM apache/superset:4.1.1

USER root
RUN pip install --no-cache-dir psycopg2-binary==2.9.9
USER superset
