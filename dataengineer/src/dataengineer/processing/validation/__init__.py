"""Task 6 — Cổng kiểm định chất lượng dữ liệu 2 mức (Bản ghi vs. Batch) trước khi nạp Warehouse (AC-07)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd

from dataengineer.processing.validation.business_rules import check_business_rules
from dataengineer.processing.validation.required_fields import check_required_fields
from dataengineer.processing.validation.schema_check import check_schema
from dataengineer.processing.validation.type_format_check import check_types_and_formats
from dataengineer.processing.validation.unique_check import check_unique_primary_key


@dataclass
class ValidationResult:
    """Kết quả chuẩn hóa của Task 6 kèm quyết định `batch_passed` (True -> được nạp, False -> đánh dấu failed)."""

    valid_df: pd.DataFrame
    invalid_df: pd.DataFrame
    rows_input: int
    rows_valid: int
    rows_invalid: int
    fail_rate: float
    fail_threshold: float
    batch_passed: bool
    batch_fail_reasons: list[str]
    reconciled: bool
    checks_summary: dict[str, Any]


def validate_dataset(
    df: pd.DataFrame,
    *,
    dataset_type: str,
    schema_cfg: dict[str, Any],
    rules_cfg: dict[str, Any],
    contract: dict[str, Any],
) -> ValidationResult:
    """Chạy tuần tự 5 lớp kiểm định (Schema -> Required -> Type/Format -> Unique PK -> Business Rules).

    Quy tắc đánh dấu batch `failed` (`docs/dataengineer-docs.md §8`):
    1. Thiếu cột bắt buộc theo `schema_cfg`.
    2. Không có bất kỳ bản ghi hợp lệ nào (`rows_valid == 0`).
    3. Tỷ lệ lỗi bản ghi vượt ngưỡng `batch_fail_threshold` (mặc định 5%).
    """
    rows_input = len(df)
    default_thresh = float((contract.get("execution_governance") or {}).get("default_batch_fail_threshold", 0.05))
    fail_threshold = float(rules_cfg.get("batch_fail_threshold", default_thresh))

    # Lớp 1: Kiểm tra Schema (lỗi mức batch — dừng ngay nếu thiếu cột bắt buộc)
    schema_res = check_schema(df, schema_cfg)
    if not schema_res["passed"]:
        reason = f"Thiếu cột bắt buộc theo schema: {schema_res['missing_columns']}"
        inv_all = df.copy()
        if not inv_all.empty:
            inv_all["_rule_violated"] = "VALIDATION_SCHEMA_MISMATCH"
            inv_all["_reject_reason"] = reason
        return ValidationResult(
            valid_df=pd.DataFrame(columns=df.columns),
            invalid_df=inv_all,
            rows_input=rows_input,
            rows_valid=0,
            rows_invalid=len(inv_all),
            fail_rate=1.0 if rows_input > 0 else 0.0,
            fail_threshold=fail_threshold,
            batch_passed=False,
            batch_fail_reasons=[reason],
            reconciled=(rows_input == len(inv_all)),
            checks_summary={"schema": schema_res},
        )

    invalid_frames: list[pd.DataFrame] = []

    # Lớp 2: Kiểm tra các trường bắt buộc (nullable: false)
    cur_df, inv_req, req_stats = check_required_fields(df, schema_cfg)
    if not inv_req.empty:
        invalid_frames.append(inv_req)

    # Lớp 3: Kiểm tra kiểu dữ liệu & định dạng
    cur_df, inv_fmt, fmt_stats = check_types_and_formats(cur_df, schema_cfg, contract)
    if not inv_fmt.empty:
        invalid_frames.append(inv_fmt)

    # Lớp 4: Kiểm tra tính duy nhất khóa chính
    pk_cols = list(schema_cfg.get("primary_key") or [])
    cur_df, inv_pk, pk_stats = check_unique_primary_key(cur_df, pk_cols)
    if not inv_pk.empty:
        invalid_frames.append(inv_pk)

    # Lớp 5: Kiểm tra quy tắc nghiệp vụ & ngưỡng hợp lý (Gate C2)
    cur_df, inv_biz, biz_stats = check_business_rules(
        cur_df,
        dataset_type=dataset_type,
        rules_cfg=rules_cfg,
        contract=contract,
    )
    if not inv_biz.empty:
        invalid_frames.append(inv_biz)

    valid_df = cur_df.reset_index(drop=True)
    invalid_df = (
        pd.concat(invalid_frames, ignore_index=True)
        if invalid_frames
        else pd.DataFrame()
    )

    rows_valid = len(valid_df)
    rows_invalid = len(invalid_df)
    fail_rate = round(rows_invalid / rows_input, 6) if rows_input > 0 else 0.0

    # Đánh giá cổng mức Batch (Batch Gate)
    batch_fail_reasons: list[str] = []
    if rows_valid == 0:
        batch_fail_reasons.append("Batch không có bản ghi hợp lệ nào (rows_valid == 0)")
    if rows_input > 0 and fail_rate > fail_threshold:
        batch_fail_reasons.append(
            f"Tỷ lệ bản ghi lỗi ({fail_rate:.2%}) vượt ngưỡng cho phép ({fail_threshold:.2%})"
        )

    return ValidationResult(
        valid_df=valid_df,
        invalid_df=invalid_df,
        rows_input=rows_input,
        rows_valid=rows_valid,
        rows_invalid=rows_invalid,
        fail_rate=fail_rate,
        fail_threshold=fail_threshold,
        batch_passed=(len(batch_fail_reasons) == 0),
        batch_fail_reasons=batch_fail_reasons,
        reconciled=(rows_input == rows_valid + rows_invalid),
        checks_summary={
            "schema": schema_res,
            "required_fields": req_stats,
            "type_format": fmt_stats,
            "unique_primary_key": pk_stats,
            "business_rules": biz_stats,
        },
    )


__all__ = [
    "ValidationResult",
    "check_business_rules",
    "check_required_fields",
    "check_schema",
    "check_types_and_formats",
    "check_unique_primary_key",
    "validate_dataset",
]
