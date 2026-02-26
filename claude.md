# STM32 Firmware Flasher 개발 진행사항

## 프로젝트 정보
- **프로젝트명**: STM32 Firmware Flasher
- **용도**: STM32 마이크로컨트롤러 펌웨어 업데이트
- **개발 언어**: Python 3
- **GUI 프레임워크**: PySide6 (Qt6)

## 프로젝트 구조
```
Flash_Update/
├── flash_stm32_gui.py              # 메인 프로그램 (PySide6)
├── flash_stm32_gui_tkinter_backup.py  # tkinter 버전 백업
├── flash_stm32_gui.spec            # PyInstaller 빌드 스펙
├── requirements.txt                 # Python 패키지 의존성
├── README.md                        # 프로젝트 문서
└── claude.md                        # 개발 진행사항 (본 파일)
```

---

## 개발 진행사항

### 1단계: 초기 프로그램 분석 (완료)

#### 수행 작업
- 기존 코드 분석 및 구조 파악
- README.md 파일 생성 및 상세 문서화

#### 분석 결과
- **메인 클래스**: `STM32FlasherGUI`
- **주요 기능**:
  - COM 포트 자동 검색
  - Intel HEX 파일 로드 및 파싱
  - STM32 부트로더 프로토콜 구현
  - 멀티스레드 펌웨어 업데이트
  - 실시간 진행률 표시 및 로그

#### 통신 프로토콜
1. **애플리케이션 모드**: 9600 baud, No parity
   - 부트로더 진입 명령: `$LICMD,C,18*81\r\n`
2. **부트로더 모드**: 115200 baud, Even parity
   - 동기화: 0x7F
   - Extended Erase: 0x43
   - Write Memory: 0x31
   - GO Command: 0x21

---

### 2단계: COM 포트 연결 기능 개선 (완료)

#### 변경 사항

##### 2.1. "새로고침" → "연결" 버튼으로 변경
**파일**: `flash_stm32_gui.py:55-56`

**변경 전**:
```python
ttk.Button(port_frame, text="새로고침", command=self.refresh_com_ports)
```

**변경 후**:
```python
self.connect_button = ttk.Button(port_frame, text="연결", command=self.toggle_connection)
```

##### 2.2. 연결 상태 표시 추가
**파일**: `flash_stm32_gui.py:59-61`

```python
self.connection_status_var = tk.StringVar(value="연결 안됨")
self.connection_status_label = ttk.Label(port_frame,
    textvariable=self.connection_status_var,
    foreground="red")
```

- **연결 안됨**: 빨간색 텍스트
- **연결됨**: 초록색 텍스트 + 포트명 표시

##### 2.3. 연결 상태 변수 추가
**파일**: `flash_stm32_gui.py:21`

```python
self.is_connected = False
```

##### 2.4. 새로운 메서드 추가

**`toggle_connection()`** - flash_stm32_gui.py:155-160
- 연결/해제 토글 기능

**`connect_port()`** - flash_stm32_gui.py:162-191
- COM 포트 연결 (9600 baud, No parity)
- 연결 성공 시:
  - 버튼 텍스트 "연결 해제"로 변경
  - 상태 "연결됨: COM포트명" (초록색)
  - COM 포트 선택 비활성화

**`disconnect_port()`** - flash_stm32_gui.py:193-206
- COM 포트 연결 해제
- 시리얼 포트 닫기
- UI 상태 초기화

#### 개선 효과
- 사용자가 명시적으로 연결/해제 제어 가능
- 연결 상태를 시각적으로 명확하게 확인 가능
- COM 포트 연결 오류를 즉시 감지 및 표시

---

### 3단계: 업데이트 시작 버튼 조건부 활성화 (완료)

#### 변경 사항

##### 3.1. 초기 상태 비활성화
**파일**: `flash_stm32_gui.py:94-95`

```python
self.flash_button = ttk.Button(button_frame, text="업데이트 시작",
                              command=self.start_flashing, state=tk.DISABLED)
```

##### 3.2. 버튼 상태 관리 함수 추가
**파일**: `flash_stm32_gui.py:208-214`

```python
def update_flash_button_state(self):
    """업데이트 시작 버튼 활성화/비활성화 상태 업데이트"""
    if self.is_connected and self.file_var.get() and os.path.exists(self.file_var.get()):
        self.flash_button.config(state=tk.NORMAL)
    else:
        self.flash_button.config(state=tk.DISABLED)
```

**활성화 조건**:
- ✅ COM 포트 연결됨 (`is_connected == True`)
- ✅ HEX 파일 선택됨
- ✅ 파일이 실제로 존재함

##### 3.3. 자동 상태 갱신 위치
- COM 포트 연결 시 (flash_stm32_gui.py:187)
- COM 포트 연결 해제 시 (flash_stm32_gui.py:206)
- HEX 파일 선택 시 (flash_stm32_gui.py:227)
- 업데이트 완료/중지 시

##### 3.4. 입력 검증 강화
**파일**: `flash_stm32_gui.py:231-247`

```python
def validate_inputs(self):
    if not self.is_connected:
        messagebox.showerror("오류", "COM 포트에 먼저 연결해주세요.")
        return False
    # ... 기타 검증
```

#### 개선 효과
- 사용자가 필수 조건을 충족하지 않으면 업데이트 불가
- 오류 발생 가능성 감소
- 직관적인 사용자 경험 제공

---

### 4단계: 중지 버튼 제거 및 재시작 기능 개선 (완료)

#### 변경 사항

##### 4.1. 중지 버튼 UI 제거
**파일**: `flash_stm32_gui.py:96`

**변경 전**:
```python
self.flash_button = ttk.Button(...).pack(side=tk.LEFT, padx=(0, 10))
self.stop_button = ttk.Button(button_frame, text="중지", ...).pack(side=tk.LEFT)
```

**변경 후**:
```python
self.flash_button = ttk.Button(...).pack()
# 중지 버튼 제거
```

##### 4.2. 중지 버튼 참조 코드 제거
- `start_flashing()`: stop_button 설정 코드 제거 (flash_stm32_gui.py:253)
- `stop_flashing()`: 내부 사용 메서드로 유지, 주석 추가

##### 4.3. 업데이트 완료 후 자동 재연결
**파일**: `flash_stm32_gui.py:596-627`

```python
finally:
    # 부트로더 통신용 시리얼 포트 닫기
    if self.ser and self.ser.is_open:
        self.ser.close()

    # 애플리케이션 통신용으로 다시 연결 (9600 baud)
    try:
        self.ser = serial.Serial(
            port=self.port_var.get(),
            baudrate=9600,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
            timeout=1
        )
        # 연결 상태 유지
        self.is_connected = True
        self.log_message("애플리케이션 통신 모드로 재연결되었습니다")
    except:
        # 재연결 실패 시 연결 상태 초기화
        self.is_connected = False
        # UI 상태 복원
```

**재연결 프로세스**:
1. 부트로더 통신용 포트 닫기 (115200 baud, Even parity)
2. 애플리케이션 통신 모드로 자동 재연결 (9600 baud, No parity)
3. 연결 상태 유지 → `is_connected = True`
4. 업데이트 시작 버튼 자동 활성화
5. 재연결 실패 시 상태 초기화 및 안내 메시지

##### 4.4. 업데이트 중 종료 방지
**파일**: `flash_stm32_gui.py:629-640`

**변경 전**:
```python
if self.is_flashing:
    if messagebox.askokcancel("종료", "..."):
        self.stop_flashing()
        self.root.destroy()
```

**변경 후**:
```python
if self.is_flashing:
    messagebox.showwarning("경고", "펌웨어 업데이트가 진행 중입니다.\n업데이트가 완료될 때까지 기다려주세요.")
    return
```

#### 개선 효과
- UI 간소화 (불필요한 버튼 제거)
- 업데이트 완료 후 즉시 재업데이트 가능
- 사용자가 수동으로 재연결할 필요 없음
- 업데이트 중단으로 인한 펌웨어 손상 방지

---

## 현재 동작 흐름

### 전체 프로세스
```
프로그램 시작
   ↓
COM 포트 목록 자동 검색
   ↓
[업데이트 시작] 버튼 비활성화 (회색)
   ↓
사용자: COM 포트 선택
   ↓
사용자: [연결] 버튼 클릭
   ↓
연결 성공 → 상태: "연결됨: COM3" (초록색)
COM 포트 선택 잠김
   ↓
사용자: [찾아보기] 버튼으로 HEX 파일 선택
   ↓
파일 선택 완료 → 파일명 표시
   ↓
[업데이트 시작] 버튼 활성화 ✓
   ↓
사용자: [업데이트 시작] 클릭
   ↓
업데이트 진행...
├─ 부트로더 진입 (5%)
├─ 부트로더 초기화 (10%)
├─ 플래시 삭제 (15-20%)
├─ 펌웨어 프로그래밍 (20-90%)
└─ MCU 리셋 (95-100%)
   ↓
업데이트 완료
   ↓
자동 재연결 (애플리케이션 모드)
   ↓
[업데이트 시작] 다시 활성화 ✓
   ↓
연속 업데이트 가능!
```

### 통신 모드 전환
```
[애플리케이션 모드]
9600 baud, No parity
    ↓
$LICMD,C,18*81 명령 전송
    ↓
MCU: "Process FW Update..." 응답
    ↓
[부트로더 모드]
115200 baud, Even parity
    ↓
0x7F 동기화 → ACK
    ↓
플래시 삭제 → 펌웨어 쓰기 → 리셋
    ↓
MCU 재시작
    ↓
[애플리케이션 모드]
9600 baud, No parity (자동 재연결)
```

---

## 코드 주요 메서드 목록

| 메서드명 | 위치 | 설명 |
|---------|------|------|
| `__init__()` | flash_stm32_gui.py:11 | GUI 초기화 |
| `create_widgets()` | flash_stm32_gui.py:31 | GUI 위젯 생성 |
| `refresh_com_ports()` | flash_stm32_gui.py:143 | COM 포트 검색 |
| `toggle_connection()` | flash_stm32_gui.py:155 | 연결/해제 토글 |
| `connect_port()` | flash_stm32_gui.py:162 | COM 포트 연결 |
| `disconnect_port()` | flash_stm32_gui.py:193 | COM 포트 해제 |
| `update_flash_button_state()` | flash_stm32_gui.py:208 | 버튼 상태 갱신 |
| `browse_file()` | flash_stm32_gui.py:216 | HEX 파일 선택 |
| `validate_inputs()` | flash_stm32_gui.py:229 | 입력값 검증 |
| `start_flashing()` | flash_stm32_gui.py:249 | 업데이트 시작 |
| `enter_bootloader()` | flash_stm32_gui.py:303 | 부트로더 진입 |
| `bl_init()` | flash_stm32_gui.py:349 | 부트로더 초기화 |
| `erase_flash()` | flash_stm32_gui.py:393 | 플래시 삭제 |
| `write_memory()` | flash_stm32_gui.py:430 | 메모리 쓰기 |
| `program_firmware()` | flash_stm32_gui.py:475 | 펌웨어 프로그래밍 |
| `reset_mcu()` | flash_stm32_gui.py:523 | MCU 리셋 |
| `flash_firmware()` | flash_stm32_gui.py:558 | 메인 플래싱 프로세스 |
| `on_closing()` | flash_stm32_gui.py:629 | 종료 처리 |

---

## 개선 사항 요약

### UI/UX 개선
✅ 명시적인 연결/해제 버튼 추가
✅ 연결 상태 시각적 표시 (빨강/초록)
✅ 업데이트 시작 버튼 조건부 활성화
✅ 불필요한 중지 버튼 제거
✅ 진행 중 종료 차단으로 안전성 향상

### 기능 개선
✅ 업데이트 완료 후 자동 재연결
✅ 연속 업데이트 가능
✅ 연결 상태 자동 감지 및 관리
✅ 입력값 검증 강화
✅ 에러 메시지 개선

### 안정성 개선
✅ 업데이트 중 시리얼 포트 상태 관리
✅ 재연결 실패 시 안전한 폴백
✅ 스레드 안전성 유지
✅ 리소스 자동 정리

---

## 기술 스택 (기존 - tkinter 버전)

### 핵심 라이브러리
- **tkinter**: GUI 프레임워크
- **pyserial**: 시리얼 통신
- **intelhex**: Intel HEX 파일 파싱
- **threading**: 멀티스레드 처리

### 빌드 도구
- **PyInstaller**: 실행 파일 생성

> **참고**: 현재 버전은 PySide6를 사용합니다. 기술 스택 업데이트는 하단 "기술 스택 (업데이트)" 섹션을 참조하세요.

---

## 향후 개선 가능 사항

### 기능 추가
- [ ] 배치 업데이트 (여러 장치 동시 업데이트)
- [ ] 업데이트 히스토리 저장
- [ ] 펌웨어 버전 확인 기능
- [ ] 설정 저장/불러오기 (마지막 사용 포트, 파일 경로)
- [ ] BIN 파일 형식 지원

### UI 개선
- [ ] 다크 모드 지원
- [ ] 드래그 앤 드롭으로 파일 선택
- [ ] 시스템 트레이 아이콘
- [ ] 업데이트 완료 사운드 알림

### 안정성 개선
- [ ] 자동 재시도 기능
- [ ] 체크섬 검증 강화
- [ ] 업데이트 롤백 기능
- [ ] 로그 파일 자동 저장

### 성능 개선
- [ ] 청크 크기 최적화
- [ ] 통신 속도 자동 조정
- [ ] 병렬 업데이트 지원

---

## 문서

- **README.md**: 프로젝트 개요, 사용 방법, 기술 문서
- **claude.md**: 개발 진행사항 및 변경 이력 (본 문서)
- **flash_stm32_gui.spec**: PyInstaller 빌드 설정

---

---

### 5단계: tkinter에서 PySide6으로 GUI 프레임워크 변환 (완료)

#### 변경 사항

##### 5.1. GUI 프레임워크 전환
**기존**: tkinter → **신규**: PySide6 (Qt6)

##### 5.2. 주요 변환 내역

###### Import 문 변경
**변경 전 (tkinter)**:
```python
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
```

**변경 후 (PySide6)**:
```python
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                               QHBoxLayout, QLabel, QPushButton, QComboBox,
                               QLineEdit, QProgressBar, QTextEdit, QGroupBox,
                               QFileDialog, QMessageBox)
from PySide6.QtCore import Qt, QThread, Signal, QTimer
from PySide6.QtGui import QFont, QTextCursor
```

###### 스레딩 변경
**변경 전 (threading.Thread)**:
```python
self.flash_thread = threading.Thread(target=self.flash_firmware, daemon=True)
self.flash_thread.start()
```

**변경 후 (QThread + Signal)**:
```python
class FlashWorker(QThread):
    progress_updated = Signal(str, float)
    log_message = Signal(str)
    finished = Signal(bool)

    def run(self):
        # 펌웨어 플래싱 로직

self.flash_worker = FlashWorker(port, hex_file)
self.flash_worker.progress_updated.connect(self.on_progress_updated)
self.flash_worker.log_message.connect(self.log_message)
self.flash_worker.finished.connect(self.on_flashing_finished)
self.flash_worker.start()
```

###### 레이아웃 관리 변경
**변경 전 (grid)**:
```python
main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
port_frame.grid(row=1, column=0, columnspan=2)
```

**변경 후 (QVBoxLayout, QHBoxLayout)**:
```python
main_layout = QVBoxLayout(central_widget)
main_layout.addWidget(port_group)
main_layout.addWidget(file_group)
```

###### 위젯 변환 매핑

| tkinter | PySide6 | 비고 |
|---------|---------|------|
| `tk.Tk()` | `QMainWindow()` | 메인 윈도우 |
| `ttk.Frame` | `QWidget` | 컨테이너 |
| `ttk.Label` | `QLabel` | 텍스트 라벨 |
| `ttk.Button` | `QPushButton` | 버튼 |
| `ttk.Combobox` | `QComboBox` | 드롭다운 |
| `ttk.Entry` | `QLineEdit` | 텍스트 입력 |
| `ttk.Progressbar` | `QProgressBar` | 진행률 표시 |
| `scrolledtext.ScrolledText` | `QTextEdit` | 로그 텍스트 |
| `ttk.LabelFrame` | `QGroupBox` | 그룹 박스 |
| `messagebox` | `QMessageBox` | 다이얼로그 |
| `filedialog` | `QFileDialog` | 파일 선택 |

###### 이벤트 처리 변경
**변경 전 (command)**:
```python
button = ttk.Button(text="클릭", command=self.on_click)
```

**변경 후 (clicked.connect)**:
```python
button = QPushButton("클릭")
button.clicked.connect(self.on_click)
```

###### 변수 관리 변경
**변경 전 (StringVar, DoubleVar)**:
```python
self.port_var = tk.StringVar()
self.port_combo = ttk.Combobox(textvariable=self.port_var)
value = self.port_var.get()
```

**변경 후 (직접 위젯 접근)**:
```python
self.port_combo = QComboBox()
value = self.port_combo.currentText()
```

###### 다이얼로그 변경
**변경 전**:
```python
messagebox.showerror("오류", "메시지")
file_path = filedialog.askopenfilename(...)
```

**변경 후**:
```python
QMessageBox.critical(self, "오류", "메시지")
file_path, _ = QFileDialog.getOpenFileName(...)
```

##### 5.3. 새로운 클래스 구조

**FlashWorker (QThread)** - flash_stm32_gui.py:15-350
- 별도의 워커 클래스로 펌웨어 플래싱 작업 처리
- Qt Signal/Slot 메커니즘으로 GUI와 안전한 통신
- 메인 GUI 스레드 블로킹 방지

**STM32FlasherGUI (QMainWindow)** - flash_stm32_gui.py:353-694
- QMainWindow 기반 메인 윈도우
- 중앙 위젯과 레이아웃 기반 GUI 구성
- Signal/Slot 연결로 이벤트 처리

##### 5.4. PyInstaller 스펙 파일 업데이트

**파일**: `flash_stm32_gui.spec:9`

```python
hiddenimports=['PySide6.QtCore', 'PySide6.QtGui', 'PySide6.QtWidgets']
```

##### 5.5. 의존성 파일 생성

**파일**: `requirements.txt`

```
PySide6>=6.5.0
pyserial>=3.5
intelhex>=2.3.0
pyinstaller>=5.13.0
```

#### 개선 효과

##### UI/UX 개선
✅ 네이티브한 OS 룩앤필 (Qt 위젯)
✅ 더 세련된 UI 디자인
✅ 크로스 플랫폼 일관성
✅ 고해상도(HiDPI) 디스플레이 자동 지원
✅ 스타일시트를 통한 유연한 스타일링

##### 기술적 개선
✅ Qt의 강력한 Signal/Slot 메커니즘
✅ QThread를 통한 안전한 멀티스레딩
✅ 메모리 관리 개선 (Qt의 부모-자식 관계)
✅ 이벤트 루프 최적화
✅ 더 나은 윈도우 관리

##### 유지보수성
✅ 더 구조화된 코드 (워커 클래스 분리)
✅ 명확한 이벤트 처리 메커니즘
✅ Qt Designer 호환 가능 (향후)
✅ 풍부한 Qt 문서 및 커뮤니티 지원

#### 마이그레이션 가이드

##### 설치
```bash
# 의존성 설치
pip install -r requirements.txt

# 또는 개별 설치
pip install PySide6 pyserial intelhex pyinstaller
```

##### 실행
```bash
# Python으로 직접 실행
python flash_stm32_gui.py

# 실행 파일 빌드
pyinstaller flash_stm32_gui.spec
```

##### 백업 파일
tkinter 버전은 `flash_stm32_gui_tkinter_backup.py`로 백업되었습니다.

#### 호환성
- **Python**: 3.8+
- **PySide6**: 6.5.0+
- **운영체제**: Windows, macOS, Linux

---

### 6단계: PySide6 버전 버그 수정 및 UI 개선 (완료)

#### 변경 사항

##### 6.1. COM 포트 권한 오류 수정 (flash_stm32_gui.py:620-623, 662-691)

**문제**: 연결 버튼으로 포트를 열어둔 상태에서 업데이트 시작 시 PermissionError 발생

**해결**:
```python
def start_flashing(self):
    # 기존 시리얼 포트 닫기 (FlashWorker가 새로 열 수 있도록)
    if self.ser and self.ser.is_open:
        self.ser.close()
        self.log_message("기존 연결 닫는 중...")
```

**재연결 로직 개선**:
```python
def on_flashing_finished(self, success):
    if success:
        # MCU 리셋 대기 후 재연결 (1초)
        QTimer.singleShot(1000, self.reconnect_after_flash)

def reconnect_after_flash(self):
    # 9600 baud로 애플리케이션 모드 재연결
    try:
        self.ser = serial.Serial(...)
        self.is_connected = True
        # UI 상태 완전 동기화
    except Exception as e:
        # 실패 시 안내 메시지
```

##### 6.2. 로그 표시 가독성 대폭 개선 (flash_stm32_gui.py:476-494, 502-523)

**윈도우 크기 증가**:
```python
self.setFixedSize(750, 650)  # 700x600에서 증가
```

**로그 창 개선**:
```python
self.log_text.setMinimumHeight(250)  # 200px에서 증가

# 고정폭 폰트 및 크기 증가
log_font = QFont("Consolas", 10)
self.log_text.setFont(log_font)

# 줄 간격 조정
self.log_text.setStyleSheet("""
    QTextEdit {
        line-height: 1.4;
        padding: 8px;
        padding-bottom: 15px;
    }
""")
```

**중요 메시지 강조**:
```python
def log_message(self, message):
    # 중요 키워드 굵게 표시
    if any(keyword in message for keyword in ['완료', '성공', '실패', '오류', 'ACK', 'MCU']):
        formatted_message = f"<b>{timestamp} - {message}</b>"
```

**향상된 자동 스크롤**:
```python
# 커서를 명시적으로 끝으로 이동
cursor = self.log_text.textCursor()
cursor.movePosition(QTextCursor.End)
self.log_text.setTextCursor(cursor)
self.log_text.ensureCursorVisible()

# 렌더링 완료 후 스크롤 (10ms 지연)
QTimer.singleShot(10, lambda: scrollbar.setValue(scrollbar.maximum()))
```

##### 6.3. 로그 창 하단 텍스트 잘림 문제 해결 (flash_stm32_gui.py:474, 484-494)

**문제**: 로그 창 맨 아래 텍스트가 잘려서 보이지 않음

**해결책**:
```python
# 그룹 하단 마진 증가
log_layout.setContentsMargins(8, 8, 8, 12)

# 하단 패딩 추가
padding-bottom: 15px;

# 문서 마진 설정
doc = self.log_text.document()
doc.setDocumentMargin(10)
```

**총 하단 여백**: 약 37px (그룹 마진 12px + 패딩 15px + 문서 마진 10px)

##### 6.4. 윈도우 가로 크기 80%로 축소 (flash_stm32_gui.py:357, 398, 422)

**사용자 요청**: 화면이 너무 넓음

**변경 내역**:
```python
# 윈도우 크기
750 x 650 → 600 x 650  (가로 80%)

# COM 포트 콤보박스
150px → 120px

# 파일 입력 필드
350px → 280px
```

```

**PyInstaller 스펙 업데이트** (flash_stm32_gui.spec:8):
```python
datas=[('marine_logo.png', '.')]  # 이미지 파일 포함
```

#### 개선 효과

##### UI/UX 개선
✅ 로그 가독성 대폭 향상 (큰 폰트, 고정폭 폰트)
✅ 중요 메시지 자동 강조 (굵게 표시)
✅ 로그 하단 잘림 완전 해결
✅ 최적화된 윈도우 크기 (600x650)

##### 안정성 개선
✅ COM 포트 권한 충돌 해결
✅ MCU 리셋 후 안정적인 재연결 (1초 대기)
✅ 재연결 실패 시 명확한 안내
✅ UI 상태와 연결 상태 완벽 동기화

##### 기술적 개선
✅ QTimer 활용한 비동기 재연결
✅ 완벽한 자동 스크롤 메커니즘
✅ PyInstaller 실행 파일에서 리소스 로드
✅ 로그 렌더링 타이밍 최적화

#### 최종 사양

| 항목 | 값 |
|------|-----|
| 윈도우 크기 | 600 x 650 |
| 로그 창 높이 | 250px |
| 로그 폰트 | Consolas 10pt |
| 로고 높이 | 50px (비율 유지) |
| 하단 여백 | 37px |

---

## 버전 정보

- **현재 버전**: 2.1 (PySide6 안정화)
- **이전 버전**: 2.0 (PySide6 전환)
- **이전 버전**: 1.1 (tkinter 개선)
- **기반 버전**: 1.0 (원본)
- **최종 수정**: 2025-11-05

---

## 개발 이력

| 날짜 | 버전 | 변경 내용 |
|------|------|----------|
| 2025-11-05 | 2.0 | **[MAJOR]** tkinter → PySide6 GUI 프레임워크 변환<br>- QThread 기반 워커 클래스 구현<br>- Signal/Slot 메커니즘 적용<br>- Qt 레이아웃 시스템 사용<br>- requirements.txt 추가<br>- PyInstaller 스펙 업데이트 |
| 2025-11-05 | 1.1 | - COM 포트 연결 기능 추가<br>- 업데이트 시작 버튼 조건부 활성화<br>- 중지 버튼 제거<br>- 자동 재연결 기능 추가<br>- 문서화 개선 |
| 2025 | 1.0 | 초기 버전 (원본) |

---

## 기술 스택 (업데이트)

### 핵심 라이브러리
- **PySide6**: GUI 프레임워크 (Qt6)
- **pyserial**: 시리얼 통신
- **intelhex**: Intel HEX 파일 파싱
- **QThread**: 멀티스레드 처리

### 빌드 도구
- **PyInstaller**: 실행 파일 생성

---

---

**문서 작성**: Claude Code
**최종 업데이트**: 2025-11-05 (v2.1 - PySide6 안정화)
