"""
Superset の初期リソースを REST API で冪等に構築する。

テーブル/ビュー:
  inspection_results  ... 推論結果 (result, defect_class, confidence, needs_review, ...)
  inspection_alerts   ... NG率アラート (line_id, ng_rate, total_count, ng_count, ...)
  line_stats          ... ライン別NG率集計ビュー (過去24h)

チャート:
  1. NG率推移 (line chart)   - line_stats view
  2. 欠陥種別件数 (bar chart) - inspection_results
  3. 未レビュー件数 (big number) - inspection_results
  4. アラート履歴 (table)    - inspection_alerts

ダッシュボード:
  "IoT Inspection"

環境変数:
  SUPERSET_URL      (default: http://localhost:8088)
  SUPERSET_USER     (default: admin)
  SUPERSET_PASSWORD (default: admin)
  PG_HOST           (default: iot-postgres)
  PG_PORT           (default: 5432)
  PG_DB             (default: iot_inspection)
  PG_USER           (default: iot)
  PG_PASSWORD       (default: iot)
"""

import http.cookiejar
import json
import os
import urllib.error
import urllib.parse
import urllib.request

BASE = os.environ.get("SUPERSET_URL", "http://localhost:8088").rstrip("/")
USER = os.environ.get("SUPERSET_USER", "admin")
PASSWORD = os.environ.get("SUPERSET_PASSWORD", "admin")
PG_HOST = os.environ.get("PG_HOST", "iot-postgres")
PG_PORT = os.environ.get("PG_PORT", "5432")
PG_DB = os.environ.get("PG_DB", "iot_inspection")
PG_USER = os.environ.get("PG_USER", "iot")
PG_PASSWORD = os.environ.get("PG_PASSWORD", "iot")

SQLA_URI = (
    f"postgresql+psycopg2://{PG_USER}:{PG_PASSWORD}@{PG_HOST}:{PG_PORT}/{PG_DB}"
)

_cj = http.cookiejar.CookieJar()
_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_cj))
_token = None
_csrf = None


# ---------------------------------------------------------------------------
# HTTP helpers
# ---------------------------------------------------------------------------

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
        with _opener.open(req) as r:
            return json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        raise RuntimeError(
            f"{method} {path} -> HTTP {e.code}: {e.read().decode()}"
        ) from None


def login():
    global _token, _csrf
    res = _req(
        "POST",
        "/api/v1/security/login",
        {"username": USER, "password": PASSWORD, "provider": "db", "refresh": True},
        auth=False,
    )
    _token = res["access_token"]
    _csrf = _req("GET", "/api/v1/security/csrf_token/")["result"]


def _find_id(path, col, value):
    q = json.dumps({"filters": [{"col": col, "opr": "eq", "value": value}]})
    res = _req("GET", f"{path}?q={urllib.parse.quote(q)}")
    ids = res.get("ids") or []
    return ids[0] if ids else None


# ---------------------------------------------------------------------------
# Resource builders
# ---------------------------------------------------------------------------

def ensure_database():
    existing = _find_id("/api/v1/database/", "database_name", "iot_inspection")
    if existing:
        print(f"database 'iot_inspection' exists id={existing}")
        return existing
    res = _req("POST", "/api/v1/database/", {
        "database_name": "iot_inspection",
        "sqlalchemy_uri": SQLA_URI,
        "expose_in_sqllab": True,
    })
    print(f"database 'iot_inspection' created id={res['id']}")
    return res["id"]


def ensure_dataset(db_id, table):
    existing = _find_id("/api/v1/dataset/", "table_name", table)
    if existing:
        print(f"dataset '{table}' exists id={existing}")
        return existing
    res = _req("POST", "/api/v1/dataset/", {
        "database": db_id,
        "schema": "public",
        "table_name": table,
    })
    print(f"dataset '{table}' created id={res['id']}")
    return res["id"]


def ensure_chart(name, viz_type, params, query_context, dataset_id):
    existing = _find_id("/api/v1/chart/", "slice_name", name)
    if existing:
        print(f"chart '{name}' exists id={existing}")
        return existing
    res = _req("POST", "/api/v1/chart/", {
        "slice_name": name,
        "viz_type": viz_type,
        "datasource_id": dataset_id,
        "datasource_type": "table",
        "params": json.dumps(params),
        "query_context": json.dumps(query_context),
    })
    print(f"chart '{name}' created id={res['id']}")
    return res["id"]


def ensure_dashboard(title, chart_ids):
    existing = _find_id("/api/v1/dashboard/", "dashboard_title", title)
    if existing:
        print(f"dashboard '{title}' exists id={existing}")
        return existing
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
        layout[row_id] = {
            "type": "ROW", "id": row_id, "children": [chart_node],
            "parents": ["ROOT_ID", "GRID_ID"],
            "meta": {"background": "BACKGROUND_TRANSPARENT"},
        }
        layout[chart_node] = {
            "type": "CHART", "id": chart_node, "children": [],
            "parents": ["ROOT_ID", "GRID_ID", row_id],
            "meta": {"chartId": cid, "width": 12, "height": 50, "sliceName": f"chart {cid}"},
        }
        children.append(row_id)
    res = _req("POST", "/api/v1/dashboard/", {
        "dashboard_title": title,
        "published": True,
        "position_json": json.dumps(layout),
    })
    print(f"dashboard '{title}' created id={res['id']}")
    return res["id"]


# ---------------------------------------------------------------------------
# Chart definitions
# ---------------------------------------------------------------------------

def chart_ng_rate_trend(ds_id):
    """ライン別 NG率推移 (line_stats ビュー -> line chart)"""
    metric = {
        "expressionType": "SIMPLE",
        "column": {"column_name": "ng_rate_pct"},
        "aggregate": "AVG",
        "label": "NG Rate (%)",
    }
    params = {
        "datasource": f"{ds_id}__table",
        "viz_type": "echarts_timeseries_line",
        "x_axis": "line_id",
        "metrics": [metric],
        "groupby": ["line_id"],
        "row_limit": 1000,
    }
    qc = {
        "datasource": {"id": ds_id, "type": "table"},
        "force": False,
        "queries": [{
            "columns": [{"columnType": "BASE_AXIS", "sqlExpression": "line_id",
                         "label": "line_id", "expressionType": "SQL"}],
            "metrics": [metric],
            "orderby": [],
            "row_limit": 1000,
        }],
        "form_data": dict(params, force=False),
        "result_format": "json",
        "result_type": "full",
    }
    return ensure_chart("NG Rate by Line (24h)", "echarts_timeseries_line", params, qc, ds_id)


def chart_defect_breakdown(ds_id):
    """欠陥種別件数 (inspection_results -> bar chart)"""
    metric = {
        "expressionType": "SIMPLE",
        "column": {"column_name": "id"},
        "aggregate": "COUNT",
        "label": "Count",
    }
    params = {
        "datasource": f"{ds_id}__table",
        "viz_type": "echarts_bar",
        "x_axis": "defect_class",
        "metrics": [metric],
        "groupby": [],
        "adhoc_filters": [{"expressionType": "SIMPLE", "subject": "result",
                           "operator": "==", "comparator": "NG", "clause": "WHERE"}],
        "row_limit": 100,
    }
    qc = {
        "datasource": {"id": ds_id, "type": "table"},
        "force": False,
        "queries": [{
            "columns": [{"columnType": "BASE_AXIS", "sqlExpression": "defect_class",
                         "label": "defect_class", "expressionType": "SQL"}],
            "metrics": [metric],
            "filters": [{"col": "result", "op": "==", "val": "NG"}],
            "row_limit": 100,
        }],
        "form_data": dict(params, force=False),
        "result_format": "json",
        "result_type": "full",
    }
    return ensure_chart("Defect Breakdown (NG only)", "echarts_bar", params, qc, ds_id)


def chart_needs_review(ds_id):
    """要レビュー件数 (big number)"""
    metric = {
        "expressionType": "SIMPLE",
        "column": {"column_name": "id"},
        "aggregate": "COUNT",
        "label": "Needs Review",
    }
    params = {
        "datasource": f"{ds_id}__table",
        "viz_type": "big_number_total",
        "metric": metric,
        "adhoc_filters": [{"expressionType": "SIMPLE", "subject": "needs_review",
                           "operator": "==", "comparator": True, "clause": "WHERE"}],
        "subheader": "inspections flagged for review",
    }
    qc = {
        "datasource": {"id": ds_id, "type": "table"},
        "force": False,
        "queries": [{
            "columns": [],
            "metrics": [metric],
            "filters": [{"col": "needs_review", "op": "==", "val": True}],
            "row_limit": 1,
        }],
        "form_data": dict(params, force=False),
        "result_format": "json",
        "result_type": "full",
    }
    return ensure_chart("Needs Review Count", "big_number_total", params, qc, ds_id)


def chart_alert_history(ds_id):
    """アラート履歴テーブル"""
    params = {
        "datasource": f"{ds_id}__table",
        "viz_type": "table",
        "query_mode": "raw",
        "columns": ["line_id", "window_start", "window_end",
                    "ng_rate", "ng_count", "total_count", "created_at"],
        "order_desc": True,
        "row_limit": 100,
    }
    qc = {
        "datasource": {"id": ds_id, "type": "table"},
        "force": False,
        "queries": [{
            "columns": ["line_id", "window_start", "window_end",
                        "ng_rate", "ng_count", "total_count", "created_at"],
            "metrics": [],
            "row_limit": 100,
            "orderby": [["created_at", False]],
        }],
        "form_data": dict(params, force=False),
        "result_format": "json",
        "result_type": "full",
    }
    return ensure_chart("Alert History", "table", params, qc, ds_id)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    login()
    db_id = ensure_database()

    ds_results = ensure_dataset(db_id, "inspection_results")
    ds_alerts = ensure_dataset(db_id, "inspection_alerts")
    ds_stats = ensure_dataset(db_id, "line_stats")

    c1 = chart_ng_rate_trend(ds_stats)
    c2 = chart_defect_breakdown(ds_results)
    c3 = chart_needs_review(ds_results)
    c4 = chart_alert_history(ds_alerts)

    ensure_dashboard("IoT Inspection", [c1, c2, c3, c4])
    print("provision complete")


if __name__ == "__main__":
    main()
