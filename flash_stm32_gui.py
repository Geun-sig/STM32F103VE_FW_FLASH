from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                               QHBoxLayout, QLabel, QPushButton, QComboBox,
                               QLineEdit, QProgressBar, QTextEdit, QGroupBox,
                               QFileDialog, QMessageBox)
from PySide6.QtCore import Qt, QThread, Signal, QTimer
from PySide6.QtGui import QFont, QTextCursor
import serial
import serial.tools.list_ports
import time
import os
from intelhex import IntelHex
import sys


class FlashWorker(QThread):
    """펌웨어 플래싱 작업을 수행하는 워커 스레드"""
    progress_updated = Signal(str, float)  # status, percentage
    log_message = Signal(str)  # message
    finished = Signal(bool)  # success

    def __init__(self, port, hex_file):
        super().__init__()
        self.port = port
        self.hex_file = hex_file
        self.ser = None
        self.is_running = True

    def run(self):
        """펌웨어 플래싱 메인 함수"""
        try:
            # 1. 부트로더 진입
            if not self.enter_bootloader():
                self.progress_updated.emit("실패: 부트로더 진입 실패", 0)
                self.finished.emit(False)
                return

            # 2. 부트로더 초기화
            if not self.bl_init():
                self.progress_updated.emit("실패: 부트로더 초기화 실패", 0)
                self.finished.emit(False)
                return

            # 3. 플래시 삭제
            if not self.erase_flash():
                self.progress_updated.emit("실패: 플래시 삭제 실패", 0)
                self.finished.emit(False)
                return

            # 4. 펌웨어 프로그래밍
            if not self.program_firmware():
                self.progress_updated.emit("실패: 펌웨어 쓰기 실패", 0)
                self.finished.emit(False)
                return

            # 5. MCU 리셋
            if self.reset_mcu():
                self.progress_updated.emit("완료: 펌웨어 업데이트 성공!", 100)
                self.log_message.emit("펌웨어 업데이트가 성공적으로 완료되었습니다!")
                self.finished.emit(True)
            else:
                self.progress_updated.emit("경고: 리셋 실패", 95)
                self.finished.emit(True)

        except Exception as e:
            self.log_message.emit(f"치명적 오류: {str(e)}")
            self.progress_updated.emit("실패: 치명적 오류 발생", 0)
            self.finished.emit(False)

        finally:
            if self.ser and self.ser.is_open:
                self.ser.close()

    def stop(self):
        """작업 중지"""
        self.is_running = False

    def init_serial(self, baudrate, parity=serial.PARITY_NONE):
        """시리얼 포트 초기화"""
        if self.ser and self.ser.is_open:
            self.ser.close()

        time.sleep(0.5)

        self.ser = serial.Serial(
            port=self.port,
            baudrate=baudrate,
            bytesize=serial.EIGHTBITS,
            parity=parity,
            stopbits=serial.STOPBITS_ONE,
            timeout=1
        )

        self.ser.reset_input_buffer()
        self.ser.reset_output_buffer()
        time.sleep(0.1)

    def enter_bootloader(self):
        """부트로더 진입"""
        if not self.is_running:
            return False

        self.log_message.emit("애플리케이션 통신 초기화 중...")
        self.progress_updated.emit("부트로더 진입 중...", 5)

        try:
            self.init_serial(9600, serial.PARITY_NONE)

            self.log_message.emit("부트로더 명령 전송 중...")
            boot_cmd = b"$LICMD,C,18*81\r\n"
            self.ser.write(boot_cmd)
            self.ser.flush()

            self.log_message.emit("MCU 응답 대기 중...")
            start_time = time.time()

            while self.is_running:
                if self.ser.in_waiting > 0:
                    line = self.ser.readline().decode(errors='ignore').strip()
                    if line:
                        self.log_message.emit(f"MCU: {line}")
                        if "Process FW Update..." in line:
                            self.log_message.emit("MCU가 펌웨어 업데이트 준비 완료")
                            break

                if time.time() - start_time > 10:
                    raise Exception("MCU 응답 타임아웃")

                time.sleep(0.1)

            if not self.is_running:
                return False

            self.log_message.emit("부트로더 통신 모드로 전환 중...")
            self.init_serial(115200, serial.PARITY_EVEN)
            self.progress_updated.emit("부트로더 동기화 중...", 10)

            return True

        except Exception as e:
            self.log_message.emit(f"부트로더 진입 오류: {str(e)}")
            return False

    def bl_init(self):
        """부트로더 초기화"""
        if not self.is_running:
            return False

        ACK = b'\x79'
        max_attempts = 3

        for attempt in range(max_attempts):
            if not self.is_running:
                return False

            try:
                self.log_message.emit(f"부트로더 동기화 시도 {attempt + 1}/{max_attempts}")

                self.ser.reset_input_buffer()
                self.ser.reset_output_buffer()
                self.ser.write(b'\x7F')
                self.ser.flush()

                start_time = time.time()
                while time.time() - start_time < 2.0:
                    if not self.is_running:
                        return False

                    if self.ser.in_waiting > 0:
                        ack = self.ser.read(1)
                        if ack == ACK:
                            self.log_message.emit("부트로더 ACK 수신됨")
                            self.progress_updated.emit("플래시 삭제 중...", 15)
                            return True
                    time.sleep(0.01)

                if attempt < max_attempts - 1:
                    time.sleep(0.5)

            except Exception as e:
                self.log_message.emit(f"동기화 오류: {str(e)}")
                if attempt < max_attempts - 1:
                    time.sleep(0.5)

        self.log_message.emit("부트로더 응답 없음")
        return False

    def erase_flash(self):
        """플래시 삭제"""
        if not self.is_running:
            return False

        ACK = b'\x79'

        try:
            self.log_message.emit("플래시 삭제 시작...")

            self.ser.write(b'\x43\xBC')
            self.ser.flush()

            ack = self.ser.read(1)
            if ack != ACK:
                raise Exception(f"삭제 명령 NACK: {ack.hex() if ack else 'None'}")

            self.ser.write(b'\xFF\x00')
            self.ser.flush()

            old_timeout = self.ser.timeout
            self.ser.timeout = 30

            ack = self.ser.read(1)
            self.ser.timeout = old_timeout

            if ack != ACK:
                raise Exception(f"플래시 삭제 실패: {ack.hex() if ack else 'None'}")

            self.log_message.emit("플래시 삭제 완료")
            self.progress_updated.emit("펌웨어 쓰기 중...", 20)
            return True

        except Exception as e:
            self.log_message.emit(f"플래시 삭제 오류: {str(e)}")
            return False

    def write_memory(self, address, data):
        """메모리 쓰기"""
        if not self.is_running:
            return False

        ACK = b'\x79'

        if len(data) > 256:
            raise Exception("데이터 청크가 너무 큼 (최대 256바이트)")

        try:
            self.ser.write(b'\x31\xCE')
            self.ser.flush()

            ack = self.ser.read(1)
            if ack != ACK:
                raise Exception(f"쓰기 명령 NACK: {ack.hex() if ack else 'None'}")

            addr_bytes = address.to_bytes(4, 'big')
            checksum = addr_bytes[0] ^ addr_bytes[1] ^ addr_bytes[2] ^ addr_bytes[3]
            self.ser.write(addr_bytes + bytes([checksum]))
            self.ser.flush()

            ack = self.ser.read(1)
            if ack != ACK:
                raise Exception(f"주소 NACK: {ack.hex() if ack else 'None'}")

            length_byte = len(data) - 1
            chksum = length_byte
            for b in data:
                chksum ^= b

            self.ser.write(bytes([length_byte]) + data + bytes([chksum]))
            self.ser.flush()

            ack = self.ser.read(1)
            if ack != ACK:
                raise Exception(f"데이터 NACK: {ack.hex() if ack else 'None'}")

            return True

        except Exception as e:
            self.log_message.emit(f"메모리 쓰기 오류: {str(e)}")
            return False

    def program_firmware(self):
        """펌웨어 프로그래밍"""
        if not self.is_running:
            return False

        try:
            # HEX 파일 로드
            ih = IntelHex(self.hex_file)
            start_addr = min(ih.addresses())
            end_addr = max(ih.addresses())
            bin_data = bytearray()

            for addr in range(start_addr, end_addr + 1):
                bin_data.append(ih[addr])

            self.log_message.emit(f"HEX 파일 로드됨: 0x{start_addr:08X} - 0x{end_addr:08X} ({len(bin_data)} 바이트)")

            chunk_size = 128
            addr = start_addr
            last_progress_reported = -1

            for i in range(0, len(bin_data), chunk_size):
                if not self.is_running:
                    return False

                chunk = bin_data[i:i+chunk_size]
                if not self.write_memory(addr, chunk):
                    return False

                addr += len(chunk)

                # 진행률 계산 (10%부터 90%까지)
                progress = ((i + len(chunk)) / len(bin_data)) * 70 + 20
                progress_10 = int(progress / 10) * 10

                if progress_10 != last_progress_reported and progress_10 % 10 == 0:
                    self.progress_updated.emit(f"펌웨어 쓰기 중... ({progress_10}%)", progress_10)
                    self.log_message.emit(f"진행률: {progress_10}% ({i + len(chunk)} / {len(bin_data)} 바이트)")
                    last_progress_reported = progress_10

            self.log_message.emit("프로그래밍 완료")
            self.progress_updated.emit("MCU 리셋 중...", 95)
            return True

        except Exception as e:
            self.log_message.emit(f"프로그래밍 오류: {str(e)}")
            return False

    def reset_mcu(self):
        """MCU 리셋"""
        if not self.is_running:
            return False

        ACK = b'\x79'

        try:
            self.log_message.emit("MCU 리셋 중...")

            self.ser.write(b'\x21\xDE')
            self.ser.flush()

            ack = self.ser.read(1)
            if ack != ACK:
                raise Exception(f"GO 명령 NACK: {ack.hex() if ack else 'None'}")

            addr_bytes = (0x08000000).to_bytes(4, 'big')
            checksum = addr_bytes[0] ^ addr_bytes[1] ^ addr_bytes[2] ^ addr_bytes[3]
            self.ser.write(addr_bytes + bytes([checksum]))
            self.ser.flush()

            ack = self.ser.read(1)
            if ack != ACK:
                self.log_message.emit("리셋 명령 완료 (응답 없음 - 정상)")
            else:
                self.log_message.emit("MCU 리셋 완료")

            return True

        except Exception as e:
            self.log_message.emit(f"리셋 오류: {str(e)}")
            self.log_message.emit("수동으로 MCU를 리셋해주세요.")
            return False


class STM32FlasherGUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("STM32 Firmware Update")
        self.setFixedSize(600, 650)  # 가로 80% (750 * 0.8 = 600)

        # 변수 초기화
        self.ser = None
        self.is_flashing = False
        self.flash_worker = None
        self.is_connected = False

        # GUI 생성
        self.init_ui()

        # COM 포트 목록 새로고침
        self.refresh_com_ports()

    def init_ui(self):
        """GUI 초기화"""
        # 중앙 위젯
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        # 메인 레이아웃
        main_layout = QVBoxLayout(central_widget)
        main_layout.setSpacing(15)
        main_layout.setContentsMargins(15, 15, 15, 15)

        # 제목 영역
        title_label = QLabel("STM32 Firmware Update")
        title_font = QFont("Arial", 18, QFont.Bold)
        title_label.setFont(title_font)
        title_label.setStyleSheet("color: navy; padding: 10px;")
        title_label.setAlignment(Qt.AlignCenter)

        main_layout.addWidget(title_label)

        # COM 포트 설정 그룹
        port_group = QGroupBox("COM 포트 설정")
        port_layout = QVBoxLayout()

        port_select_layout = QHBoxLayout()
        port_select_layout.addWidget(QLabel("COM 포트:"))

        self.port_combo = QComboBox()
        self.port_combo.setMinimumWidth(120)
        port_select_layout.addWidget(self.port_combo)

        self.connect_button = QPushButton("연결")
        self.connect_button.clicked.connect(self.toggle_connection)
        port_select_layout.addWidget(self.connect_button)

        port_select_layout.addStretch()
        port_layout.addLayout(port_select_layout)

        self.connection_status_label = QLabel("연결 안됨")
        self.connection_status_label.setStyleSheet("color: red;")
        port_layout.addWidget(self.connection_status_label)

        port_group.setLayout(port_layout)
        main_layout.addWidget(port_group)

        # 펌웨어 파일 그룹
        file_group = QGroupBox("펌웨어 파일")
        file_layout = QHBoxLayout()

        file_layout.addWidget(QLabel("HEX 파일:"))

        self.file_entry = QLineEdit()
        self.file_entry.setMinimumWidth(280)
        self.file_entry.textChanged.connect(self.on_file_changed)
        file_layout.addWidget(self.file_entry)

        browse_button = QPushButton("찾아보기")
        browse_button.clicked.connect(self.browse_file)
        file_layout.addWidget(browse_button)

        file_group.setLayout(file_layout)
        main_layout.addWidget(file_group)

        # 진행 상태 그룹
        progress_group = QGroupBox("진행 상태")
        progress_layout = QVBoxLayout()

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        progress_layout.addWidget(self.progress_bar)

        status_layout = QHBoxLayout()
        self.status_label = QLabel("준비")
        status_font = QFont("Arial", 10)
        self.status_label.setFont(status_font)
        status_layout.addWidget(self.status_label)

        status_layout.addStretch()

        self.percentage_label = QLabel("0%")
        self.percentage_label.setFont(status_font)
        status_layout.addWidget(self.percentage_label)

        progress_layout.addLayout(status_layout)
        progress_group.setLayout(progress_layout)
        main_layout.addWidget(progress_group)

        # 컨트롤 버튼
        button_layout = QHBoxLayout()
        button_layout.addStretch()

        self.flash_button = QPushButton("업데이트 시작")
        self.flash_button.setEnabled(False)
        self.flash_button.setMinimumWidth(150)
        self.flash_button.clicked.connect(self.start_flashing)
        button_layout.addWidget(self.flash_button)

        button_layout.addStretch()
        main_layout.addLayout(button_layout)

        # 로그 창 그룹
        log_group = QGroupBox("로그표시")
        log_layout = QVBoxLayout()
        log_layout.setContentsMargins(8, 8, 8, 12)  # 하단 마진 증가

        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setMinimumHeight(250)

        # 로그 폰트 설정 (크기 증가)
        log_font = QFont("Consolas", 10)  # 고정폭 폰트, 크기 10
        self.log_text.setFont(log_font)

        # 라인 간격 및 여백 조정
        self.log_text.setStyleSheet("""
            QTextEdit {
                line-height: 1.4;
                padding: 8px;
                padding-bottom: 15px;
            }
        """)

        # 텍스트 마진 설정으로 하단 공간 확보
        doc = self.log_text.document()
        doc.setDocumentMargin(10)

        log_layout.addWidget(self.log_text)

        log_group.setLayout(log_layout)
        main_layout.addWidget(log_group)

    def log_message(self, message):
        """로그 메시지 출력"""
        timestamp = time.strftime('%H:%M:%S')

        # 중요 메시지는 굵게 표시
        if any(keyword in message for keyword in ['완료', '성공', '실패', '오류', '에러', 'ACK', 'MCU']):
            # HTML 형식으로 강조
            formatted_message = f"<b>{timestamp} - {message}</b>"
        else:
            formatted_message = f"{timestamp} - {message}"

        self.log_text.append(formatted_message)

        # 자동 스크롤 - 항상 최신 로그가 보이도록
        cursor = self.log_text.textCursor()
        cursor.movePosition(QTextCursor.End)
        self.log_text.setTextCursor(cursor)
        self.log_text.ensureCursorVisible()

        # 스크롤바를 맨 아래로 (추가 여유 공간 확보)
        scrollbar = self.log_text.verticalScrollBar()
        QTimer.singleShot(10, lambda: scrollbar.setValue(scrollbar.maximum()))

    def update_status(self, status, percentage=None):
        """상태 업데이트"""
        self.status_label.setText(status)
        if percentage is not None:
            self.progress_bar.setValue(int(percentage))
            self.percentage_label.setText(f"{int(percentage)}%")

    def refresh_com_ports(self):
        """COM 포트 목록 새로고침"""
        ports = []
        for port in serial.tools.list_ports.comports():
            ports.append(port.device)

        self.port_combo.clear()
        self.port_combo.addItems(ports)

        self.log_message(f"COM 포트 검색 완료: {len(ports)}개 포트 발견")

    def toggle_connection(self):
        """COM 포트 연결/해제"""
        if self.is_connected:
            self.disconnect_port()
        else:
            self.connect_port()

    def connect_port(self):
        """COM 포트 연결"""
        if not self.port_combo.currentText():
            QMessageBox.critical(self, "오류", "COM 포트를 선택해주세요.")
            return

        try:
            # 시리얼 포트 열기 (애플리케이션 통신 설정)
            self.ser = serial.Serial(
                port=self.port_combo.currentText(),
                baudrate=9600,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=1
            )

            self.is_connected = True
            self.connect_button.setText("연결 해제")
            self.connection_status_label.setText(f"연결됨: {self.port_combo.currentText()}")
            self.connection_status_label.setStyleSheet("color: green;")
            self.port_combo.setEnabled(False)
            self.log_message(f"{self.port_combo.currentText()} 포트에 연결되었습니다")

            # 업데이트 시작 버튼 상태 갱신
            self.update_flash_button_state()

        except serial.SerialException as e:
            QMessageBox.critical(self, "연결 오류", f"COM 포트 연결에 실패했습니다:\n{str(e)}")
            self.log_message(f"연결 오류: {str(e)}")

    def disconnect_port(self):
        """COM 포트 연결 해제"""
        if self.ser and self.ser.is_open:
            self.ser.close()

        self.is_connected = False
        self.connect_button.setText("연결")
        self.connection_status_label.setText("연결 안됨")
        self.connection_status_label.setStyleSheet("color: red;")
        self.port_combo.setEnabled(True)
        self.log_message("포트 연결이 해제되었습니다")

        # 업데이트 시작 버튼 상태 갱신
        self.update_flash_button_state()

    def update_flash_button_state(self):
        """업데이트 시작 버튼 활성화/비활성화 상태 업데이트"""
        # COM 포트가 연결되고 HEX 파일이 선택되어 있으면 활성화
        file_path = self.file_entry.text()
        if (self.is_connected and
            file_path and
            os.path.exists(file_path) and
            file_path.lower().endswith('.hex')):
            self.flash_button.setEnabled(True)
        else:
            self.flash_button.setEnabled(False)

    def browse_file(self):
        """HEX 파일 선택"""
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "HEX 파일 선택",
            "",
            "HEX files (*.hex)"
        )
        if file_path:
            # 파일 확장자 검증
            if not file_path.lower().endswith('.hex'):
                QMessageBox.critical(
                    self,
                    "파일 형식 오류",
                    "HEX 파일만 선택할 수 있습니다.\n확장자가 .hex인 파일을 선택해주세요."
                )
                self.log_message(f"파일 선택 실패: HEX 파일이 아닙니다 - {os.path.basename(file_path)}")
                return

            self.file_entry.setText(file_path)
            self.log_message(f"파일 선택됨: {os.path.basename(file_path)}")

            # 업데이트 시작 버튼 상태 갱신
            self.update_flash_button_state()

    def on_file_changed(self):
        """파일 경로 변경 시"""
        self.update_flash_button_state()

    def validate_inputs(self):
        """입력값 검증"""
        if not self.is_connected:
            QMessageBox.critical(self, "오류", "COM 포트에 먼저 연결해주세요.")
            return False

        if not self.port_combo.currentText():
            QMessageBox.critical(self, "오류", "COM 포트를 선택해주세요.")
            return False

        file_path = self.file_entry.text()
        if not file_path:
            QMessageBox.critical(self, "오류", "HEX 파일을 선택해주세요.")
            return False

        if not os.path.exists(file_path):
            QMessageBox.critical(self, "오류", "선택된 파일이 존재하지 않습니다.")
            return False

        # HEX 파일 확장자 검증
        if not file_path.lower().endswith('.hex'):
            QMessageBox.critical(self, "오류", "HEX 파일만 업데이트할 수 있습니다.\n확장자가 .hex인 파일을 선택해주세요.")
            return False

        return True

    def start_flashing(self):
        """펌웨어 업데이트 시작"""
        if not self.validate_inputs():
            return

        self.is_flashing = True
        self.flash_button.setEnabled(False)
        self.connect_button.setEnabled(False)

        # 로그 초기화
        self.log_text.clear()
        self.update_status("초기화 중...", 0)

        # 기존 시리얼 포트 닫기 (FlashWorker가 새로 열 수 있도록)
        if self.ser and self.ser.is_open:
            self.ser.close()
            self.log_message("기존 연결 닫는 중...")

        # 워커 스레드 생성 및 시작
        self.flash_worker = FlashWorker(
            self.port_combo.currentText(),
            self.file_entry.text()
        )
        self.flash_worker.progress_updated.connect(self.on_progress_updated)
        self.flash_worker.log_message.connect(self.log_message)
        self.flash_worker.finished.connect(self.on_flashing_finished)
        self.flash_worker.start()

    def on_progress_updated(self, status, percentage):
        """진행률 업데이트 슬롯"""
        self.update_status(status, percentage)

    def on_flashing_finished(self, success):
        """플래싱 완료 슬롯"""
        self.is_flashing = False
        self.connect_button.setEnabled(True)

        # 애플리케이션 통신용으로 다시 연결
        if success:
            # 잠시 대기 (MCU 리셋 시간)
            QTimer.singleShot(1000, self.reconnect_after_flash)
        else:
            # 실패 시 연결 상태 초기화
            self.is_connected = False
            self.connect_button.setText("연결")
            self.connection_status_label.setText("연결 안됨")
            self.connection_status_label.setStyleSheet("color: red;")
            self.port_combo.setEnabled(True)
            self.update_flash_button_state()

        # 워커 정리
        if self.flash_worker:
            self.flash_worker.wait()
            self.flash_worker = None

    def reconnect_after_flash(self):
        """플래싱 완료 후 재연결"""
        try:
            self.ser = serial.Serial(
                port=self.port_combo.currentText(),
                baudrate=9600,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=1
            )
            # 연결 상태 유지
            self.is_connected = True
            self.connect_button.setText("연결 해제")
            self.connection_status_label.setText(f"연결됨: {self.port_combo.currentText()}")
            self.connection_status_label.setStyleSheet("color: green;")
            self.port_combo.setEnabled(False)
            self.log_message("애플리케이션 통신 모드로 재연결되었습니다")
        except Exception as e:
            # 재연결 실패 시 연결 상태 초기화
            self.is_connected = False
            self.connect_button.setText("연결")
            self.connection_status_label.setText("연결 안됨")
            self.connection_status_label.setStyleSheet("color: red;")
            self.port_combo.setEnabled(True)
            self.log_message(f"재연결 실패: {str(e)}")
            self.log_message("수동으로 다시 연결해주세요")

        # 업데이트 시작 버튼 상태 갱신
        self.update_flash_button_state()

    def closeEvent(self, event):
        """프로그램 종료 시 처리"""
        if self.is_flashing:
            QMessageBox.warning(
                self,
                "경고",
                "펌웨어 업데이트가 진행 중입니다.\n업데이트가 완료될 때까지 기다려주세요."
            )
            event.ignore()
            return

        # 연결 해제 및 종료
        if self.is_connected:
            self.disconnect_port()
        if self.ser and self.ser.is_open:
            self.ser.close()

        event.accept()


def main():
    app = QApplication(sys.argv)
    window = STM32FlasherGUI()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
