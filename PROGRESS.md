# 진행 상황 (Progress Tracker)

> 마지막 업데이트: 2026-04-13

---

## 현재 단계: 준비 단계 (사전 설정 필요)

---

## 사전 준비 체크리스트

### 필수 계정/토큰 발급

- [ ] **Discord Bot Token** 발급
  - Discord Developer Portal: https://discord.com/developers/applications
  - 새 애플리케이션 생성 → Bot 탭 → Token 복사
  - 필요 권한: `bot`, `applications.commands`
  - 필요 인텐트: `GUILDS`, `GUILD_VOICE_STATES`, `GUILD_MESSAGES`

- [ ] **NVIDIA NIM API Key** 발급
  - 발급 주소: https://build.nvidia.com/settings/api-keys
  - NVIDIA Developer 계정 필요 (무료 가입)
  - 무료 크레딧 1,000개 제공
  - 형식: `nvapi-...`

### 환경 설정

- [ ] Python 3.11+ 설치 확인
- [ ] FFmpeg 설치 및 PATH 등록
  - Windows: `winget install ffmpeg` 또는 공식 사이트에서 다운로드
- [ ] `.env` 파일 생성 및 토큰 입력

---

## 구현 단계별 진행 현황

### 단계 1: 프로젝트 초기 설정
- [x] 문서 파일 생성 (CLAUDE.md, ARCHITECTURE.md, PROGRESS.md)
- [ ] `.env.example` 파일 생성
- [ ] `requirements.txt` 작성
- [ ] 프로젝트 디렉토리 구조 생성
- [ ] 가상환경(venv) 설정

### 단계 2: Discord 봇 기본 틀
- [ ] `main.py` 진입점 구현
- [ ] `bot/cogs/commands.py` — 슬래시 커맨드 기본 틀
- [ ] `bot/cogs/voice.py` — `/join`, `/leave` 명령어
- [ ] 봇 초대 및 음성채널 입장 동작 확인

### 단계 3: NVIDIA NIM API 클라이언트
- [ ] `bot/utils/nim_client.py` 구현
- [ ] API 키 인증 테스트
- [ ] nemotron-voicechat API 스펙 확인 (build.nvidia.com)
- [ ] 텍스트 → 음성 응답 기본 동작 확인

### 단계 4: 음성 수신 파이프라인
- [ ] `bot/utils/audio.py` — 오디오 유틸리티 구현
- [ ] py-cord AudioSink 설정
- [ ] VAD(음성 감지) 구현
- [ ] PCM → WAV 변환 구현

### 단계 5: 음성 송출 파이프라인
- [ ] NIM API 응답 WAV → Discord 송출 구현
- [ ] 레이턴시 측정 및 최적화
- [ ] 동시 발화 처리 (봇이 말하는 중 사용자가 말할 때)

### 단계 6: 엔드-투-엔드 통합
- [ ] 전체 파이프라인 연결 테스트
- [ ] 에러 핸들링 (API 오류, 연결 끊김 등)
- [ ] 크레딧 소모량 모니터링

### 단계 7: 개선
- [ ] `/persona` 명령어 구현
- [ ] 대화 히스토리 유지 (컨텍스트 기억)
- [ ] 응답 품질 튜닝

---

## 이슈 및 메모

| 날짜 | 내용 |
|------|------|
| 2026-04-13 | 프로젝트 시작. NVIDIA NIM 무료 API 사용 결정. 데스크탑 RTX 4080 Super에서 운영 예정. |
| 2026-04-13 | nemotron-voicechat이 PersonaPlex 기반임을 확인. 정확한 오디오 API 스펙은 구현 시 build.nvidia.com에서 확인 필요. |

---

## 다음 할 일

1. Discord Bot Token 발급 (`discord.com/developers`)
2. NVIDIA NIM API Key 발급 (`build.nvidia.com/settings/api-keys`)
3. `.env` 파일에 토큰 입력
4. 개발 환경 설정 (Python, FFmpeg, venv)
5. 프로젝트 기본 구조 생성 시작
