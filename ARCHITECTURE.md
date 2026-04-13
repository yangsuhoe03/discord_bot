# 아키텍처 및 파이프라인

## 전체 시스템 구성도

```
┌─────────────────────────────────────────────────────┐
│                   Discord 서버                        │
│                                                       │
│  [사용자] ──음성──► [음성채널] ◄──음성── [Discord 봇] │
│           ◄─────────────────────────────────         │
└───────────────────────┬─────────────────────────────┘
                        │ Discord WebSocket (py-cord)
                        │
┌───────────────────────▼─────────────────────────────┐
│              Discord 봇 프로세스 (Python)             │
│                                                       │
│  VoiceClient                                          │
│    ├─ 음성 수신: OpusDecoder → PCM 버퍼               │
│    └─ 음성 송출: PCM → OpusEncoder → Discord          │
│                                                       │
│  AudioPipeline                                        │
│    ├─ VAD (음성 감지): 무음 필터링                     │
│    ├─ 청크 분할: 발화 단위로 분리                       │
│    └─ 포맷 변환: PCM 16kHz → WAV                      │
│                                                       │
│  NIMClient                                            │
│    └─ POST /audio → 응답 오디오 스트리밍               │
└───────────────────────┬─────────────────────────────┘
                        │ HTTPS (httpx)
                        │
┌───────────────────────▼─────────────────────────────┐
│         NVIDIA NIM API (build.nvidia.com)            │
│                                                       │
│  Model: nvidia/nemotron-voicechat                    │
│  (PersonaPlex 기반 full-duplex 음성 AI)               │
│                                                       │
│  입력: WAV 오디오 + 텍스트 시스템 프롬프트             │
│  출력: WAV 오디오 스트리밍 응답                        │
└─────────────────────────────────────────────────────┘
```

---

## 오디오 파이프라인 상세

### 1. 음성 수신 파이프라인

```
Discord 음성채널
    │ Opus 인코딩 (48kHz, stereo)
    ▼
py-cord VoiceClient.listen()
    │ OpusDecoder
    ▼
PCM raw audio (48kHz, 16-bit, stereo)
    │ 다운샘플링 + 모노 변환
    ▼
PCM (16kHz, 16-bit, mono)
    │ VAD (Voice Activity Detection)
    ▼
발화 감지된 청크 (0.5~5초 단위)
    │ WAV 인코딩
    ▼
NIM API 입력
```

### 2. 음성 송출 파이프라인

```
NIM API 응답 (WAV 스트리밍)
    │ 청크 수신
    ▼
PCM 디코딩 (16kHz → 48kHz)
    │ 업샘플링 + 스테레오 변환
    ▼
FFmpegPCMAudio / PCMAudio
    │
    ▼
py-cord VoiceClient.play()
    │
    ▼
Discord 음성채널 송출
```

---

## NVIDIA NIM API 연동

### 엔드포인트

| 항목 | 값 |
|------|----|
| Base URL | `https://integrate.api.nvidia.com/v1` |
| 모델 | `nvidia/nemotron-voicechat` |
| 인증 | `Authorization: Bearer nvapi-...` |
| 무료 크레딧 | 가입 시 1,000 크레딧 |
| Rate Limit | 40 req/min |

### API 요청 구조 (예상)

```python
# NIM API는 OpenAI 호환 인터페이스 제공
# 음성 입력/출력은 멀티모달 엔드포인트 사용
POST /v1/audio/speech  # TTS
POST /v1/audio/transcriptions  # STT
# 또는 chat completions + 별도 TTS/STT 조합
```

> **참고**: nemotron-voicechat의 정확한 API 스펙은 구현 단계에서 build.nvidia.com 문서 확인 후 확정

---

## 봇 명령어 설계

| 명령어 | 설명 |
|--------|------|
| `/join` | 사용자가 있는 음성채널에 봇 입장 |
| `/leave` | 봇 음성채널 퇴장 |
| `/persona [설명]` | 봇 페르소나 변경 (기본: 친근한 친구) |
| `/status` | 현재 봇 상태 확인 |

---

## 기본 페르소나 프롬프트

```
You are a friendly companion who enjoys casual conversation.
You speak naturally, use informal language, and respond concisely.
You are interested in games, technology, and everyday topics.
Keep responses short and conversational, as if chatting with a friend.
```

---

## 주요 기술 결정 사항

### py-cord 선택 이유
- `discord.py`보다 음성 수신(receive) 기능이 더 잘 지원됨
- `VoiceClient.listen()` + `AudioSink` API 제공
- 슬래시 커맨드 내장 지원

### VAD(음성 감지) 전략
- 단순 에너지 기반 임계값으로 시작 (webrtcvad 라이브러리)
- 무음 300ms 지속 시 발화 종료로 판단
- 최대 발화 길이: 10초 (NIM API 제한 고려)

### 비동기 처리
- Discord 이벤트 루프: `asyncio`
- NIM API 호출: `httpx.AsyncClient`
- 오디오 처리: `asyncio.to_thread()` (블로킹 방지)

---

## 구현 단계

| 단계 | 내용 | 상태 |
|------|------|------|
| 1 | 프로젝트 초기 설정 (구조, 의존성) | 대기 |
| 2 | Discord 봇 기본 틀 + 음성채널 입장/퇴장 | 대기 |
| 3 | NVIDIA NIM API 클라이언트 구현 및 테스트 | 대기 |
| 4 | 음성 수신 파이프라인 (VAD + 청크 분할) | 대기 |
| 5 | 음성 송출 파이프라인 (NIM 응답 → Discord) | 대기 |
| 6 | 엔드-투-엔드 통합 테스트 | 대기 |
| 7 | 페르소나 명령어 및 UX 개선 | 대기 |

---

## 참고 자료

- [NVIDIA PersonaPlex GitHub](https://github.com/NVIDIA/personaplex)
- [NVIDIA NIM API 문서](https://docs.api.nvidia.com/)
- [build.nvidia.com — nemotron-voicechat](https://build.nvidia.com/nvidia/nemotron-voicechat/modelcard)
- [py-cord 음성 가이드](https://guide.pycord.dev/voice/receiving)
- [NVIDIA NIM 무료 API 키 발급](https://build.nvidia.com/settings/api-keys)
