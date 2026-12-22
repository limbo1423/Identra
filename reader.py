"""Arduino Uno line protocol, including interleaved CARD messages."""
from PyQt6.QtCore import QObject, QIODevice, QTimer, pyqtSignal
from PyQt6.QtSerialPort import QSerialPort

ERRORS = {
    "SD_NOT_READY": "SD-карта недоступна. Проверьте карту и перезапустите Arduino.",
    "SD_INIT_FAILED": "Не удалось подключить SD-карту. Проверьте FAT32 и проводку.",
    "UID_EXISTS": "Такая карта уже есть. Обновите список пользователей.",
    "UID_NOT_FOUND": "Карта не найдена. Обновите список пользователей.",
    "EMPTY_NAME": "Не указано имя.",
    "INVALID_UID": "Недопустимый UID карты.",
    "INVALID_ADD_FORMAT": "Проверьте UID и имя.",
    "USERS_OPEN_FAILED": "Arduino не удалось открыть users.csv. Проверьте SD-карту.",
    "FILE_OPEN_FAILED": "Не удалось открыть файлы на SD-карте.",
    "DATABASE_REWRITE_FAILED": "Ошибка перезаписи users.csv. Проверьте данные на SD-карте.",
    "LOG_OPEN_FAILED": "Arduino не записала событие в log.csv. Проверьте SD-карту.",
    "UNKNOWN_COMMAND": "Arduino не распознала команду. Проверьте прошивку.",
}


def valid(uid):
    return uid.isascii() and uid.isdigit() and len(uid) <= 10 and int(uid) <= 4294967295


def check_user(uid, name, users):
    uid = uid.strip()
    if not valid(uid) or not int(uid):
        raise ValueError("Введите UID от 1 до 4294967295.")
    uid = str(int(uid))
    if uid in users:
        raise ValueError("Эта карта уже зарегистрирована.")
    name = " ".join(name.replace(",", " ").replace("|", " ").split())
    if not name or not name.isprintable():
        raise ValueError("Введите имя пользователя.")
    max_bytes = 63 - len(uid) - 1
    if len(name.encode()) > max_bytes:
        raise ValueError(f"Сократите имя до {max_bytes} байт в UTF-8.")
    return uid, name


class Reader(QObject):
    changed = pyqtSignal()
    scanned = pyqtSignal(str, str, str)
    notice = pyqtSignal(str, bool)

    def __init__(self, parent, demo_users=None):
        super().__init__(parent)
        self.demo = demo_users is not None
        self.users = dict(demo_users or {})
        self.synced = self.demo
        self.pending = ""
        self.sd_error = False
        self.port = QSerialPort(self)
        self.port.setBaudRate(9600)
        self.port.readyRead.connect(self.read)
        self.port.errorOccurred.connect(self.error)
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.expired)
        self.buffer = {}
        self.invalid_list = False

    @property
    def connected(self):
        return self.demo or self.port.isOpen()

    @property
    def writable(self):
        return self.connected and self.synced and not self.pending and not self.sd_error

    @property
    def writing(self):
        return self.pending.startswith(("ADD|", "DELETE|"))

    def connect_port(self, name):
        self.port.setPortName(name)
        if not self.port.open(QIODevice.OpenModeFlag.ReadWrite):
            self.notice.emit("Не удалось открыть " + name + ". " + self.port.errorString(), True)
            return
        self.pending = "BOOT"
        self.timer.start(3000)
        self.changed.emit()

    def disconnect_port(self):
        self.finish()
        self.port.close()
        self.users.clear()
        self.synced = self.sd_error = False
        self.changed.emit()

    def error(self, code):
        if self.port.isOpen() and code in (QSerialPort.SerialPortError.ResourceError,
                                          QSerialPort.SerialPortError.ReadError,
                                          QSerialPort.SerialPortError.WriteError):
            self.disconnect_port()
            self.notice.emit("Связь с Arduino потеряна. Проверьте USB и подключитесь заново.", True)

    def expired(self):
        if self.pending == "BOOT":
            self.finish()
            self.refresh()
        else:
            self.failure("Arduino не ответила. Проверьте соединение и обновите список.")

    def finish(self):
        self.pending = ""
        self.timer.stop()

    def failure(self, message):
        self.finish()
        self.synced = False
        self.changed.emit()
        self.notice.emit(message, True)

    def refresh(self):
        if self.connected and not self.demo and not self.pending:
            self.buffer = {}
            self.invalid_list = False
            self.send("LIST")

    def send(self, command):
        self.pending = command
        self.timer.start(20000 if self.writing else 6000)
        self.changed.emit()
        payload = (command + "\n").encode()
        if self.port.write(payload) != len(payload):
            self.failure("Ошибка отправки команды. Обновите список карт.")

    def add(self, uid, name):
        if not self.writable:
            raise ValueError("Дождитесь загрузки карт или обновите список.")
        uid, name = check_user(uid, name, self.users)
        if self.demo:
            self.users[uid] = name
            self.changed.emit()
            self.notice.emit("Карта добавлена", False)
        else:
            self.send(f"ADD|{uid}|{name}")

    def remove(self, uid):
        if not self.writable or uid not in self.users:
            return self.notice.emit("Данные изменились. Обновите список.", True)
        if self.demo:
            del self.users[uid]
            self.changed.emit()
            self.notice.emit("Карта удалена", False)
        else:
            self.send(f"DELETE|{uid}")

    def simulate(self, uid):
        if self.demo and valid(uid):
            uid = str(int(uid))
            result = "ALLOWED" if uid in self.users else "DENIED"
            self.handle(f"CARD|{uid}|{self.users.get(uid, 'UNKNOWN')}|{result}")

    def read(self):
        while self.port.canReadLine():
            self.handle(bytes(self.port.readLine()).decode("utf8", "replace").rstrip("\r\n"))

    def handle(self, line):
        match line.split("|"):
            case ["CARD", uid, name, state] if valid(uid) and state in ("ALLOWED", "DENIED"):
                self.scanned.emit(str(int(uid)), name, state)
            case ["STATUS", "SD_OK"]:
                self.sd_error = False
                self.changed.emit()
            case ["READY", *_]:
                if self.pending != "LIST":
                    self.finish()
                    self.synced = False
                    if self.sd_error:
                        self.changed.emit()
                    else:
                        self.refresh()
            case ["USER", uid, name] if self.pending == "LIST":
                if not valid(uid) or str(int(uid)) in self.buffer or not name or "\ufffd" in name:
                    self.invalid_list = True
                else:
                    self.buffer[str(int(uid))] = name
                self.timer.start(6000)
            case ["END", "LIST", count] if self.pending == "LIST":
                # mainKurs.ino declares count as byte: it wraps after 255.
                if self.invalid_list or count not in {str(len(self.buffer)), str(len(self.buffer) % 256)}:
                    self.failure("Список карт повреждён или неполон. Повторите загрузку.")
                    return
                self.finish()
                self.users = self.buffer
                self.synced = True
                self.sd_error = False
                self.changed.emit()
                self.notice.emit(f"Список обновлён. Карт на устройстве — {len(self.users)}", False)
            case ["OK", action, uid] if self.writing:
                cmd, key, *_ = self.pending.split("|")
                if key == uid and action == {"ADD": "ADDED", "DELETE": "DELETED"}[cmd]:
                    self.finish()
                    self.synced = False
                    self.refresh()
            case ["ERROR", code]:
                message = ERRORS.get(code, "Ошибка Arduino — " + code)
                if code == "LOG_OPEN_FAILED":
                    self.notice.emit(message, True)
                elif code.startswith("SD_"):
                    self.sd_error = True
                    self.failure(message)
                elif self.pending and self.pending != "BOOT":
                    self.failure(message)
                else:
                    self.notice.emit(message, True)

