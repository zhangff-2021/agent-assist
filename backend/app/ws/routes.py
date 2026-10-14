"""
ws/routes.py - WebSocket 路由
- /ws/funasr/{role}：生产 FunASR 推流（mock 16kHz PCM）
- /ws/transcript/{role}：开发 / 测试用 text 推送（JSON），is_final 触发推荐
- /ws/assistant：前端订阅 AI 事件
对应 v2.1 设计文档 §4.2
"""
from __future__ import annotations
import asyncio
import json
import logging
import time
from typing import Set, Optional, List, Dict, Tuple
from fastapi import APIRouter, FastAPI, WebSocket, WebSocketDisconnect

logger = logging.getLogger(__name__)
router = APIRouter(tags=["websocket"])

# 活跃的 assistant WS 连接（按 tenant_id + seatNumber 索引）
_assistant_connections: Dict[Tuple[str, str], Set[WebSocket]] = {}
_call_connections: Dict[Tuple[str, str], Dict[str, str]] = {}
_session_routes: Dict[str, Tuple[str, str, str]] = {}

# ===== Greeting 过滤器：跳过无意义的 RAG =====
_GREETING_PHRASES: set = {
    # 语气词 / 叹词
    "嗯", "嗯嗯", "嗯哼", "啊", "啊嗯", "哦", "哦哦", "噢", "噢噢",
    "哈", "哈哈", "哈哈哈", "哈哈哈哈",
    "喂", "喂喂", "喂你好",
    # 寒暄 / 确认
    "好", "好的", "好哒", "好嘞", "好滴", "好勒",
    "是", "是的", "对", "对啊", "对呀", "对对", "对对对",
    "嗯嗯嗯", "哦哦哦", "好的好的",
    # 致谢 / 致歉
    "谢谢", "谢谢啊", "谢谢啦", "谢谢您", "感谢", "感谢啊",
    "不好意思", "抱歉", "对不起",
    # 常用确认语
    "知道了", "了解", "了解了解", "明白", "明白明白",
    "稍等", "等一下", "等会儿",
    # 结束语（太短不值得 RAG）
    "拜", "拜拜", "再见", "下次见",
}

def _is_greeting(text: str) -> bool:
    """判断文本是否为无意义寒暄句，RAG 可跳过"""
    import re
    if not text or not text.strip():
        return True
    cleaned = re.sub(r'[，。！？、,.!?~]+$', '', text.strip().rstrip('。！？,?!~'))
    cleaned = cleaned.strip()
    if not cleaned or len(cleaned) <= 2:
        return True
    # ASR 常把“喂”重复识别为“喂喂喂”，统一视为无意义寒暄。
    if re.fullmatch(r"喂+", cleaned):
        return True
    return cleaned in _GREETING_PHRASES


def set_recommender(app: FastAPI, recommender) -> None:
    """把 RecommendationService 实例绑到 app.state（启动时调用）"""
    app.state.recommender = recommender


def get_recommender(app: FastAPI):
    return getattr(app.state, "recommender", None)


# ============================================================
# 1. FunASR 推流（生产，binary PCM）
# ============================================================


async def _authenticate_call(websocket: WebSocket) -> Tuple[bool, str, Dict[str, str]]:
    """Consume and validate the mandatory first auth frame for the new protocol."""
    try:
        raw = await asyncio.wait_for(websocket.receive_text(), timeout=10.0)
        message = json.loads(raw)
    except asyncio.TimeoutError:
        await _send_auth_error(websocket, 2001, "auth message timeout")
        return False, "timeout", {}
    except (json.JSONDecodeError, TypeError):
        await _send_auth_error(websocket, 2002, "first message must be valid JSON auth")
        return False, "invalid_json", {}
    except WebSocketDisconnect:
        return False, "disconnected", {}

    metadata = message.get("metadata") if isinstance(message, dict) else None
    required = ("tenant_id", "call_id", "seatNumber", "session_id", "channelNumber")
    if message.get("type") != "auth" or not isinstance(metadata, dict):
        await _send_auth_error(websocket, 2003, "first message must be auth with metadata")
        return False, "invalid_auth", {}
    missing = [name for name in required if not str(metadata.get(name, "")).strip()]
    if not str(message.get("token", "")).strip():
        missing.insert(0, "token")
    if missing:
        await _send_auth_error(websocket, 2004, "missing required fields: " + ", ".join(missing))
        return False, "missing_fields", {}

    from app.core.config import settings
    expected = settings.agent_assist_api_key.strip()
    if expected and message["token"] != expected:
        logger.warning("[ws/auth] rejected tenant=%s call=%s session=%s reason=invalid_token",
                       metadata.get("tenant_id"), metadata.get("call_id"), metadata.get("session_id"))
        await _send_auth_error(websocket, 2005, "invalid token")
        return False, "invalid_token", {}

    auth_meta = {name: str(metadata[name]).strip() for name in required}
    token_value = str(message["token"])
    masked_token = token_value[:6] + "..." + token_value[-4:] if len(token_value) > 10 else "***"
    logger.info("[ws/auth] success payload=%s", json.dumps({
        "type": message["type"], "token": masked_token, "metadata": auth_meta
    }, ensure_ascii=False))
    await websocket.send_json({
        "type": "auth_ok",
        "tenant": {"tenant_id": auth_meta["tenant_id"]},
    })
    return True, "", auth_meta


async def _send_auth_error(websocket: WebSocket, code: int, message: str) -> None:
    try:
        await websocket.send_json({"type": "error", "error": {"code": code, "message": message}})
    finally:
        await websocket.close(code=1008, reason=message)


@router.websocket("/ws/agent-assist/call/{role}")
async def agent_assist_call_endpoint(websocket: WebSocket, role: str):
    await _funasr_endpoint(websocket, role)


async def _funasr_endpoint(websocket: WebSocket, role: str):
    """FunASR 推流端点（生产 PCM 流 / mock 模式可切）
    role: agent / customer
    接收 PCM 数据（16kHz/16bit/mono/100ms 切片）
    mock 模式（?mock=1, 默认）：
      - 每 1 个 chunk 推 ASR_TEXT_UPDATE（interim, 假文本）
      - 每 10 chunks（≈1s 音频）触发 ASR_TEXT_FINAL + recommend
    真模式（?mock=0）：调 dashscope SDK 的 Recognition 流式接口（paraformer-realtime-v1）
      - 每收到 partial event 推 ASR_TEXT_UPDATE
      - 句末 (is_final) 触发 recommend
    """
    if role not in {"agent", "customer"}:
        await websocket.close(code=1008, reason="invalid role")
        return
    await websocket.accept()
    ok, auth_error, auth_meta = await _authenticate_call(websocket)
    if not ok:
        return
    tenant_id = auth_meta["tenant_id"]
    call_id = auth_meta["call_id"]
    session_id = auth_meta["session_id"]
    key = (tenant_id, call_id)
    existing_entry = _call_connections.get(key, {})
    existing_seat = existing_entry.get("seat_number")
    if existing_seat and existing_seat != auth_meta["seatNumber"]:
        await _send_auth_error(websocket, 4005, "seatNumber mismatch for call")
        return
    existing = existing_entry.get(role)
    if existing and existing != session_id:
        await _send_auth_error(websocket, 2006, f"role already connected: {role}")
        return
    call_entry = _call_connections.setdefault(key, {})
    call_entry["seat_number"] = auth_meta["seatNumber"]
    call_entry[role] = session_id
    _session_routes[session_id] = (tenant_id, auth_meta["seatNumber"], call_id)
    logger.info("[ws/agent-assist/call/%s] authenticated tenant=%s call=%s session=%s paired=%s",
                role, tenant_id, call_id, session_id, sorted(_call_connections[key]))
    mock_mode = False  # DEBUG: always use real ASR
    logger.info(f"[ws/agent-assist/call/{role}] connected, tenant={tenant_id} call={call_id} session={session_id}, mock={mock_mode}")
    chunk_count = 0
    total_bytes = 0
    seq_counter = 0
    final_every_n = 10

    # 真 ASR 模式：启动 dashscope SDK Recognition
    recog = None
    if not mock_mode:
        try:
            import asyncio as _aio
            from dashscope.audio.asr import Recognition, RecognitionCallback, RecognitionResult
            import dashscope
            from app.core.config import settings as _settings
            if not _settings.dashscope_api_key:
                logger.error("[ws/funasr] DASHSCOPE_API_KEY not set, fall back to mock")
                mock_mode = True
            else:
                dashscope.api_key = _settings.dashscope_api_key
                # 用 paraformer-realtime-v1（已 probe 验证可用）
                recog_model = _settings.funasr_model or "paraformer-realtime-v1"
                loop = _aio.get_event_loop()
                recog_results: List[dict] = []
                recog_done = _aio.Event()

                class _RealASRCallback(RecognitionCallback):
                    def on_open(_self):
                        logger.info(f"[ws/funasr] dashscope ASR opened, model={recog_model}")
                    def on_event(_self, result: RecognitionResult):
                        try:
                            sent = result.get_sentence()
                            if sent and isinstance(sent, dict):
                                text = sent.get("text", "")
                                # ASR 句末标志：sentence.end_time > 0（防御 None）
                                end_time = sent.get("end_time") or 0
                                is_final = end_time > 0
                                recog_results.append({"text": text, "is_final": is_final, "end_time": end_time})
                        except Exception as e:
                            logger.warning(f"[ws/funasr] ASR event parse failed: {e}")
                    def on_complete(_self):
                        logger.info("[ws/funasr] dashscope ASR complete")
                        recog_done.set()
                    def on_error(_self, result):
                        msg = getattr(result, "message", "?")
                        logger.error(f"[ws/funasr] ASR error: {msg}")
                        recog_done.set()
                    def on_close(_self):
                        logger.info("[ws/funasr] dashscope ASR closed")

                recog = Recognition(
                    model=recog_model,
                    callback=_RealASRCallback(),
                    format="pcm",
                    sample_rate=16000,
                )
                logger.info(f"[ws/funasr] dashscope ASR opened, model={recog_model}")
                recog.start()
                logger.info(f"[ws/funasr] dashscope ASR started, model={recog_model}")
        except Exception as e:
            logger.exception(f"[ws/funasr] init real ASR failed, fall back to mock: {e}")
            recog = None
            mock_mode = True

    logger.info(f"[ws/agent-assist/call/{role}] audio stream ready session={session_id} mock={mock_mode}")
    try:
        while True:
            # Unified receive() — TEXT metadata + BINARY PCM in one call
            try:
                msg = await websocket.receive()
            except WebSocketDisconnect:
                raise
            except Exception as e:
                logger.exception(f"[ws/funasr/{role}] error: {e}")
                break
            if msg["type"] in ("websocket.disconnect", "websocket.close"):
                break
            if "text" in msg:
                raw = msg.get("text", "").encode("utf-8") if isinstance(msg.get("text", ""), str) else msg.get("text", b"")
            elif "bytes" in msg:
                raw = msg.get("bytes", b"")
            else:
                continue
            data = raw
            chunk_count += 1
            total_bytes += len(data)
            if chunk_count % 20 == 0:
                logger.debug(f"[ws/funasr/{role}] recv {chunk_count} chunks, {total_bytes} bytes")

            if mock_mode:
                pass  # mock disabled
                if chunk_count % final_every_n == 0:
                    seq_counter += 1
                    mock_text = _mock_utterance(role, seq_counter)
                    from app.core.config import settings as _settings
                    if _settings.funasr_mock_delay > 0:
                        await asyncio.sleep(_settings.funasr_mock_delay)
                    pass  # mock disabled
            else:
                # 真 ASR：把 PCM 帧推给 dashscope SDK
                if recog is not None:
                    try:
                        recog.send_audio_frame(data)
                    except Exception as e:
                        logger.warning(f"[ws/funasr] send_audio_frame failed: {e}")
                    # 短暂等 SDK 回调入队 + 给前端推 ASR 状态
                    await asyncio.sleep(0)
                    # 收队列里的事件
                    while recog_results:
                        ev = recog_results.pop(0)
                        text = ev["text"]
                        is_final = ev["is_final"]
                        seq_counter += 1
                        if text:
                            await _broadcast_asr_update(
                                session_id, role, text, is_final=is_final, seq=seq_counter
                            )
                            # Speculate only on retrieval; final text owns generation/publication.
                            if not is_final and len(text) >= 8 and not _is_greeting(text):
                                recommender = get_recommender(websocket.app)
                                if recommender is not None:
                                    recommender.prefetch(session_id, text, role)
                            if is_final:
                                logger.info(f"[ws/funasr] VAD finalize (session={session_id}, role={role}): {repr(text)}")
                                await _handle_final_transcript(
                                    session_id=session_id, role=role, text=text, seq=seq_counter, app=websocket.app,
                                )
    except WebSocketDisconnect:
        logger.info(f"[ws/funasr/{role}] disconnected, session={session_id}, chunks={chunk_count}, bytes={total_bytes}")
    except Exception as e:
        logger.exception(f"[ws/funasr/{role}] error: {e}")
    finally:
        if tenant_id and call_id:
            paired = _call_connections.get((tenant_id, call_id))
            if paired is not None:
                paired.pop(role, None)
                if not paired:
                    _call_connections.pop((tenant_id, call_id), None)
            _session_routes.pop(session_id, None)
        if recog is not None:
            try:
                recog.stop()
            except Exception:
                pass


# ===== mock 模拟话术 =====
# 每 10 chunk（≈1s 音频）推一条 final，按 role 切换：customer 说模板能命中的话
_MOCK_CUSTOMER_LINES = [
    # INT-CAR-001 命中
    "我车刚才被追尾了",
    "对方全责但是人没事现在怎么办",
    "我需要报案",
    # 模板未命中
    "请问贵司的偿付能力充足率是多少",
    "我买了多份保单理赔时怎么抵扣免赔额",
    # INT-LIFE-018 命中
    "犹豫期外退保会有什么损失",
    # INT-GEN-022 命中
    "我对处理结果不满意要投诉",
    # 模板未命中
    "保险标的转让需要通知保险公司吗",
    "代位求偿权是什么意思",
    "保险合同的成立与生效有什么区别",
]
_MOCK_AGENT_LINES = [
    "您好请问事故发生在什么时间",
    "请问对方车辆信息方便说一下吗",
    "我已经帮您记录了请问还有其他问题吗",
    "请问需要转接人工客服吗",
    "好的我帮您查询一下",
]


def _mock_utterance(role: str, seq: int) -> str:
    if role == "customer":
        return _MOCK_CUSTOMER_LINES[(seq - 1) % len(_MOCK_CUSTOMER_LINES)]
    return _MOCK_AGENT_LINES[(seq - 1) % len(_MOCK_AGENT_LINES)]


# ============================================================
# 2. Transcript 推送（开发 / 测试用，text JSON）
# ============================================================


@router.websocket("/ws/transcript/{role}")
async def transcript_endpoint(websocket: WebSocket, role: str):
    """
    文本转写推送端点（开发 / 测试 / 上游 ASR 桥接用）
    接收 JSON：
      {
        "session_id": "...",
        "text": "...",
        "is_final": true,
        "seq": 1
      }
    is_final=true 时触发 RecommendationService，并把结果广播给 /ws/assistant
    """
    await websocket.accept()
    route_tenant = websocket.query_params.get("tenant_id", "").strip()
    route_seat = websocket.query_params.get("seatNumber", "").strip()
    logger.info(f"[ws/transcript/{role}] connected")
    seq_counter = 0
    try:
        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                await websocket.send_json({"error": "invalid json"})
                continue
            session_id = msg.get("session_id") or "unknown"
            if route_tenant and route_seat:
                _session_routes.setdefault(session_id, (route_tenant, route_seat, msg.get("call_id", session_id)))
            text = msg.get("text", "")
            is_final = bool(msg.get("is_final", False))
            seq = int(msg.get("seq", seq_counter + 1))
            seq_counter = seq

            # 1) 推 ASR 事件（interim/final 都推）
            await _broadcast_asr_update(session_id, role, text, is_final=is_final, seq=seq)

            # 2) is_final 时触发推荐
            if is_final and text:
                await _handle_final_transcript(
                    session_id=session_id,
                    role=role,
                    text=text,
                    seq=seq,
                    app=websocket.app,
                )
    except WebSocketDisconnect:
        logger.info(f"[ws/transcript/{role}] disconnected")
    except Exception as e:
        logger.exception(f"[ws/transcript/{role}] error: {e}")


# ============================================================
# 3. Assistant 事件订阅（前端）
# ============================================================


@router.websocket("/ws/assistant")
async def assistant_endpoint(websocket: WebSocket):
    """AI 事件推送端点（前端订阅）"""
    await websocket.accept()
    try:
        raw = await asyncio.wait_for(websocket.receive_text(), timeout=10.0)
        auth = json.loads(raw)
    except asyncio.TimeoutError:
        await _send_auth_error(websocket, 2001, "assistant auth timeout")
        return
    except (json.JSONDecodeError, TypeError):
        await _send_auth_error(websocket, 2002, "first message must be valid JSON auth")
        return
    except WebSocketDisconnect:
        return

    if not isinstance(auth, dict) or auth.get("type") != "auth":
        await _send_auth_error(websocket, 2003, "first message must be type=auth JSON")
        return

    tenant_id = str(auth.get("tenant_id", "")).strip()
    seat_number = str(auth.get("seat_number", "")).strip()
    token = str(auth.get("token", "")).strip()
    password = str(auth.get("password", "")).strip()
    from app.core.config import settings
    expected_token = settings.agent_assist_api_key.strip()
    expected_password = settings.agent_assist_password.strip()

    def mask(value: str) -> str:
        return value[:6] + "..." + value[-4:] if len(value) > 10 else ("<empty>" if not value else "***")

    logger.info(
        "[ws/assistant] auth attempt tenant=%s seat_number=%s token=%s password_present=%s password_configured=%s token_configured=%s expected_token=%s",
        tenant_id or "<empty>",
        seat_number or "<empty>",
        mask(token),
        bool(password),
        bool(expected_password),
        bool(expected_token),
        mask(expected_token),
    )

    reject_reason = None
    if not tenant_id or not seat_number or not token or not password:
        reject_reason = "missing tenant_id/seat_number/token/password"
    elif not expected_token:
        reject_reason = "server_token_not_configured"
    elif token != expected_token:
        reject_reason = "invalid_token"
    elif expected_password and password != expected_password:
        reject_reason = "invalid_password"

    if reject_reason:
        logger.warning(
            "[ws/assistant] auth rejected tenant=%s seat_number=%s reason=%s received_token=%s expected_token=%s",
            tenant_id or "<empty>",
            seat_number or "<empty>",
            reject_reason,
            mask(token),
            mask(expected_token),
        )
        await _send_auth_error(websocket, 2000, "invalid assistant credentials")
        return
    route_key = (tenant_id, seat_number)
    _assistant_connections.setdefault(route_key, set()).add(websocket)
    logger.info("[ws/assistant] auth success tenant=%s seat_number=%s", tenant_id, seat_number)
    await websocket.send_json({"type": "auth_ok", "tenant": {"tenant_id": tenant_id}})
    try:
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        logger.info("[ws/assistant] disconnected tenant=%s seatNumber=%s", tenant_id, seat_number)
    finally:
        connections = _assistant_connections.get(route_key)
        if connections is not None:
            connections.discard(websocket)
            if not connections:
                del _assistant_connections[route_key]


# ============================================================
# 内部 helper
# ============================================================


async def _broadcast_asr_update(
    session_id: str, role: str, text: str, is_final: bool, seq: Optional[int] = None
) -> None:
    """向指定 session 的所有 assistant 订阅者广播 ASR_TEXT_UPDATE/FINAL"""
    connections = _connections_for_session(session_id)
    if not connections:
        return
    event_type = "ASR_TEXT_FINAL" if is_final else "ASR_TEXT_UPDATE"
    event = {
        "event_type": event_type,
        "session_id": session_id,
        "timestamp": int(time.time() * 1000),
        "data": {
            "role": role,
            "seq": seq if seq is not None else int(time.time() * 1000) % 100000,
            "content": text,
            "is_final": is_final,
        },
    }
    for ws in list(connections):
        try:
            await ws.send_json(event)
        except Exception:
            connections.discard(ws)


async def _handle_final_transcript(
    session_id: str, role: str, text: str, seq: int, app
) -> None:
    """final 转写 → 调 RecommendationService → 推 ASSISTANT_RECOMMENDATION"""
    # 坐席通道只负责 ASR。推荐链路只由客户侧语音触发，避免同一通话
    # 中坐席复述客户问题时再次触发模板/RAG/LLM。
    if str(role).lower() != "customer":
        logger.info(
            f"[transcript] recommendation skip for role={role!r}, "
            f"session={session_id}, seq={seq}"
        )
        return

    # ===== Greeting 过滤：纯寒暄句跳过 RAG =====
    if _is_greeting(text):
        logger.info(f"[transcript] greeting skip: {repr(text)}")
        return

    recommender = get_recommender(app)
    if recommender is None:
        logger.warning("[transcript] no recommender bound; skip recommendation")
        return

    try:
        route = _session_routes.get(session_id)
        tenant_id, seat_number, call_id = route if route else ("", "", "")
        outcome = await recommender.recommend(
            session_id=session_id, query=text, seq=seq, role=role,
            tenant_id=tenant_id, seat_number=seat_number, call_id=call_id,
        )
    except Exception as e:
        logger.exception(f"[transcript] recommend failed: {e}")
        return

    if outcome.source == "template":
        # 模板命中：同步落 interaction_log（与 RAG 路径对称）+ 推 WS
        from app.db.database import AsyncSessionLocal
        from app.services.assistant.template_reply import TemplateReplyProvider
        try:
            async with AsyncSessionLocal() as db:
                await TemplateReplyProvider.persist_template_log(
                    db=db,
                    session_id=session_id,
                    query=text,
                    seq=seq,
                    role=role,
                    rec=outcome.recommendation,
                )
        except Exception as e:
            logger.exception(f"[transcript] template log persist failed: {e}")
        await _broadcast_recommendation(session_id, outcome.recommendation)
    else:
        # rag：异步路径，让 RAG worker 通过 _broadcast_recommendation 推送
        logger.info(
            f"[transcript] template miss → RAG task {outcome.rag_task_id} for session={session_id}"
        )
        # 可选：先推一个"思考中"占位
        await _broadcast_event(
            session_id,
            {
                "event_type": "ASSISTANT_THINKING",
                "session_id": session_id,
                "timestamp": int(time.time() * 1000),
                "data": {
                    "rag_task_id": outcome.rag_task_id,
                    "query": text,
                    "seq": seq,
                },
            },
        )


async def _broadcast_recommendation(session_id: str, rec) -> None:
    """推 ASSISTANT_RECOMMENDATION 给 assistant WS"""
    if rec is None:
        return
    event = {
        "event_type": "ASSISTANT_RECOMMENDATION",
        "session_id": session_id,
        "timestamp": int(time.time() * 1000),
        "data": {
            "intent_id": rec.intent_id,
            "intent_name": rec.intent_name,
            "category": rec.category,
            "priority": rec.priority,
            "matched_keyword": rec.matched_keyword,
            "suggested_reply": rec.suggested_reply,
            "template_script": rec.template_script,
            "knowledge_card": rec.knowledge_card,
            "knowledge_refs": rec.knowledge_refs,
            "source": rec.source,
            "latency_ms": rec.latency_ms,
        },
    }
    await _broadcast_event(session_id, event)


async def _broadcast_recommendation_partial(
    session_id: str,
    task_id: str,
    seq: int,
    delta: str,
    is_final: bool = False,
) -> None:
    """
    推 ASSISTANT_RECOMMENDATION_PARTIAL 给 assistant WS（v6 流式 generate）

    payload 设计与 ASR partial 对齐：
      - delta: 本次增量 token（前端自己拼累积，与 ASR partial 一致）
      - is_final: false = partial（流中）；true = 流结束（仅做标记，不再带 delta）
    """
    event = {
        "event_type": "ASSISTANT_RECOMMENDATION_PARTIAL",
        "session_id": session_id,
        "timestamp": int(time.time() * 1000),
        "data": {
            "task_id": task_id,
            "seq": seq,
            "delta": delta,
            "is_final": is_final,
        },
    }
    await _broadcast_event(session_id, event)


async def _broadcast_event(session_id: str, event: dict) -> None:
    """推任意事件给 assistant WS 订阅者"""
    connections = _connections_for_session(session_id)
    if not connections:
        return
    for ws in list(connections):
        try:
            await ws.send_json(event)
        except Exception:
            connections.discard(ws)


def _connections_for_session(session_id: str) -> Set[WebSocket]:
    route = _session_routes.get(session_id)
    if route is None:
        return set()
    return _assistant_connections.get((route[0], route[1]), set())
