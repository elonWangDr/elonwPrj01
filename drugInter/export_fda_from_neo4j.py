import argparse
from pathlib import Path
from typing import Dict, List

import pandas as pd
from neo4j import GraphDatabase

SEP = "；"

QUERY = """
MATCH (di:DrugInterference)

CALL {
  WITH di
  OPTIONAL MATCH (di)-[r:knowledge_source]-(ks:KnowSources)
  WHERE coalesce(r.rel_type, 'obj') IN ['obj', 'role']
  RETURN
    collect(DISTINCT coalesce(ks.source_name, ks.dis_name, '')) AS source_name,
    ['FDA'] AS source_type,
    collect(DISTINCT coalesce(ks.source_identifier, '')) AS source_identifier,
    collect(DISTINCT coalesce(ks.source_identifier_type, '')) AS source_identifier_type
}

CALL {
  WITH di
  OPTIONAL MATCH (di)-[r:subject]->(s:Subject)
  WHERE coalesce(r.rel_type, 'obj') IN ['obj', 'role']
  RETURN
    collect(DISTINCT coalesce(s.subject_type, '')) AS subject_type,
    collect(DISTINCT coalesce(s.gender, '')) AS gender,
    collect(DISTINCT coalesce(toString(s.age), '')) AS age,
    collect(DISTINCT coalesce(s.diseases, '')) AS disease
}

CALL {
  WITH di
  OPTIONAL MATCH (di)-[r:interference_drug]->(d:Drug)
  WHERE coalesce(r.rel_type, 'obj') IN ['obj', 'role']
  RETURN
    collect(DISTINCT coalesce(d.generic_name, '')) AS drug_generic_name,
    collect(DISTINCT coalesce(d.active_moiety_name, '')) AS active_ingredient,
    collect(DISTINCT coalesce(d.dosage_form, '')) AS dosage_form,
    collect(DISTINCT coalesce(d.dose, '')) AS dose,
    collect(DISTINCT coalesce(d['dosage_code'], '')) AS dosage_form_code,
    collect(DISTINCT coalesce(d.atc_code, '')) AS atc_code,
    collect(DISTINCT coalesce(d.route_of_administration, '')) AS route
}

CALL {
  WITH di
  OPTIONAL MATCH (di)-[r]->(lt:LabTestItem)
  WHERE type(r) IN ['disrupted_test_item', 'disrupted_testitem'] AND coalesce(r.rel_type, 'obj') IN ['obj', 'role']
  RETURN
    collect(DISTINCT coalesce(lt.test_item_code, '')) AS test_item_code,
    collect(DISTINCT coalesce(lt.test_item_name, '')) AS test_item_name
}

CALL {
  WITH di
  OPTIONAL MATCH (di)-[r:lab_sample]->(sp:SampleType)
  WHERE coalesce(r.rel_type, 'obj') IN ['obj', 'role']
  RETURN collect(DISTINCT coalesce(sp.sample_type, '')) AS sample_type
}

CALL {
  WITH di
  OPTIONAL MATCH (di)-[r:test_method]->(tm:LabTestMethod)
  WHERE coalesce(r.rel_type, 'obj') IN ['obj', 'role']
  RETURN collect(DISTINCT coalesce(tm.method_name, '')) AS test_method
}

CALL {
  WITH di
  OPTIONAL MATCH (di)-[r:test_system]->(ts:TestSystem)
  WHERE coalesce(r.rel_type, 'obj') IN ['obj', 'role']
  RETURN
    collect(DISTINCT coalesce(ts.equipment_manufacturer, '')) AS test_equipment,
    collect(DISTINCT coalesce(ts.reagent_manufacturer, '')) AS reagent_manufacturer
}

CALL {
  WITH di
  OPTIONAL MATCH (di)-[r:interference_desc]->(dc:Desc)
  WHERE coalesce(r.rel_type, 'obj') IN ['obj', 'role']
  RETURN collect(DISTINCT coalesce(dc.descInfo, '')) AS desc_info
}

CALL {
  WITH di
  OPTIONAL MATCH (di)-[r2:source_text]-(tx:TextNode)
  WHERE coalesce(r2.rel_type, 'obj') IN ['obj', 'role']
  RETURN collect(DISTINCT coalesce(tx.text, '')) AS source_text
}

RETURN
  source_name,
  source_type,
  source_identifier,
  source_identifier_type,
  subject_type,
  gender,
  age,
  disease,
  drug_generic_name,
  active_ingredient,
  dosage_form,
  dose,
  dosage_form_code,
  atc_code,
  route,
  coalesce(di.nature, '') AS interference_nature,
  coalesce(di.direction_strength, '') AS interference_direction_strength,
  coalesce(di.effective_time, '') AS interference_onset_time,
  coalesce(di.duration, '') AS interference_duration,
  coalesce(di.duration_discontinuation, '') AS post_stop_duration,
  coalesce(di.measure_reduce, '') AS mitigation_measures,
  test_item_code,
  test_item_name,
  sample_type,
  test_method,
  test_equipment,
  reagent_manufacturer,
  desc_info,
  source_text
"""

FIELD_ALIASES: Dict[str, List[str]] = {
    "source_name": ["知识源名称", "source_name"],
    "source_type": ["知识源类型", "source_type"],
    "source_identifier_type": ["知识源唯一标识类型", "唯一标识类型", "source_identifier_type"],
    "source_identifier": ["知识源唯一标识", "唯一标识", "source_identifier"],
    "subject_type": ["受试者类型", "subject_type"],
    "gender": ["性别", "gender"],
    "age": ["年龄", "age"],
    "disease": ["患者疾病", "受试者疾病", "disease"],
    "drug_generic_name": ["药物通用名称", "药品通用名", "药品名称", "drug_generic_name"],
    "active_ingredient": ["活性成分", "active_ingredient"],
    "dosage_form": ["剂型", "dosage_form"],
    "dose": ["剂量", "dose"],
    "dosage_form_code": ["剂型码", "dosage_form_code"],
    "atc_code": ["ATC编码", "atc_code"],
    "route": ["给药途径", "route"],
    "interference_nature": ["干扰的性质", "interference_nature"],
    "interference_direction_strength": ["干扰的方向和强度", "interference_direction_strength"],
    "interference_onset_time": ["干扰的起效时间", "interference_onset_time"],
    "interference_duration": ["干扰的持续时间", "interference_duration"],
    "post_stop_duration": ["停药后干扰的持续时间", "post_stop_duration"],
    "mitigation_measures": ["减免药物干扰的措施", "mitigation_measures"],
    "test_item_code": ["检验项目编码", "test_item_code"],
    "test_item_name": ["受药物干扰的检测项目名称", "检验项目名称", "test_item_name"],
    "sample_type": ["样本类型", "sample_type"],
    "test_method": ["检测方法", "检测方法名称或原理", "test_method"],
    "test_equipment": ["检测设备", "检测设备（厂商及型号）", "test_equipment"],
    "reagent_manufacturer": ["检测试剂厂商", "检测试剂厂家", "试剂厂家", "reagent_manufacturer"],
    "desc_info": ["描述信息", "desc_info"],
    "source_text": ["来源文本", "source_text"],
}


def normalize(text: str) -> str:
    return text.strip().lower().replace(" ", "")


def dedup_join(value) -> str:
    if isinstance(value, list):
        out = []
        seen = set()
        for item in value:
            s = "" if item is None else str(item).strip()
            if s and s not in seen:
                seen.add(s)
                out.append(s)
        return SEP.join(out)
    if value is None:
        return ""
    return str(value).strip()


def build_field_to_template(template_cols: List[str]) -> Dict[str, str]:
    used = set()
    normalized_cols = {col: normalize(col) for col in template_cols}
    mapping: Dict[str, str] = {}

    for field, aliases in FIELD_ALIASES.items():
        found = None
        for alias in aliases:
            n_alias = normalize(alias)
            for col, n_col in normalized_cols.items():
                if col in used:
                    continue
                if n_col == n_alias:
                    found = col
                    break
            if found:
                break
        if found is None:
            for alias in aliases:
                n_alias = normalize(alias)
                for col, n_col in normalized_cols.items():
                    if col in used:
                        continue
                    if n_alias in n_col or n_col in n_alias:
                        found = col
                        break
                if found:
                    break
        if found:
            mapping[field] = found
            used.add(found)
    return mapping


def as_text(value) -> str:
    if value is None:
        return ""
    return str(value).strip()


def export_data(uri: str, username: str, password: str, database: str, template_path: Path, output_path: Path) -> None:
    # FDA template uses merged title row + actual field row (row 2).
    template_all = pd.read_excel(template_path, header=None)
    if len(template_all) < 2:
        raise ValueError(f"模板文件没有表头: {template_path}")
    row1 = [as_text(v) for v in template_all.iloc[0].tolist()]
    row2 = [as_text(v) for v in template_all.iloc[1].tolist()]

    template_cols = row2
    if not any(template_cols):
        raise ValueError(f"模板第二行没有字段名: {template_path}")

    driver = GraphDatabase.driver(uri, auth=(username, password))
    try:
        with driver.session(database=database) as session:
            data = session.run(QUERY).data()
    finally:
        driver.close()

    raw_df = pd.DataFrame(data)
    if not raw_df.empty:
        for col in raw_df.columns:
            raw_df[col] = raw_df[col].apply(dedup_join)

    output_df = pd.DataFrame("", index=range(len(raw_df)), columns=template_cols)
    if not raw_df.empty:
        named_cols = [c for c in template_cols if c]
        field_to_template = build_field_to_template(named_cols)
        for field, target_col in field_to_template.items():
            if field in raw_df.columns:
                output_df[target_col] = raw_df[field]

    output_df = output_df.fillna("")

    # Keep two-row template header text, then append exported rows.
    header_df = pd.DataFrame([row1, row2], columns=template_cols)
    final_df = pd.concat([header_df, output_df], ignore_index=True)
    final_df.to_excel(output_path, index=False, header=False)

    print(f"template: {template_path}")
    print(f"output:   {output_path}")
    print(f"rows:     {len(output_df)}")

    mapped_fields = build_field_to_template([c for c in template_cols if c])
    missing_fields = sorted([f for f in FIELD_ALIASES.keys() if f not in mapped_fields])
    if missing_fields:
        print("unmapped standard fields:")
        print("  " + ", ".join(missing_fields))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export Neo4j DrugInterference graph into fixed-column FDA Excel template.")
    parser.add_argument("--uri", default="bolt://localhost:7687")
    parser.add_argument("--username", default="neo4j")
    parser.add_argument("--password", default="1")
    parser.add_argument("--database", default="neo4j")
    parser.add_argument("--template", default="FDA数据.xlsx")
    parser.add_argument("--output", default="FDA数据_导出结果.xlsx")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    base_dir = Path(__file__).resolve().parent
    template_path = (base_dir / args.template).resolve()
    output_path = (base_dir / args.output).resolve()

    if not template_path.exists():
        raise FileNotFoundError(f"模板文件不存在: {template_path}")

    export_data(
        uri=args.uri,
        username=args.username,
        password=args.password,
        database=args.database,
        template_path=template_path,
        output_path=output_path,
    )


if __name__ == "__main__":
    main()

