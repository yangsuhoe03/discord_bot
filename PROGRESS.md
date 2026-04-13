# 진행 상황 (Progress Tracker)

> 마지막 업데이트: 2026-04-13

---

## 현재 단계: 단계 2 완료 — 환경 설정 및 실행 필요

---

## 사전 준비 체크리스트

### 필수 계정/토큰 발급

- [x] **Discord Bot Token** 발급 완료
- [x] **NVIDIA NIM API Key** 발급 완료
- [x] `.env` 파일 생성 완료

### 환경 설정

- [ ] Python 3.11+ 설치 확인
- [ ] FFmpeg 설치 및 PATH 등록
  - Windows: `winget install ffmpeg` 또는 https://ffmpeg.org/download.html
- [x] `.env` 파일 생성 및 토큰 입력
- [ ] 가상환경 생성 및 의존성 설치
  ```bash
  python -m venv venv
  venv\Scripts\activate        # Windows
  pip install -r requirements.txt
  ```

---

## 구현 단계별 진행 현황

### 단계 1: 프로젝트 초기 설정
- [x] 문서 파일 생성 (CLAUDE.md, ARCHITECTURE.md, PROGRESS.md)
- [x] `.env.example` 파일 생성
- [x] `requirements.txt` 작성
- [x] `.gitignore` 생성
- [x] 프로젝트 디렉토리 구조 생성
- [ ] 가상환경(venv) 설정 및 패키지 설치

### 단계 2: Discord 봇 기본 틀
- [x] `main.py` 진입점 구현
- [x] `bot/cogs/commands.py` — 슬래시 커맨드 (`/persona`, `/persona_reset`, `/status`)
- [x] `bot/cogs/voice.py` — `/join`, `/leave` 명령어
- [ ] 봇 초대 및 음성채널 입장 동작 확인

### 단계 3: NVIDIA NIM API 클라이언트
- [x] `bot/utils/nim_client.py` 구현
- [ ] API 키 인증 테스트 (실제 API 호출)
- [ ] nemotron-voicechat 응답 포맷 확인 후 `_extract_audio()` 조정
- [ ] 텍스트 → 음성 응답 기본 동작 확인

### 단계 4: 음성 수신 파이프라인
- [x] `bot/utils/audio.py` — 오디오 유틸리티 구현
- [x] py-cord AudioSink 커스텀 구현 (`VoiceAudioSink`)
- [x] VAD(음성 감지) 구현 (RMS 에너지 기반)
- [x] PCM → WAV 변환 구현
- [ ] 실제 Discord 음성에서 VAD 동작 확인 및 SPEECH_THRESHOLD 튜닝

### 단계 5: 음성 송출 파이프라인
- [x] NIM API 응답 WAV → Discord 송출 구현 (`_playback_loop`)
- [ ] 레이턴시 측정
- [ ] 동시 발화 처리 확인

### 단계 6: 엔드-투-엔드 통합
- [ ] 전체 파이프라인 연결 테스트
- [ ] 에러 핸들링 검증
- [ ] 크레딧 소모량 모니터링

### 단계 7: 개선
- [x] `/persona` 명령어 구현
- [ ] 응답 품질 튜닝 (SPEECH_THRESHOLD 등)
- [ ] 대화 컨텍스트 개선

---

## 파일 구조

```
discord_bot/
├── CLAUDE.md
├── ARCHITECTURE.md
├── PROGRESS.md
├── .env                    ✅ 토큰 입력 완료
├── .env.example            ✅
├── .gitignore              ✅
├── requirements.txt        ✅
├── main.py                 ✅
├── bot/
│   ├── __init__.py         ✅
│   ├── cogs/
│   │   ├── __init__.py     ✅
│   │   ├── voice.py        ✅ /join, /leave
│   │   └── commands.py     ✅ /persona, /status
│   └── utils/
│       ├── __init__.py     ✅
│       ├── audio.py        ✅ VAD, PCM↔WAV
│       └── nim_client.py   ✅ NIM API 클라이언트
└── tests/
    ├── __init__.py         ✅
    ├── test_audio.py       ✅
    └── test_nim_client.py  ✅
```

---

## 다음 할 일

1. **FFmpeg 설치** (Windows): `winget install ffmpeg`
2. **가상환경 설정**:
   ```bash
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. **단위 테스트 실행**:
   ```bash
   python -m pytest tests/ -v
   ```
4. **봇 실행**:
   ```bash
   python main.py
   ```
5. **Discord 서버에서 `/join` 테스트**
6. NIM API 응답 포맷 확인 후 `nim_client.py:_extract_audio()` 조정

---

## 이슈 및 메모

| 날짜 | 내용 |
|------|------|
| 2026-04-13 | 프로젝트 시작. NVIDIA NIM 무료 API 사용 결정. |
| 2026-04-13 | 전체 코드 구현 완료. nemotron-voicechat API 응답 포맷은 실제 호출 후 확인 필요. |
| 2026-04-13 | VAD SPEECH_THRESHOLD=500. 실제 테스트 후 조정 권장 (너무 민감하면 올리고, 감지 안 되면 낮춤). |
