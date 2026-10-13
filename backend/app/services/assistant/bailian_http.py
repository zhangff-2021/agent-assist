"""
bailian_http.py - 阿里云百炼 RAG 底层 API 同步 HTTP 工具

用 urllib 直接调 https://{workspace_id}.cn-beijing.maas.aliyuncs.com 域名，
鉴权用 Bearer {DASHSCOPE_API_KEY}（新版路线，不需要阿里云 SDK 和 AccessKey）。

API 路径（参考官方文档 2025）：
- POST /api/v1/connector/dash/applyFileUploadLease  申请上传租约
- POST /api/v1/connector/dash/addFile             注册文件到百炼（触发解析）
- POST /api/v1/indices/rag/index/create_v2        一步建库（pipelineId + ingestionId）
- GET  /api/v1/indices/rag/index_job/status        轮询 ingestion 状态
- POST /api/v1/indices/rag/index/retrieve          检索（直接传 index_id，不需要 agent_id）
- POST /api/v1/indices/rag/index/delete            删除 index
"""

from __future__ import annotations
import hashlib
import json
import logging
import os
import time
import urllib.error
import urllib.request
from typing import Any, Optional, List, Dict, Set, Tuple

logger = logging.getLogger(__name__)

BASE = "https://{workspace_id}.cn-beijing.maas.aliyuncs.com"


def _url(workspace_id: str, path: str) -> str:
    return BASE.format(workspace_id=workspace_id) + path


def _req(
    method: str,
    url: str,
    api_key: str,
    body: Optional[dict] = None,
    timeout: float = 30.0,
) -> dict:
    """发请求 + 解析 JSON；非 2xx 抛 RuntimeError"""
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"HTTP {e.code} {method} {url}: {body}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"URLError {method} {url}: {e}") from e
    # 业务错误（HTTP 200 但 status 字段失败）
    if isinstance(payload, dict):
        code = payload.get("code", "")
        if code and code not in ("Success", "success", ""):
            raise RuntimeError(
                f"业务错误 {method} {url}: code={code} msg={payload.get('message', '')}"
            )
    return payload


# ===== 文件上传流程 =====


def _md5_of_file(path: str) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(4096), b""):
            h.update(chunk)
    return h.hexdigest()


def apply_file_upload_lease(api_key: str, workspace_id: str, file_path: str) -> dict:
    """申请文件上传租约，返回 {"lease_id": ..., "param": {...}}"""
    file_name = os.path.basename(file_path)
    file_md5 = _md5_of_file(file_path)
    file_size = os.path.getsize(file_path)
    body = {
        "category": "default",
        "fileName": file_name,
        "sizeBytes": str(file_size),
        "contentMd5": file_md5,
    }
    resp = _req("POST", _url(workspace_id, "/api/v1/connector/dash/applyFileUploadLease"), api_key, body)
    data = resp.get("data") or {}
    lease_id = data.get("leaseId") or data.get("fileUploadLeaseId")
    param = data.get("param") or {}
    if not lease_id or not param.get("url"):
        raise RuntimeError(f"applyFileUploadLease 响应异常: {resp}")
    return {"lease_id": lease_id, "param": param}


def upload_to_signed_url(param: dict, file_path: str) -> None:
    """PUT 文件到租约给的预签名 URL"""
    url = param["url"]
    headers = param.get("headers") or {}
    method = param.get("method", "PUT").upper()
    with open(file_path, "rb") as f:
        body = f.read()
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as resp:
        if resp.status not in (200, 201, 204):
            raise RuntimeError(f"upload HTTP {resp.status}")


def add_file(api_key: str, workspace_id: str, lease_id: str) -> str:
    """注册文件到百炼，返回 file_id"""
    body = {
        "leaseId": lease_id,
        "category": "default",
        "categoryType": "UNSTRUCTURED",
        "parser": "AUTO_SELECT",  # 文档说新版的 parser 用 AUTO_SELECT
    }
    resp = _req("POST", _url(workspace_id, "/api/v1/connector/dash/addFile"), api_key, body)
    file_id = (resp.get("data") or {}).get("fileId")
    if not file_id:
        raise RuntimeError(f"addFile 响应缺 fileId: {resp}")
    return file_id


# ===== 建库（一步）=====


def create_index_v2(
    api_key: str, workspace_id: str, name: str, file_ids: List[str]
) -> Tuple[str, str]:
    """建库 + 导入文档，返回 (pipelineId, ingestionId)"""
    body = {
        "name": name,
        "description": (f"保险坐席辅助知识库：{name}，{len(file_ids)} 篇文档").encode("utf-8")[:200].decode("utf-8", errors="ignore"),
        "structureType": "unstructured",
        "sinkType": "DEFAULT",
        "sourceType": "DATA_CENTER_FILE",
        "embeddingModelName": "text-embedding-v4",
        "chunkSize": 600,
        "docIds": file_ids,
        "dataSources": [{"sourceType": "DATA_CENTER_FILE"}],
    }
    resp = _req("POST", _url(workspace_id, "/api/v1/indices/rag/index/create_v2"), api_key, body, timeout=60)
    data = resp.get("data") or {}
    pipeline_id = data.get("pipelineId")
    ingestion_id = data.get("ingestionId")
    if not pipeline_id or not ingestion_id:
        raise RuntimeError(f"create_v2 响应缺 pipelineId/ingestionId: {resp}")
    return pipeline_id, ingestion_id


def poll_index_job_status(
    api_key: str,
    workspace_id: str,
    pipeline_id: str,
    job_id: str,
    max_wait_s: int = 1800,
    interval_s: float = 3.0,
) -> str:
    """轮询 ingestion 状态直到完成，返回最终状态字符串"""
    url = _url(workspace_id, "/api/v1/indices/rag/index_job/status")
    deadline = time.time() + max_wait_s
    last_status = "UNKNOWN"
    while time.time() < deadline:
        # GET 形式（文档示例）
        try:
            resp = _req(
                "GET",
                f"{url}?index_id={pipeline_id}&job_id={job_id}",
                api_key,
            )
        except RuntimeError as e:
            logger.warning(f"poll status 异常（重试中）: {e}")
            time.sleep(interval_s)
            continue
        data = resp.get("data") or {}
        last_status = data.get("ingestion_status") or data.get("status") or "UNKNOWN"
        if last_status == "COMPLETED":
            return last_status
        if last_status in ("FAILED", "CANCELLED"):
            raise RuntimeError(f"index job {last_status}: {data}")
        logger.info(f"[bailian_http] pipeline_id={pipeline_id} status={last_status}（再等 {interval_s}s）")
        time.sleep(interval_s)
    raise RuntimeError(
        f"轮询超时 {max_wait_s}s，最后状态={last_status}（pipeline_id={pipeline_id}）"
    )


# ===== 检索 =====


def retrieve_index(
    api_key: str, workspace_id: str, index_id: str, query: str, top_k: int = 5
) -> dict:
    """检索知识库，返回 {"nodes": [...], "cost_time": ...}"""
    body = {
        "index_id": index_id,
        "query": query,
        "dense_similarity_top_k": top_k,
        "sparse_similarity_top_k": top_k,
        "rerank_top_n": top_k,
    }
    resp = _req(
        "POST",
        _url(workspace_id, "/api/v1/indices/rag/index/retrieve"),
        api_key,
        body,
        timeout=15,
    )
    return resp.get("data") or {}


# ===== 删除 =====


def delete_index(api_key: str, workspace_id: str, index_id: str) -> None:
    body = {"index_id": index_id}
    _req("POST", _url(workspace_id, "/api/v1/indices/rag/index/delete"), api_key, body, timeout=30)
