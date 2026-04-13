# CLAUDE.md — Discord 음성 친구 봇

이 파일은 Claude Code가 이 프로젝트에서 작업할 때 참조하는 지침 파일입니다.

## 프로젝트 개요

NVIDIA의 음성 AI 모델(PersonaPlex 기반)을 이용하여 Discord 음성채널에 참가하고, 사용자와 실시간으로 대화하는 "친구 봇"을 구현합니다.

- **모델**: NVIDIA NIM API의 `nvidia/nemotron-voicechat` (PersonaPlex 기반)
- **인터페이스**: Discord 음성채널 (py-cord 라이브러리)
- **언어**: Python 3.11+
- **운영 환경**: Windows 11, RTX 4080 Super (데스크탑)

## 언어 규칙

- 모든 응답, 설명, 커밋 메시지, 코드 주석은 **한국어**
- 변수명, 함수명, 클래스명은 **영어**

## 작업 방식

- 코드 변경 전 계획 설명 후 동의 필요
- 패키지 설치 전 반드시 확인
- `.env` 파일에 API 키/토큰 저장 — 절대 코드에 하드코딩 금지

## 프로젝트 구조

```
discord_bot/
├── CLAUDE.md              # Claude 지침 (이 파일)
├── ARCHITECTURE.md        # 아키텍처 및 파이프라인 문서
├── PROGRESS.md            # 진행 상황 추적
├── .env                   # API 키, 토큰 (git 제외)
├── .env.example           # 환경변수 템플릿
├── requirements.txt       # Python 의존성
├── main.py                # 봇 진입점
├── bot/
│   ├── __init__.py
│   ├── cogs/
│   │   ├── voice.py       # 음성채널 입장/퇴장/녹음
│   │   └── commands.py    # 슬래시 커맨드
│   └── utils/
│       ├── audio.py       # 오디오 변환 유틸리티
│       └── nim_client.py  # NVIDIA NIM API 클라이언트
└── tests/
    ├── test_audio.py
    └── test_nim_client.py
```

## 핵심 의존성

| 패키지 | 용도 |
|--------|------|
| `py-cord` | Discord 봇 + 음성채널 지원 |
| `httpx` | NVIDIA NIM API HTTP 클라이언트 |
| `ffmpeg-python` | 오디오 포맷 변환 |
| `python-dotenv` | 환경변수 관리 |
| `numpy` | 오디오 버퍼 처리 |

## 환경변수 (.env)

```
DISCORD_BOT_TOKEN=      # Discord Developer Portal에서 발급
NVIDIA_API_KEY=         # build.nvidia.com에서 발급 (nvapi-...)
```

## 커밋 컨벤션

- `feat:` 새 기능
- `fix:` 버그 수정
- `refactor:` 리팩터링
- `docs:` 문서 변경
- `chore:` 설정, 의존성

예: `feat: 음성채널 입장 명령어 구현`

## 주의사항

- `any` 타입 사용 금지 (타입 힌트 필수)
- 음성 처리 관련 블로킹 I/O는 반드시 `asyncio` 또는 스레드풀로 처리
- Discord Rate Limit 준수
- 대규모 변경 전 반드시 확인
