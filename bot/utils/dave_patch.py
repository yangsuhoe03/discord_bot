"""
DAVE (Discord Audio Video Encryption) 지원 — py-cord 2.7.1 monkey-patch

Discord가 2024년부터 음성채널에 DAVE(E2EE) 프로토콜을 필수화했으나
py-cord 2.7.1은 아직 이를 지원하지 않음.
이 모듈을 임포트하면 필요한 패치가 자동으로 적용됨.

DAVE 플로우:
  IDENTIFY(max_dave_protocol_version=1)
  → SESSION_DESCRIPTION
  → DAVE_PREPARE_EPOCH       (op 24)
  → [Bot sends MLS_KEY_PACKAGE (binary op 26)]
  → MLS_EXTERNAL_SENDER      (binary op 25)
  → MLS_PROPOSALS            (binary op 27)
  → [Bot sends MLS_COMMIT_WELCOME (binary op 28)]
  → MLS_ANNOUNCE_COMMIT_TRANSITION (binary op 29) 또는 MLS_WELCOME (binary op 30)
  → DAVE_PREPARE_TRANSITION  (op 21)
  → [Bot sends DAVE_TRANSITION_READY (op 23)]
  → DAVE_EXECUTE_TRANSITION  (op 22)
  → 연결 완료 — 오디오 E2EE 암호화 활성
"""
from __future__ import annotations

import asyncio
import logging
import struct
from typing import Any

import aiohttp
import davey
import discord.gateway as _gw
import discord.voice_client as _vc
from discord.errors import ConnectionClosed

_log = logging.getLogger(__name__)

# ── DAVE opcode 상수 ────────────────────────────────────────────────────────
DAVE_PREPARE_TRANSITION = 21
DAVE_EXECUTE_TRANSITION = 22
DAVE_TRANSITION_READY = 23
DAVE_PREPARE_EPOCH = 24
DAVE_MLS_EXTERNAL_SENDER = 25
DAVE_MLS_KEY_PACKAGE = 26
DAVE_MLS_PROPOSALS = 27
DAVE_MLS_COMMIT_WELCOME = 28
DAVE_MLS_ANNOUNCE_COMMIT_TRANSITION = 29
DAVE_MLS_WELCOME = 30
DAVE_MLS_INVALID_COMMIT_WELCOME = 31

# DiscordVoiceWebSocket에 상수 등록
_DAVE_CONSTANTS = {
    "DAVE_PREPARE_TRANSITION": 21,
    "DAVE_EXECUTE_TRANSITION": 22,
    "DAVE_TRANSITION_READY": 23,
    "DAVE_PREPARE_EPOCH": 24,
    "DAVE_MLS_EXTERNAL_SENDER": 25,
    "DAVE_MLS_KEY_PACKAGE": 26,
    "DAVE_MLS_PROPOSALS": 27,
    "DAVE_MLS_COMMIT_WELCOME": 28,
    "DAVE_MLS_ANNOUNCE_COMMIT_TRANSITION": 29,
    "DAVE_MLS_WELCOME": 30,
    "DAVE_MLS_INVALID_COMMIT_WELCOME": 31,
}
for _name, _val in _DAVE_CONSTANTS.items():
    setattr(_gw.DiscordVoiceWebSocket, _name, _val)

# ── 원본 메서드 저장 ────────────────────────────────────────────────────────
_orig_identify = _gw.DiscordVoiceWebSocket.identify
_orig_poll_event = _gw.DiscordVoiceWebSocket.poll_event
_orig_received_message = _gw.DiscordVoiceWebSocket.received_message
_orig_unpack_audio = _vc.VoiceClient.unpack_audio


# ── 헬퍼: DAVE 세션 초기화 ──────────────────────────────────────────────────
def _init_dave_state(state: Any) -> None:
    """VoiceClient(state)에 DAVE 관련 속성이 없으면 초기화"""
    if not hasattr(state, "_dave_session"):
        state._dave_session = None
    if not hasattr(state, "_dave_pending_transitions"):
        state._dave_pending_transitions = {}
    if not hasattr(state, "_dave_protocol_version"):
        state._dave_protocol_version = 0


def _reinit_dave_session(state: Any) -> None:
    """DaveSession 새로 생성 또는 reinit"""
    protocol_version = getattr(state, "_dave_protocol_version", 1)
    user_id = state.user.id
    channel_id = int(state.server_id)

    existing = getattr(state, "_dave_session", None)
    if existing is not None:
        existing.reinit(
            protocol_version=protocol_version,
            user_id=user_id,
            channel_id=channel_id,
        )
        _log.debug("[DAVE] 세션 reinit: ver=%d", protocol_version)
    else:
        state._dave_session = davey.DaveSession(
            protocol_version=protocol_version,
            user_id=user_id,
            channel_id=channel_id,
        )
        _log.debug("[DAVE] 세션 신규 생성: ver=%d, user=%d, ch=%d",
                   protocol_version, user_id, channel_id)


async def _execute_dave_transition(state: Any, transition_id: int) -> None:
    """DAVE_EXECUTE_TRANSITION 처리"""
    pending: dict = getattr(state, "_dave_pending_transitions", {})
    protocol_version = pending.pop(transition_id, None)
    state._dave_pending_transitions = pending
    if protocol_version is not None:
        state._dave_protocol_version = protocol_version
        _log.debug("[DAVE] 전환 실행: id=%d → ver=%d", transition_id, protocol_version)


# ── 패치 1: identify — max_dave_protocol_version 추가 ──────────────────────
async def _patched_identify(self) -> None:
    state = self._connection
    _init_dave_state(state)

    payload = {
        "op": self.IDENTIFY,
        "d": {
            "server_id": str(state.server_id),
            "user_id": str(state.user.id),
            "session_id": state.session_id,
            "token": state.token,
            "max_dave_protocol_version": 1,
        },
    }
    await self.send_as_json(payload)
    _log.debug("[DAVE] IDENTIFY sent with max_dave_protocol_version=1")


_gw.DiscordVoiceWebSocket.identify = _patched_identify


# ── 패치 2: 바이너리 전송 헬퍼 ────────────────────────────────────────────
async def _send_binary(self, opcode: int, data: bytes = b"") -> None:
    payload = bytes([opcode]) + data
    _log.debug("[DAVE] 바이너리 전송: op=%d, %d bytes", opcode, len(payload))
    await self.ws.send_bytes(payload)


_gw.DiscordVoiceWebSocket.send_binary = _send_binary


async def _send_transition_ready(self, transition_id: int) -> None:
    await self.send_as_json({"op": DAVE_TRANSITION_READY, "d": {"transition_id": transition_id}})
    _log.debug("[DAVE] TRANSITION_READY 전송: id=%d", transition_id)


_gw.DiscordVoiceWebSocket.send_transition_ready = _send_transition_ready


# ── 패치 3: poll_event — 바이너리 메시지 처리 추가 ─────────────────────────
async def _patched_poll_event(self) -> None:
    msg = await asyncio.wait_for(self.ws.receive(), timeout=30.0)
    if msg.type is aiohttp.WSMsgType.TEXT:
        await self.received_message(_gw.utils._from_json(msg.data))
    elif msg.type is aiohttp.WSMsgType.BINARY:
        await self.received_binary_message(msg.data)
    elif msg.type is aiohttp.WSMsgType.ERROR:
        _log.debug("Received %s", msg)
        raise ConnectionClosed(self.ws, shard_id=None) from msg.data
    elif msg.type in (
        aiohttp.WSMsgType.CLOSED,
        aiohttp.WSMsgType.CLOSE,
        aiohttp.WSMsgType.CLOSING,
    ):
        _log.debug("Received %s", msg)
        raise ConnectionClosed(self.ws, shard_id=None, code=self._close_code)


_gw.DiscordVoiceWebSocket.poll_event = _patched_poll_event


# ── 패치 4: 바이너리 메시지 핸들러 (MLS) ──────────────────────────────────
async def _received_binary_message(self, msg: bytes) -> None:
    if len(msg) < 3:
        _log.debug("[DAVE] 바이너리 메시지가 너무 짧음: %d bytes", len(msg))
        return

    seq_ack = struct.unpack_from(">H", msg, 0)[0]
    self.seq_ack = seq_ack
    op = msg[2]
    state = self._connection

    _log.debug("[DAVE] 바이너리 수신: op=%d, %d bytes", op, len(msg))

    try:
        if op == DAVE_MLS_EXTERNAL_SENDER:
            # op 25: MLS 외부 송신자 설정
            session = getattr(state, "_dave_session", None)
            if session is not None:
                session.set_external_sender(msg[3:])
                _log.debug("[DAVE] 외부 송신자 설정 완료")

        elif op == DAVE_MLS_PROPOSALS:
            # op 27: MLS 제안 처리 → commit+welcome 전송
            if len(msg) < 4:
                return
            optype = msg[3]
            session = getattr(state, "_dave_session", None)
            if session is not None:
                operation = (
                    davey.ProposalsOperationType.append
                    if optype == 0
                    else davey.ProposalsOperationType.revoke
                )
                result = session.process_proposals(operation, msg[4:])
                if isinstance(result, davey.CommitWelcome):
                    welcome_data = result.welcome if result.welcome else b""
                    await self.send_binary(
                        DAVE_MLS_COMMIT_WELCOME, result.commit + welcome_data
                    )
                    _log.debug("[DAVE] CommitWelcome 전송: commit=%d, welcome=%d bytes",
                               len(result.commit), len(welcome_data))

        elif op == DAVE_MLS_ANNOUNCE_COMMIT_TRANSITION:
            # op 29: 커밋 전환 공지
            if len(msg) < 5:
                return
            transition_id = struct.unpack_from(">H", msg, 3)[0]
            session = getattr(state, "_dave_session", None)
            if session is not None:
                session.process_commit(msg[5:])
                _log.debug("[DAVE] 커밋 처리: transition_id=%d", transition_id)
            if transition_id != 0:
                dave_ver = getattr(state, "_dave_protocol_version", 1)
                pending = getattr(state, "_dave_pending_transitions", {})
                pending[transition_id] = dave_ver
                state._dave_pending_transitions = pending
                await self.send_transition_ready(transition_id)

        elif op == DAVE_MLS_WELCOME:
            # op 30: 신규 멤버용 웰컴
            if len(msg) < 5:
                return
            transition_id = struct.unpack_from(">H", msg, 3)[0]
            session = getattr(state, "_dave_session", None)
            if session is not None:
                session.process_welcome(msg[5:])
                _log.debug("[DAVE] 웰컴 처리: transition_id=%d", transition_id)
            if transition_id != 0:
                dave_ver = getattr(state, "_dave_protocol_version", 1)
                pending = getattr(state, "_dave_pending_transitions", {})
                pending[transition_id] = dave_ver
                state._dave_pending_transitions = pending
                await self.send_transition_ready(transition_id)

        else:
            _log.debug("[DAVE] 알 수 없는 바이너리 op=%d, 무시", op)

    except Exception as e:
        _log.warning("[DAVE] 바이너리 메시지 처리 오류 op=%d: %s", op, e)


_gw.DiscordVoiceWebSocket.received_binary_message = _received_binary_message


# ── 패치 5: received_message — DAVE JSON opcode 추가 처리 ─────────────────
async def _patched_received_message(self, msg: dict) -> None:
    op = msg.get("op")

    if op == DAVE_PREPARE_TRANSITION:
        # op 21: 전환 준비
        data = msg.get("d") or {}
        transition_id = data.get("transition_id", 0)
        protocol_version = data.get("protocol_version", 0)
        _log.debug("[DAVE] PREPARE_TRANSITION: id=%d, ver=%d", transition_id, protocol_version)

        state = self._connection
        _init_dave_state(state)
        pending = state._dave_pending_transitions
        pending[transition_id] = protocol_version

        if protocol_version == 0:
            session = getattr(state, "_dave_session", None)
            if session is not None:
                session.set_passthrough_mode(True, 120)

        if transition_id == 0:
            await _execute_dave_transition(state, 0)
        else:
            await self.send_transition_ready(transition_id)
        return

    elif op == DAVE_EXECUTE_TRANSITION:
        # op 22: 전환 실행
        data = msg.get("d") or {}
        transition_id = data.get("transition_id", 0)
        _log.debug("[DAVE] EXECUTE_TRANSITION: id=%d", transition_id)
        state = self._connection
        await _execute_dave_transition(state, transition_id)
        return

    elif op == DAVE_PREPARE_EPOCH:
        # op 24: 새 에포크(그룹) 준비
        data = msg.get("d") or {}
        epoch = data.get("epoch", 0)
        protocol_version = data.get("protocol_version", 0)
        _log.debug("[DAVE] PREPARE_EPOCH: epoch=%d, ver=%d", epoch, protocol_version)

        state = self._connection
        _init_dave_state(state)
        state._dave_protocol_version = protocol_version

        if epoch == 1 and protocol_version > 0:
            _reinit_dave_session(state)
            session = state._dave_session
            if session is not None:
                key_pkg = session.get_serialized_key_package()
                await self.send_binary(DAVE_MLS_KEY_PACKAGE, key_pkg)
                _log.debug("[DAVE] 키 패키지 전송: %d bytes", len(key_pkg))
        return

    # 나머지 opcode는 원래 핸들러로
    await _orig_received_message(self, msg)


_gw.DiscordVoiceWebSocket.received_message = _patched_received_message


# ── 패치 6: RawData — DAVE 복호화 레이어 추가 ─────────────────────────────
# RawData.__init__ 이후에 DAVE 복호화를 적용하기 위해 unpack_audio를 패치
_RawData = _vc.RawData
_orig_RawData_init = _RawData.__init__


def _patched_RawData_init(self, data: bytes, client: _vc.VoiceClient) -> None:
    """표준 XSalsa20 복호화 후 DAVE 복호화를 추가로 적용"""
    _orig_RawData_init(self, data, client)

    session = getattr(client, "_dave_session", None)
    if session is None:
        return

    try:
        # SSRC → user_id 매핑
        user_id = client.ws.ssrc_map.get(self.ssrc, {}).get("user_id")
        if user_id is None:
            return

        if session.can_passthrough(user_id):
            # passthrough 모드: 복호화 불필요 (plaintext Opus)
            return

        # DAVE 복호화: decrypted_data 는 XSalsa20 복호화 결과 (DAVE-암호화된 Opus)
        decrypted = session.decrypt(user_id, davey.MediaType.audio, self.decrypted_data)
        self.decrypted_data = decrypted
        _log.debug("[DAVE] 오디오 복호화 성공: ssrc=%d, user=%d, %d bytes",
                   self.ssrc, user_id, len(decrypted))
    except Exception as e:
        _log.debug("[DAVE] 오디오 복호화 실패: ssrc=%d, %s", self.ssrc, e)


_RawData.__init__ = _patched_RawData_init


def _patched_unpack_audio(self, data: bytes) -> None:
    return _orig_unpack_audio(self, data)


_vc.VoiceClient.unpack_audio = _patched_unpack_audio

_log.info("[DAVE] py-cord DAVE 패치 적용 완료")
