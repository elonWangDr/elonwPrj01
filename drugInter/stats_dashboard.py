import argparse
import io
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd
from neo4j import GraphDatabase

# Optional UI import; script also supports CLI mode.
try:
    import streamlit as st
except Exception:
    st = None


def normalize(text: str) -> str:
    return str(text).strip().lower().replace(" ", "")


def find_column(columns: List[str], aliases: List[str]) -> Optional[int]:
    norm_cols = [normalize(c) for c in columns]
    for alias in aliases:
        n_alias = normalize(alias)
        for i, col in enumerate(norm_cols):
            if col == n_alias:
                return i
    for alias in aliases:
        n_alias = normalize(alias)
        for i, col in enumerate(norm_cols):
            if n_alias and (n_alias in col or col in n_alias):
                return i
    return None


def load_export_body(export_path: Path) -> Tuple[List[str], pd.DataFrame]:
    if not export_path.exists():
        return [], pd.DataFrame()
    df = pd.read_excel(export_path, header=None)
    if len(df) < 3:
        return [], pd.DataFrame()
    header_row = ["" if pd.isna(v) else str(v) for v in df.iloc[1].tolist()]
    body = df.iloc[2:].copy().fillna("").astype(str).apply(lambda c: c.str.strip())
    return header_row, body


def explode_values(series: pd.Series) -> pd.Series:
    values = (
        series.fillna("")
        .astype(str)
        .str.split("；")
        .explode()
        .astype(str)
        .str.strip()
    )
    values = values[values != ""]
    return values


def get_export_stats(export_path: Path) -> Dict[str, int]:
    header_row, body = load_export_body(export_path)
    if body.empty:
        return {
            "export_rows": 0,
            "export_nonempty_rows": 0,
            "export_all_six_empty_rows": 0,
            "export_has_drug_rows": 0,
            "export_has_test_item_rows": 0,
            "export_has_test_method_rows": 0,
            "export_has_test_system_rows": 0,
        }

    col_drug = find_column(header_row, ["药物通用名称", "药品通用名"])
    col_item = find_column(header_row, ["受药物干扰的检测项目名称", "检验项目名称"])
    col_method = find_column(header_row, ["受药物干扰的检测方法（名称/原理）", "检测方法", "检测方法名称或原理"])
    col_system = find_column(header_row, ["检测设备（厂商和型号）", "检测设备（厂商及型号）"])

    interference_cols = [
        find_column(header_row, ["干扰的性质"]),
        find_column(header_row, ["干扰的方向和强度"]),
        find_column(header_row, ["干扰的起效时间"]),
        find_column(header_row, ["干扰的持续时间"]),
        find_column(header_row, ["停药后干扰的持续时间"]),
        find_column(header_row, ["减免药物干扰的措施"]),
    ]
    interference_cols = [i for i in interference_cols if i is not None]

    nonempty_rows = (body != "").any(axis=1).sum()

    all_six_empty = 0
    if len(interference_cols) == 6:
        all_six_empty = (body.iloc[:, interference_cols] == "").all(axis=1).sum()

    def count_filled(col_index: Optional[int]) -> int:
        if col_index is None:
            return 0
        return int((body.iloc[:, col_index] != "").sum())

    return {
        "export_rows": int(len(body)),
        "export_nonempty_rows": int(nonempty_rows),
        "export_all_six_empty_rows": int(all_six_empty),
        "export_has_drug_rows": count_filled(col_drug),
        "export_has_test_item_rows": count_filled(col_item),
        "export_has_test_method_rows": count_filled(col_method),
        "export_has_test_system_rows": count_filled(col_system),
    }


def get_export_distributions(export_path: Path) -> Dict[str, pd.DataFrame]:
    header_row, body = load_export_body(export_path)
    if body.empty:
        return {
            "source_distribution": pd.DataFrame(columns=["知识源名称", "count"]),
            "drug_distribution": pd.DataFrame(columns=["药物通用名称", "count"]),
            "item_distribution": pd.DataFrame(columns=["受药物干扰的检测项目名称", "count"]),
        }

    col_source = find_column(header_row, ["知识源名称"])
    col_drug = find_column(header_row, ["药物通用名称", "药品通用名"])
    col_item = find_column(header_row, ["受药物干扰的检测项目名称", "检验项目名称"])

    def dist(col_index: Optional[int], col_name: str) -> pd.DataFrame:
        if col_index is None:
            return pd.DataFrame(columns=[col_name, "count"])
        s = explode_values(body.iloc[:, col_index])
        if s.empty:
            return pd.DataFrame(columns=[col_name, "count"])
        out = s.value_counts().rename_axis(col_name).reset_index(name="count")
        return out

    return {
        "source_distribution": dist(col_source, "知识源名称"),
        "drug_distribution": dist(col_drug, "药物通用名称"),
        "item_distribution": dist(col_item, "受药物干扰的检测项目名称"),
    }


def run_scalar(session, query: str, key: str) -> int:
    row = session.run(query).single()
    return int(row[key]) if row and row[key] is not None else 0


def get_graph_stats(uri: str, username: str, password: str, database: str) -> Dict[str, int]:
    driver = GraphDatabase.driver(uri, auth=(username, password))
    try:
        with driver.session(database=database) as session:
            stats = {
                # Raw/source level
                "raw_sources_count": run_scalar(session, "MATCH (k:KnowSources) RETURN count(k) AS c", "c"),
                "raw_text_nodes_count": run_scalar(session, "MATCH (t:TextNode) RETURN count(t) AS c", "c"),
                "raw_source_text_rel_count": run_scalar(session, "MATCH ()-[r:source_text]->() RETURN count(r) AS c", "c"),
                # Whole graph
                "total_nodes": run_scalar(session, "MATCH (n) RETURN count(n) AS c", "c"),
                "total_relationships": run_scalar(session, "MATCH ()-[r]->() RETURN count(r) AS c", "c"),
                # Triple-like semantics (object/role links)
                "semantic_triples_count": run_scalar(
                    session,
                    "MATCH ()-[r]->() WHERE coalesce(r.rel_type,'') IN ['obj','role','rel'] RETURN count(r) AS c",
                    "c",
                ),
                # Interference-centered export scope
                "interference_nodes": run_scalar(session, "MATCH (di:DrugInterference) RETURN count(di) AS c", "c"),
                "interference_has_drug": run_scalar(
                    session,
                    "MATCH (di:DrugInterference)-[r:interference_drug]->(:Drug) "
                    "WHERE coalesce(r.rel_type,'obj') IN ['obj','role'] RETURN count(DISTINCT di) AS c",
                    "c",
                ),
                "interference_has_test_item": run_scalar(
                    session,
                    "MATCH (di:DrugInterference)-[r]->(:LabTestItem) "
                    "WHERE type(r) IN ['disrupted_test_item','disrupted_testitem'] "
                    "AND coalesce(r.rel_type,'obj') IN ['obj','role'] RETURN count(DISTINCT di) AS c",
                    "c",
                ),
                "interference_has_method": run_scalar(
                    session,
                    "MATCH (di:DrugInterference)-[r:test_method]->(:LabTestMethod) "
                    "WHERE coalesce(r.rel_type,'obj') IN ['obj','role'] RETURN count(DISTINCT di) AS c",
                    "c",
                ),
                "interference_has_system": run_scalar(
                    session,
                    "MATCH (di:DrugInterference)-[r:test_system]->(:TestSystem) "
                    "WHERE coalesce(r.rel_type,'obj') IN ['obj','role'] RETURN count(DISTINCT di) AS c",
                    "c",
                ),
                "interference_with_knowledge_source": run_scalar(
                    session,
                    "MATCH (di:DrugInterference)-[r:knowledge_source]-(:KnowSources) "
                    "WHERE coalesce(r.rel_type,'obj') IN ['obj','role'] RETURN count(DISTINCT di) AS c",
                    "c",
                ),
                "interference_all_six_empty": run_scalar(
                    session,
                    "MATCH (di:DrugInterference) "
                    "RETURN count(CASE WHEN trim(coalesce(di.nature,''))='' "
                    "AND trim(coalesce(di.direction_strength,''))='' "
                    "AND trim(coalesce(di.effective_time,''))='' "
                    "AND trim(coalesce(di.duration,''))='' "
                    "AND trim(coalesce(di.duration_discontinuation,''))='' "
                    "AND trim(coalesce(di.measure_reduce,''))='' THEN 1 END) AS c",
                    "c",
                ),
            }
            return stats
    finally:
        driver.close()


def build_stats(uri: str, username: str, password: str, database: str, export_path: Path) -> Dict[str, int]:
    result = {}
    result.update(get_graph_stats(uri, username, password, database))
    result.update(get_export_stats(export_path))
    return result


def build_integrity_checks(stats: Dict[str, int]) -> pd.DataFrame:
    return build_integrity_checks_with_thresholds(
        stats,
        {
            "drug_coverage_min": 1.0,
            "test_item_coverage_min": 1.0,
            "test_method_coverage_min": 0.2,
            "test_system_coverage_min": 0.0,
            "knowledge_source_coverage_min": 0.8,
            "all_six_empty_ratio_max": 1.0,
        },
    )


def build_integrity_checks_with_thresholds(stats: Dict[str, int], thresholds: Dict[str, float]) -> pd.DataFrame:
    export_rows = stats.get("export_rows", 0)
    interference_nodes = stats.get("interference_nodes", 0)

    def ratio(value: int, base: int) -> float:
        if base <= 0:
            return 0.0
        return value / base

    drug_cov = ratio(stats.get("export_has_drug_rows", 0), export_rows)
    item_cov = ratio(stats.get("export_has_test_item_rows", 0), export_rows)
    method_cov = ratio(stats.get("export_has_test_method_rows", 0), export_rows)
    system_cov = ratio(stats.get("export_has_test_system_rows", 0), export_rows)
    ks_cov = ratio(stats.get("interference_with_knowledge_source", 0), interference_nodes)
    six_empty_ratio = ratio(stats.get("export_all_six_empty_rows", 0), export_rows)

    def status_by_min(value: float, min_value: float) -> str:
        return "通过" if value >= min_value else "异常"

    def status_by_max(value: float, max_value: float) -> str:
        return "通过" if value <= max_value else "异常"

    checks = [
        {
            "检查项": "一行对应一个干扰节点",
            "结果": "通过" if export_rows == interference_nodes else "异常",
            "期望": interference_nodes,
            "实际": export_rows,
            "差值": export_rows - interference_nodes,
            "覆盖率": "-",
            "阈值": "-",
        },
        {
            "检查项": "导出含药品覆盖",
            "结果": status_by_min(drug_cov, thresholds["drug_coverage_min"]),
            "期望": export_rows,
            "实际": stats.get("export_has_drug_rows", 0),
            "差值": stats.get("export_has_drug_rows", 0) - export_rows,
            "覆盖率": f"{drug_cov * 100:.1f}%",
            "阈值": f">= {thresholds['drug_coverage_min'] * 100:.1f}%",
        },
        {
            "检查项": "导出含检验项目覆盖",
            "结果": status_by_min(item_cov, thresholds["test_item_coverage_min"]),
            "期望": export_rows,
            "实际": stats.get("export_has_test_item_rows", 0),
            "差值": stats.get("export_has_test_item_rows", 0) - export_rows,
            "覆盖率": f"{item_cov * 100:.1f}%",
            "阈值": f">= {thresholds['test_item_coverage_min'] * 100:.1f}%",
        },
        {
            "检查项": "导出含检验方法覆盖",
            "结果": status_by_min(method_cov, thresholds["test_method_coverage_min"]),
            "期望": export_rows,
            "实际": stats.get("export_has_test_method_rows", 0),
            "差值": stats.get("export_has_test_method_rows", 0) - export_rows,
            "覆盖率": f"{method_cov * 100:.1f}%",
            "阈值": f">= {thresholds['test_method_coverage_min'] * 100:.1f}%",
        },
        {
            "检查项": "导出含检测系统覆盖",
            "结果": status_by_min(system_cov, thresholds["test_system_coverage_min"]),
            "期望": export_rows,
            "实际": stats.get("export_has_test_system_rows", 0),
            "差值": stats.get("export_has_test_system_rows", 0) - export_rows,
            "覆盖率": f"{system_cov * 100:.1f}%",
            "阈值": f">= {thresholds['test_system_coverage_min'] * 100:.1f}%",
        },
        {
            "检查项": "干扰六属性全空数量一致性(图谱 vs 导出)",
            "结果": "通过"
            if stats.get("interference_all_six_empty", 0) == stats.get("export_all_six_empty_rows", 0)
            else "异常",
            "期望": stats.get("interference_all_six_empty", 0),
            "实际": stats.get("export_all_six_empty_rows", 0),
            "差值": stats.get("export_all_six_empty_rows", 0) - stats.get("interference_all_six_empty", 0),
            "覆盖率": "-",
            "阈值": "-",
        },
        {
            "检查项": "干扰六属性全空占比",
            "结果": status_by_max(six_empty_ratio, thresholds["all_six_empty_ratio_max"]),
            "期望": int(export_rows * thresholds["all_six_empty_ratio_max"]),
            "实际": stats.get("export_all_six_empty_rows", 0),
            "差值": stats.get("export_all_six_empty_rows", 0) - int(export_rows * thresholds["all_six_empty_ratio_max"]),
            "覆盖率": f"{six_empty_ratio * 100:.1f}%",
            "阈值": f"<= {thresholds['all_six_empty_ratio_max'] * 100:.1f}%",
        },
        {
            "检查项": "知识源覆盖(图谱干扰节点有知识源)",
            "结果": status_by_min(ks_cov, thresholds["knowledge_source_coverage_min"]),
            "期望": stats.get("interference_nodes", 0),
            "实际": stats.get("interference_with_knowledge_source", 0),
            "差值": stats.get("interference_with_knowledge_source", 0) - stats.get("interference_nodes", 0),
            "覆盖率": f"{ks_cov * 100:.1f}%",
            "阈值": f">= {thresholds['knowledge_source_coverage_min'] * 100:.1f}%",
        },
    ]
    return pd.DataFrame(checks)


def style_checks(df: pd.DataFrame):
    def color_result(v: str) -> str:
        if v == "通过":
            return "background-color: #d1fae5; color: #065f46;"
        return "background-color: #fee2e2; color: #991b1b;"

    return df.style.map(color_result, subset=["结果"])


def parse_percent_text(value: str) -> Optional[float]:
    text = str(value).strip()
    if not text or text == "-" or not text.endswith("%"):
        return None
    try:
        return float(text[:-1]) / 100.0
    except ValueError:
        return None


def classify_alert_level(row: pd.Series) -> str:
    item = str(row.get("检查项", ""))
    if item in ["一行对应一个干扰节点", "干扰六属性全空数量一致性(图谱 vs 导出)"]:
        return "高"

    cov = parse_percent_text(str(row.get("覆盖率", "-")))
    threshold = str(row.get("阈值", "-")).replace(" ", "")
    if cov is None or threshold == "-":
        return "中"

    gap = 0.0
    if threshold.startswith(">="):
        min_v = parse_percent_text(threshold[2:])
        if min_v is None:
            return "中"
        gap = max(0.0, min_v - cov)
    elif threshold.startswith("<="):
        max_v = parse_percent_text(threshold[2:])
        if max_v is None:
            return "中"
        gap = max(0.0, cov - max_v)
    else:
        return "中"

    if gap >= 0.2:
        return "高"
    if gap >= 0.05:
        return "中"
    return "低"


def build_report_excel_bytes(stats: Dict[str, int], dists: Dict[str, pd.DataFrame], checks: pd.DataFrame) -> bytes:
    out = io.BytesIO()
    with pd.ExcelWriter(out, engine="openpyxl") as writer:
        pd.DataFrame([stats]).to_excel(writer, index=False, sheet_name="stats")
        checks.to_excel(writer, index=False, sheet_name="integrity_checks")
        dists["source_distribution"].to_excel(writer, index=False, sheet_name="dist_source")
        dists["drug_distribution"].to_excel(writer, index=False, sheet_name="dist_drug")
        dists["item_distribution"].to_excel(writer, index=False, sheet_name="dist_test_item")
    out.seek(0)
    return out.getvalue()


def build_report_csv_bytes(stats: Dict[str, int], checks: pd.DataFrame) -> bytes:
    s = io.StringIO()
    s.write("[stats]\n")
    pd.DataFrame([stats]).to_csv(s, index=False)
    s.write("\n[integrity_checks]\n")
    checks.to_csv(s, index=False)
    return s.getvalue().encode("utf-8-sig")


def print_stats(stats: Dict[str, int]) -> None:
    for k in sorted(stats.keys()):
        print(f"{k}: {stats[k]}")


def render_streamlit(base_dir: Path) -> None:
    if st is None:
        raise RuntimeError("streamlit is not installed. Run: python -m pip install -r requirements.txt")

    st.set_page_config(page_title="导出数据统计", page_icon="📊", layout="wide")

    # Business dark theme to match IDE-like style.
    st.markdown(
        """
        <style>
        :root {
            --bg: #f6f7fb;
            --panel: #ffffff;
            --text: #1f2340;
            --muted: #7f86a3;
            --accent: #7c4dff;
            --accent-soft: #f1ebff;
        }
        .stApp { background: var(--bg); color: var(--text); }
        [data-testid="stHeader"] { background: var(--bg); }
        [data-testid="stSidebar"] {
            background: #f3f1f8;
            border-right: 1px solid #ebe8f5;
        }
        [data-testid="stSidebar"] [data-testid="stExpander"] {
            background: #f8f6fd;
            border: 1px solid #e8e3f6;
            border-radius: 10px;
        }
        [data-testid="stSidebar"] [role="radiogroup"] label {
            border: 1px solid #ece9f5;
            border-left: 3px solid transparent;
            border-radius: 8px;
            background: #ffffff;
            padding: 4px 8px;
            margin: 2px 0;
        }
        [data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {
            border-color: #dcd1ff;
            border-left-color: var(--accent);
            background: #f4efff;
        }
        [data-testid="stToolbar"] { right: 0.6rem; }
        h1, h2, h3, h4, h5, h6, p, span, label { color: var(--text) !important; }
        [data-testid="stMetric"] {
            background: var(--panel);
            border: 1px solid #ece9f5;
            box-shadow: 0 2px 8px rgba(20, 16, 40, 0.04);
            border-radius: 14px;
            padding: 10px 14px;
            min-height: 110px;
        }
        .block-title {
            background: var(--panel);
            border: 1px solid #ece9f5;
            border-left: 4px solid var(--accent);
            border-radius: 12px;
            padding: 10px 14px;
            margin: 8px 0 14px;
            color: #2d3150 !important;
            font-weight: 600;
            box-shadow: 0 2px 8px rgba(20, 16, 40, 0.04);
        }
        .brand-banner {
            background: linear-gradient(120deg, #ffffff 0%, #f4efff 55%, #ffffff 100%);
            border: 1px solid #ece7fb;
            border-radius: 14px;
            padding: 14px 18px;
            margin: 4px 0 12px;
            box-shadow: 0 4px 12px rgba(35, 25, 75, 0.05);
        }
        .brand-title {
            font-size: 22px;
            font-weight: 700;
            color: #22264a !important;
            margin-bottom: 4px;
        }
        .brand-sub {
            color: #6f7597 !important;
            font-size: 13px;
            opacity: 0.95;
        }
        .chip-row {
            margin-top: 8px;
            display: flex;
            gap: 8px;
            flex-wrap: wrap;
        }
        .chip {
            border: 1px solid #dbcffd;
            background: #f6f1ff;
            color: #6545c8;
            border-radius: 999px;
            padding: 3px 10px;
            font-size: 12px;
        }
        .stButton button, .stDownloadButton button {
            background: linear-gradient(160deg, #8b5cf6, #7c4dff);
            border: 1px solid #8452ff;
            color: white;
            border-radius: 10px;
        }
        [data-testid="stDataFrame"] {
            border: 1px solid #ece9f5;
            border-radius: 10px;
            overflow: hidden;
            background: white;
        }
        .stTabs [data-baseweb="tab-list"] { gap: 6px; }
        .stTabs [data-baseweb="tab"] {
            background: #f2f0f8;
            border-radius: 8px 8px 0 0;
            padding: 8px 14px;
        }
        .stTabs [aria-selected="true"] {
            background: var(--accent-soft) !important;
            color: var(--accent) !important;
            border-bottom: 2px solid var(--accent);
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    st.markdown(
        """
        <div class='brand-banner'>
            <div class='brand-title'>导出数据统计结果页面</div>
            <div class='brand-sub'>Enterprise BI Dashboard · Neo4j 图谱导出质量监控</div>
            <div class='chip-row'>
                <span class='chip'>Data Quality</span>
                <span class='chip'>Coverage Monitoring</span>
                <span class='chip'>Integrity Alerts</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if "stats" not in st.session_state:
        st.session_state.stats = None
        st.session_state.distributions = None

    if "page" not in st.session_state:
        st.session_state.page = "总览"

    defaults = {
        "cfg_uri": "bolt://localhost:7687",
        "cfg_username": "neo4j",
        "cfg_password": "1",
        "cfg_database": "neo4j",
        "cfg_export_name": "FDA数据_导出结果.xlsx",
        "th_drug_cov_min": 100,
        "th_item_cov_min": 100,
        "th_method_cov_min": 20,
        "th_system_cov_min": 0,
        "th_ks_cov_min": 80,
        "th_six_empty_max": 100,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

    def set_page_from_key(key: str) -> None:
        st.session_state.page = st.session_state.get(key, st.session_state.page)

    with st.sidebar:
        st.markdown("### 模块菜单")
        with st.expander("质量监控", expanded=True):
            monitor_pages = ["总览", "完整性检查", "分布统计"]
            monitor_default = st.session_state.page if st.session_state.page in monitor_pages else "总览"
            if st.session_state.get("nav_monitor") != monitor_default:
                st.session_state.nav_monitor = monitor_default
            st.radio(
                "质量监控菜单",
                monitor_pages,
                key="nav_monitor",
                format_func=lambda x: {"总览": "📈 总览", "完整性检查": "🧪 完整性检查", "分布统计": "📊 分布统计"}[x],
                label_visibility="collapsed",
                on_change=set_page_from_key,
                args=("nav_monitor",),
            )

        with st.expander("报告中心", expanded=False):
            report_pages = ["报告导出", "处理语句"]
            report_default = st.session_state.page if st.session_state.page in report_pages else "报告导出"
            if st.session_state.get("nav_report") != report_default:
                st.session_state.nav_report = report_default
            st.radio(
                "报告中心菜单",
                report_pages,
                key="nav_report",
                format_func=lambda x: {"报告导出": "🗂️ 报告导出", "处理语句": "🧾 处理语句"}[x],
                label_visibility="collapsed",
                on_change=set_page_from_key,
                args=("nav_report",),
            )


        page = st.session_state.page
        st.caption(f"当前模块: {page}")

    uri = str(st.session_state.cfg_uri)
    username = str(st.session_state.cfg_username)
    password = str(st.session_state.cfg_password)
    database = str(st.session_state.cfg_database)
    export_name = str(st.session_state.cfg_export_name)
    export_path = (base_dir / export_name).resolve()

    stats = st.session_state.stats
    distributions = st.session_state.distributions

    if page == "总览":
        st.markdown("<div class='block-title'>计算与阈值设置</div>", unsafe_allow_html=True)
        c1, c2, c3 = st.columns(3)
        with c1:
            st.text_input("Neo4j URI", key="cfg_uri")
            st.text_input("用户名", key="cfg_username")
        with c2:
            st.text_input("密码", type="password", key="cfg_password")
            st.text_input("数据库", key="cfg_database")
        with c3:
            st.text_input("导出文件名", key="cfg_export_name")
            st.caption(f"当前导出文件: {(base_dir / str(st.session_state.cfg_export_name)).resolve()}")

        with st.expander("完整性阈值设置", expanded=True):
            t1, t2, t3 = st.columns(3)
            with t1:
                st.slider("药品覆盖率阈值(%)", 0, 100, key="th_drug_cov_min")
                st.slider("检验项目覆盖率阈值(%)", 0, 100, key="th_item_cov_min")
            with t2:
                st.slider("检验方法覆盖率阈值(%)", 0, 100, key="th_method_cov_min")
                st.slider("检测系统覆盖率阈值(%)", 0, 100, key="th_system_cov_min")
            with t3:
                st.slider("知识源覆盖率阈值(%)", 0, 100, key="th_ks_cov_min")
                st.slider("干扰六属性全空占比上限(%)", 0, 100, key="th_six_empty_max")

        if st.button("计算统计", type="primary", use_container_width=False):
            with st.spinner("统计中..."):
                calc_uri = str(st.session_state.cfg_uri)
                calc_username = str(st.session_state.cfg_username)
                calc_password = str(st.session_state.cfg_password)
                calc_database = str(st.session_state.cfg_database)
                calc_export = (base_dir / str(st.session_state.cfg_export_name)).resolve()
                st.session_state.stats = build_stats(calc_uri, calc_username, calc_password, calc_database, calc_export)
                st.session_state.distributions = get_export_distributions(calc_export)

        stats = st.session_state.stats
        distributions = st.session_state.distributions

    if not stats or not distributions:
        if page == "总览":
            st.info("请先点击 `计算统计`。")
        else:
            st.info("当前页面依赖统计结果，请先到 `总览` 页面点击 `计算统计`。")
        return

    checks_df = build_integrity_checks_with_thresholds(
        stats,
        {
            "drug_coverage_min": float(st.session_state.th_drug_cov_min) / 100.0,
            "test_item_coverage_min": float(st.session_state.th_item_cov_min) / 100.0,
            "test_method_coverage_min": float(st.session_state.th_method_cov_min) / 100.0,
            "test_system_coverage_min": float(st.session_state.th_system_cov_min) / 100.0,
            "knowledge_source_coverage_min": float(st.session_state.th_ks_cov_min) / 100.0,
            "all_six_empty_ratio_max": float(st.session_state.th_six_empty_max) / 100.0,
        },
    )

    export_rows = max(stats.get("export_rows", 0), 1)
    node_rows = max(stats.get("interference_nodes", 0), 1)
    drug_cov = stats.get("export_has_drug_rows", 0) / export_rows
    item_cov = stats.get("export_has_test_item_rows", 0) / export_rows
    ks_cov = stats.get("interference_with_knowledge_source", 0) / node_rows

    if page == "总览":
        st.markdown("<div class='block-title'>核心指标</div>", unsafe_allow_html=True)
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("原始数据量(知识源)", stats["raw_sources_count"], delta=f"TextNode {stats['raw_text_nodes_count']}")
        k2.metric("节点数", stats["total_nodes"], delta=f"干扰节点 {stats['interference_nodes']}")
        k3.metric("关系数", stats["total_relationships"], delta=f"source_text {stats['raw_source_text_rel_count']}")
        k4.metric("三元组数量(obj/role/rel)", stats["semantic_triples_count"], delta=f"导出行 {stats['export_rows']}")

        st.markdown("<div class='block-title'>导出覆盖</div>", unsafe_allow_html=True)
        e1, e2, e3, e4 = st.columns(4)
        e1.metric("导出行数", stats["export_rows"])
        e2.metric("导出非空行", stats["export_nonempty_rows"])
        e3.metric("导出含药品行", stats["export_has_drug_rows"], delta=f"{drug_cov*100:.1f}%")
        e4.metric("导出含检验项目行", stats["export_has_test_item_rows"], delta=f"{item_cov*100:.1f}%")
        e5, e6, e7, e8 = st.columns(4)
        e5.metric("导出含检验方法行", stats["export_has_test_method_rows"])
        e6.metric("导出含检测系统行", stats["export_has_test_system_rows"])
        e7.metric("图谱中有知识源的干扰", stats["interference_with_knowledge_source"], delta=f"{ks_cov*100:.1f}%")
        e8.metric("干扰属性6项全空数量", stats["interference_all_six_empty"])

        st.markdown("<div class='block-title'>明细表</div>", unsafe_allow_html=True)
        st.dataframe(pd.DataFrame([stats]).T.rename(columns={0: "value"}), width="stretch")

    elif page == "完整性检查":
        st.markdown("<div class='block-title'>完整性检查（Tab 视图）</div>", unsafe_allow_html=True)
        t1, t2, t3 = st.tabs(["证据支持", "检验结果", "预警"])

        with t1:
            c1, c2, c3 = st.columns(3)
            c1.metric("图谱干扰节点", stats["interference_nodes"])
            c2.metric("导出行数", stats["export_rows"])
            c3.metric("知识源覆盖率", f"{ks_cov * 100:.1f}%")
            evidence_df = pd.DataFrame(
                {
                    "指标": ["药品覆盖率", "检验项目覆盖率", "检验方法覆盖率", "检测系统覆盖率"],
                    "当前值": [
                        f"{drug_cov*100:.1f}%",
                        f"{item_cov*100:.1f}%",
                        f"{(stats.get('export_has_test_method_rows', 0) / export_rows) * 100:.1f}%",
                        f"{(stats.get('export_has_test_system_rows', 0) / export_rows) * 100:.1f}%",
                    ],
                }
            )
            st.dataframe(evidence_df, width="stretch")

        with t2:
            st.dataframe(style_checks(checks_df), width="stretch")

        with t3:
            alerts = checks_df[checks_df["结果"] == "异常"].copy()
            if alerts.empty:
                st.success("当前阈值下无异常项。")
            else:
                alerts["风险等级"] = alerts.apply(classify_alert_level, axis=1)
                high_cnt = int((alerts["风险等级"] == "高").sum())
                mid_cnt = int((alerts["风险等级"] == "中").sum())
                low_cnt = int((alerts["风险等级"] == "低").sum())

                st.error(f"发现 {len(alerts)} 项异常，请优先处理高风险项。")
                a1, a2, a3 = st.columns(3)
                a1.metric("高风险", high_cnt)
                a2.metric("中风险", mid_cnt)
                a3.metric("低风险", low_cnt)

                level_filter = st.multiselect(
                    "按风险等级筛选",
                    options=["高", "中", "低"],
                    default=["高", "中", "低"],
                )
                item_filter = st.multiselect(
                    "按检查项筛选",
                    options=sorted(alerts["检查项"].unique().tolist()),
                    default=sorted(alerts["检查项"].unique().tolist()),
                )

                show_df = alerts[alerts["风险等级"].isin(level_filter) & alerts["检查项"].isin(item_filter)]
                st.dataframe(show_df, width="stretch")

    elif page == "分布统计":
        st.markdown("<div class='block-title'>分布统计（Tab 视图）</div>", unsafe_allow_html=True)
        dtab1, dtab2, dtab3 = st.tabs(["知识源", "药物", "检验项目"])

        with dtab1:
            source_top = distributions["source_distribution"].head(20)
            if not source_top.empty:
                st.bar_chart(source_top.set_index("知识源名称"))
            st.dataframe(source_top, width="stretch")

        with dtab2:
            drug_top = distributions["drug_distribution"].head(20)
            if not drug_top.empty:
                st.bar_chart(drug_top.set_index("药物通用名称"))
            st.dataframe(drug_top, width="stretch")

        with dtab3:
            item_top = distributions["item_distribution"].head(20)
            if not item_top.empty:
                st.bar_chart(item_top.set_index("受药物干扰的检测项目名称"))
            st.dataframe(item_top, width="stretch")

    elif page == "报告导出":
        st.markdown("<div class='block-title'>报告导出模块</div>", unsafe_allow_html=True)
        xlsx_bytes = build_report_excel_bytes(stats, distributions, checks_df)
        csv_bytes = build_report_csv_bytes(stats, checks_df)
        r1, r2 = st.columns(2)
        with r1:
            st.download_button(
                "下载统计报告 XLSX",
                data=xlsx_bytes,
                file_name="stats_report.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        with r2:
            st.download_button(
                "下载统计报告 CSV",
                data=csv_bytes,
                file_name="stats_report.csv",
                mime="text/csv",
            )

    else:
        st.markdown("<div class='block-title'>处理语句 (Cypher)</div>", unsafe_allow_html=True)
        st.code(
            """
MATCH (n) RETURN count(n) AS total_nodes;
MATCH ()-[r]->() RETURN count(r) AS total_relationships;
MATCH ()-[r]->() WHERE coalesce(r.rel_type,'') IN ['obj','role','rel'] RETURN count(r) AS semantic_triples_count;
MATCH (di:DrugInterference) RETURN count(di) AS interference_nodes;
MATCH (di:DrugInterference)-[r:interference_drug]->(:Drug)
WHERE coalesce(r.rel_type,'obj') IN ['obj','role']
RETURN count(DISTINCT di) AS interference_has_drug;
MATCH (di:DrugInterference)-[r]->(:LabTestItem)
WHERE type(r) IN ['disrupted_test_item','disrupted_testitem']
  AND coalesce(r.rel_type,'obj') IN ['obj','role']
RETURN count(DISTINCT di) AS interference_has_test_item;
MATCH (di:DrugInterference)
RETURN count(
  CASE WHEN trim(coalesce(di.nature,''))=''
    AND trim(coalesce(di.direction_strength,''))=''
    AND trim(coalesce(di.effective_time,''))=''
    AND trim(coalesce(di.duration,''))=''
    AND trim(coalesce(di.duration_discontinuation,''))=''
    AND trim(coalesce(di.measure_reduce,''))=''
  THEN 1 END
) AS interference_all_six_empty;

// 知识源/药物/检验项目分布
MATCH (di:DrugInterference)-[:knowledge_source]-(ks:KnowSources)
RETURN ks.source_name AS source_name, count(DISTINCT di) AS c
ORDER BY c DESC LIMIT 20;
MATCH (di:DrugInterference)-[:interference_drug]->(d:Drug)
RETURN d.generic_name AS drug, count(DISTINCT di) AS c
ORDER BY c DESC LIMIT 20;
MATCH (di:DrugInterference)-[r]->(lt:LabTestItem)
WHERE type(r) IN ['disrupted_test_item','disrupted_testitem']
RETURN lt.test_item_name AS test_item, count(DISTINCT di) AS c
ORDER BY c DESC LIMIT 20;
            """.strip(),
            language="cypher",
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Data statistics dashboard for Neo4j export.")
    parser.add_argument("--uri", default="bolt://localhost:7687")
    parser.add_argument("--username", default="neo4j")
    parser.add_argument("--password", default="1")
    parser.add_argument("--database", default="neo4j")
    parser.add_argument("--export", default="FDA数据_导出结果.xlsx")
    parser.add_argument("--no-ui", action="store_true", help="Run once and print stats in terminal")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    base_dir = Path(__file__).resolve().parent

    if args.no_ui:
        stats = build_stats(
            uri=args.uri,
            username=args.username,
            password=args.password,
            database=args.database,
            export_path=(base_dir / args.export).resolve(),
        )
        print_stats(stats)
        return

    render_streamlit(base_dir)


if __name__ == "__main__":
    main()

