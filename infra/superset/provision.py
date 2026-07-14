"""
Superset の初期リソースを REST API で冪等に構築する。
  - DB接続「fa」(PostgreSQL)
  - データセット telemetry / telemetry_agg
  - サンプルチャート（Temperature 時系列 / タグ別平均）
  - ダッシュボード「FA テレメトリ」

標準ライブラリのみ（urllib）。docker/host どちらの python でも動く。
環境変数: SUPERSET_URL(既定 http://localhost:8088), SUPERSET_USER(admin), SUPERSET_PASSWORD(admin),
          PG_HOST(fa-postgres), PG_PORT(5432), PG_DB(fa), PG_USER(fa), PG_PASSWORD(faLocal2026!)
"""
import json
import os
import urllib.request
import urllib.error
import urllib.parse
import http.cookiejar

BASE = os.environ.get("SUPERSET_URL", "http://localhost:8088").rstrip("/")
USER = os.environ.get("SUPERSET_USER", "admin")
PASSWORD = os.environ.get("SUPERSET_PASSWORD", "admin")
PG_HOST = os.environ.get("PG_HOST", "fa-postgres")
PG_PORT = os.environ.get("PG_PORT", "5432")
PG_DB = os.environ.get("PG_DB", "fa")
PG_USER = os.environ.get("PG_USER", "fa")
PG_PASSWORD = os.environ.get("PG_PASSWORD", "faLocal2026!")

SQLA_URI = f"postgresql+psycopg2://{PG_USER}:{PG_PASSWORD}@{PG_HOST}:{PG_PORT}/{PG_DB}"

cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
_token = None
_csrf = None


def _req(method, path, body=None, auth=True):
    url = BASE + path
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if auth and _token:
        req.add_header("Authorization", "Bearer " + _token)
    if _csrf and method != "GET":
        req.add_header("X-CSRFToken", _csrf)
        req.add_header("Referer", BASE + "/")
    try:
        with opener.open(req) as r:
            return json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        detail = e.read().decode()
        raise RuntimeError(f"{method} {path} -> HTTP {e.code}: {detail}") from None


def login():
    global _token, _csrf
    res = _req("POST", "/api/v1/security/login",
               {"username": USER, "password": PASSWORD, "provider": "db", "refresh": True}, auth=False)
    _token = res["access_token"]
    _csrf = _req("GET", "/api/v1/security/csrf_token/")["result"]


def _find_id(path, col, value):
    q = json.dumps({"filters": [{"col": col, "opr": "eq", "value": value}]})
    res = _req("GET", f"{path}?q={urllib.parse.quote(q)}")
    ids = res.get("ids") or []
    return ids[0] if ids else None


def ensure_database():
    existing = _find_id("/api/v1/database/", "database_name", "fa")
    if existing:
        print(f"database 'fa' 既存 id={existing}")
        return existing
    res = _req("POST", "/api/v1/database/", {
        "database_name": "fa",
        "sqlalchemy_uri": SQLA_URI,
        "expose_in_sqllab": True,
    })
    print(f"database 'fa' 作成 id={res['id']}")
    return res["id"]


def ensure_dataset(db_id, table):
    existing = _find_id("/api/v1/dataset/", "table_name", table)
    if existing:
        print(f"dataset '{table}' 既存 id={existing}")
        return existing
    res = _req("POST", "/api/v1/dataset/",
               {"database": db_id, "schema": "public", "table_name": table})
    print(f"dataset '{table}' 作成 id={res['id']}")
    return res["id"]


def ensure_chart(name, viz_type, params, query_context, dataset_id):
    existing = _find_id("/api/v1/chart/", "slice_name", name)
    if existing:
        print(f"chart '{name}' 既存 id={existing}")
        return existing
    res = _req("POST", "/api/v1/chart/", {
        "slice_name": name,
        "viz_type": viz_type,
        "datasource_id": dataset_id,
        "datasource_type": "table",
        "params": json.dumps(params),
        "query_context": json.dumps(query_context),
    })
    print(f"chart '{name}' 作成 id={res['id']}")
    return res["id"]


def ensure_dashboard(title, chart_ids):
    existing = _find_id("/api/v1/dashboard/", "dashboard_title", title)
    if existing:
        print(f"dashboard '{title}' 既存 id={existing}")
        return existing
    # チャートを縦積みする最小レイアウト
    children = []
    layout = {
        "DASHBOARD_VERSION_KEY": "v2",
        "ROOT_ID": {"type": "ROOT", "id": "ROOT_ID", "children": ["GRID_ID"]},
        "GRID_ID": {"type": "GRID", "id": "GRID_ID", "children": children, "parents": ["ROOT_ID"]},
        "HEADER_ID": {"type": "HEADER", "id": "HEADER_ID", "meta": {"text": title}},
    }
    for i, cid in enumerate(chart_ids):
        row_id = f"ROW-{i}"
        chart_node = f"CHART-{i}"
        layout[row_id] = {"type": "ROW", "id": row_id, "children": [chart_node],
                          "parents": ["ROOT_ID", "GRID_ID"], "meta": {"background": "BACKGROUND_TRANSPARENT"}}
        layout[chart_node] = {"type": "CHART", "id": chart_node,
                              "children": [], "parents": ["ROOT_ID", "GRID_ID", row_id],
                              "meta": {"chartId": cid, "width": 12, "height": 50, "sliceName": f"chart {cid}"}}
        children.append(row_id)
    res = _req("POST", "/api/v1/dashboard/", {
        "dashboard_title": title,
        "published": True,
        "position_json": json.dumps(layout),
    })
    print(f"dashboard '{title}' 作成 id={res['id']}")
    return res["id"]


def ts_params_and_qc(dataset_id, tag):
    """Temperature の 1分平均 時系列（echarts_timeseries_line）。"""
    metric = {"expressionType": "SIMPLE",
              "column": {"column_name": "value_num"},
              "aggregate": "AVG", "label": "AVG(value_num)"}
    afilter = {"expressionType": "SIMPLE", "subject": "tag_id",
               "operator": "==", "comparator": tag, "clause": "WHERE"}
    params = {
        "datasource": f"{dataset_id}__table",
        "viz_type": "echarts_timeseries_line",
        "x_axis": "event_time",
        "time_grain_sqla": "PT1M",
        "metrics": [metric],
        "groupby": [],
        "adhoc_filters": [afilter],
        "row_limit": 10000,
        "x_axis_sort_asc": True,
        "x_axis_time_format": "smart_date",
    }
    query_context = {
        "datasource": {"id": dataset_id, "type": "table"},
        "force": False,
        "queries": [{
            "columns": [{"timeGrain": "PT1M", "columnType": "BASE_AXIS",
                         "sqlExpression": "event_time", "label": "event_time", "expressionType": "SQL"}],
            "metrics": [metric],
            "filters": [{"col": "tag_id", "op": "==", "val": tag}],
            "orderby": [[{"expressionType": "SQL", "sqlExpression": "event_time"}, True]],
            "row_limit": 10000,
            "post_processing": [{"operation": "pivot", "options": {
                "index": ["event_time"], "columns": [],
                "aggregates": {"AVG(value_num)": {"operator": "mean"}},
                "drop_missing_columns": False}}],
        }],
        "form_data": dict(params, force=False),
        "result_format": "json",
        "result_type": "full",
    }
    return params, query_context


def bar_params_and_qc(dataset_id):
    """タグ別の平均値（echarts_timeseries_bar を単純集計として使用）。"""
    metric = {"expressionType": "SIMPLE", "column": {"column_name": "value_num"},
              "aggregate": "AVG", "label": "AVG(value_num)"}
    params = {
        "datasource": f"{dataset_id}__table",
        "viz_type": "echarts_timeseries_bar",
        "x_axis": "tag_id",
        "metrics": [metric],
        "groupby": [],
        "row_limit": 100,
    }
    query_context = {
        "datasource": {"id": dataset_id, "type": "table"},
        "force": False,
        "queries": [{
            "columns": [{"columnType": "BASE_AXIS", "sqlExpression": "tag_id",
                         "label": "tag_id", "expressionType": "SQL"}],
            "metrics": [metric],
            "orderby": [],
            "row_limit": 100,
            "post_processing": [{"operation": "pivot", "options": {
                "index": ["tag_id"], "columns": [],
                "aggregates": {"AVG(value_num)": {"operator": "mean"}},
                "drop_missing_columns": False}}],
        }],
        "form_data": dict(params, force=False),
        "result_format": "json",
        "result_type": "full",
    }
    return params, query_context


def main():
    login()
    db_id = ensure_database()
    ds_tel = ensure_dataset(db_id, "telemetry")
    ensure_dataset(db_id, "telemetry_agg")

    p1, qc1 = ts_params_and_qc(ds_tel, "Temperature")
    c1 = ensure_chart("Temperature 1分平均(時系列)", "echarts_timeseries_line", p1, qc1, ds_tel)
    p2, qc2 = bar_params_and_qc(ds_tel)
    c2 = ensure_chart("タグ別 平均値", "echarts_timeseries_bar", p2, qc2, ds_tel)

    ensure_dashboard("FA テレメトリ", [c1, c2])
    print("provision 完了")


if __name__ == "__main__":
    main()
