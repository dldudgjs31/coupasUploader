import os
import time
import json
import random
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, scrolledtext
from datetime import datetime, timedelta
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import threading

# ==================== 설정 파일 ====================
CONFIG_FILE = "youtube_uploader_config.json"
LOG_FOLDER = "logs"


# ==================================================

class ConfigManager:
    """설정 관리 클래스"""

    def __init__(self):
        self.config = self.load_config()

    def load_config(self):
        """설정 파일 로드"""
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                pass
        return {
            "base_path": "C:\\Users\\ku\\AppData\\Roaming\\YoutubeCoupangMaster_Long",
            "accounts": [],
            "wait_times": {
                "short": [1, 3],
                "medium": [3, 7],
                "long": [8, 12]
            },
            "upload_interval": 5
        }

    def save_config(self):
        """설정 파일 저장"""
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump(self.config, f, indent=2, ensure_ascii=False)

    def add_account(self, email, password, title_template="", desc_template="", tags_template=""):
        """계정 추가"""
        for acc in self.config["accounts"]:
            if acc["email"] == email:
                return False
        self.config["accounts"].append({
            "email": email,
            "password": password,
            "title_template": title_template,
            "description_template": desc_template,
            "tags_template": tags_template
        })
        self.save_config()
        return True

    def update_account(self, old_email, email, password, title_template, desc_template, tags_template):
        """계정 수정"""
        for acc in self.config["accounts"]:
            if acc["email"] == old_email:
                acc["email"] = email
                acc["password"] = password
                acc["title_template"] = title_template
                acc["description_template"] = desc_template
                acc["tags_template"] = tags_template
                self.save_config()
                return True
        return False

    def remove_account(self, email):
        """계정 제거"""
        self.config["accounts"] = [acc for acc in self.config["accounts"] if acc["email"] != email]
        self.save_config()

    def get_accounts(self):
        """모든 계정 반환"""
        return self.config["accounts"]

    def set_base_path(self, path):
        """기본 경로 설정"""
        self.config["base_path"] = path
        self.save_config()

    def get_base_path(self):
        """기본 경로 반환"""
        return self.config["base_path"]

    def set_wait_times(self, short_min, short_max, medium_min, medium_max, long_min, long_max):
        """대기 시간 설정 (구간 설정)"""
        self.config["wait_times"] = {
            "short": [short_min, short_max],
            "medium": [medium_min, medium_max],
            "long": [long_min, long_max]
        }
        self.save_config()

    def get_wait_times(self):
        """대기 시간 반환 (기존 형식 호환)"""
        default_times = {"short": [1, 3], "medium": [3, 7], "long": [8, 12]}
        wait_times = self.config.get("wait_times", default_times)

        # 기존 형식(int)을 새 형식(list)으로 변환
        for key in ["short", "medium", "long"]:
            if key in wait_times and isinstance(wait_times[key], int):
                old_value = wait_times[key]
                # int 값을 범위로 변환 (예: 2 -> [1, 3])
                wait_times[key] = [max(1, old_value - 1), old_value + 1]

        return wait_times

    def set_upload_interval(self, interval):
        """영상 간격 설정"""
        self.config["upload_interval"] = interval
        self.save_config()

    def get_upload_interval(self):
        """영상 간격 반환"""
        return self.config.get("upload_interval", 5)


class Logger:
    """로거 클래스"""

    def __init__(self, text_widget):
        self.text_widget = text_widget
        os.makedirs(LOG_FOLDER, exist_ok=True)
        self.log_file = os.path.join(LOG_FOLDER, f"log_{datetime.now().strftime('%Y%m%d')}.txt")

    def log(self, message):
        """로그 출력 (화면 + 파일)"""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        log_message = f"[{timestamp}] {message}"

        # 화면 출력
        self.text_widget.insert("end", log_message + "\n")
        self.text_widget.see("end")
        self.text_widget.update()

        # 파일 저장
        try:
            with open(self.log_file, 'a', encoding='utf-8') as f:
                f.write(log_message + "\n")
        except:
            pass


class YouTubeUploaderGUI:
    """유튜브 업로더 GUI"""

    def __init__(self, root):
        self.root = root
        self.root.title("유튜브 자동 업로드 프로그램")
        self.root.geometry("950x750")

        self.config_manager = ConfigManager()
        self.scheduler_running = False
        self.scheduled_time = None
        self.upload_running = False
        self.stop_requested = False

        self.create_widgets()
        self.refresh_account_list()
        self.start_timer()

    def create_widgets(self):
        """위젯 생성"""
        # 스크롤 가능한 메인 프레임 생성
        main_canvas = tk.Canvas(self.root)
        main_canvas.pack(side="left", fill="both", expand=True)

        scrollbar = ttk.Scrollbar(self.root, orient="vertical", command=main_canvas.yview)
        scrollbar.pack(side="right", fill="y")

        main_canvas.configure(yscrollcommand=scrollbar.set)
        main_canvas.bind('<Configure>', lambda e: main_canvas.configure(scrollregion=main_canvas.bbox("all")))

        # 스크롤 가능한 내부 프레임
        scrollable_frame = ttk.Frame(main_canvas)
        main_canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")

        # 마우스 휠 스크롤 바인딩
        def _on_mousewheel(event):
            main_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        main_canvas.bind_all("<MouseWheel>", _on_mousewheel)

        # 기본 경로 설정
        path_frame = ttk.LabelFrame(scrollable_frame, text="기본 경로 설정", padding=10)
        path_frame.pack(fill="x", padx=10, pady=5)

        self.path_var = tk.StringVar(value=self.config_manager.get_base_path())
        ttk.Entry(path_frame, textvariable=self.path_var, width=60).pack(side="left", padx=5)
        ttk.Button(path_frame, text="찾아보기", command=self.browse_path).pack(side="left", padx=5)
        ttk.Button(path_frame, text="저장", command=self.save_path).pack(side="left")

        # 대기 시간 및 간격 설정
        settings_frame = ttk.LabelFrame(scrollable_frame, text="시간 설정 (초 단위 - 최소~최대 구간)", padding=10)
        settings_frame.pack(fill="x", padx=10, pady=5)

        wait_times = self.config_manager.get_wait_times()

        # 안전하게 값 추출 (기존 형식 호환)
        def get_wait_value(wait_dict, key, index, default):
            value = wait_dict.get(key, [default, default])
            if isinstance(value, list) and len(value) > index:
                return value[index]
            elif isinstance(value, int):
                return value if index == 0 else value + 1
            return default

        # Short 대기 시간
        ttk.Label(settings_frame, text="Short:").grid(row=0, column=0, sticky="w", padx=5)
        self.short_min_var = tk.IntVar(value=get_wait_value(wait_times, "short", 0, 1))
        ttk.Entry(settings_frame, textvariable=self.short_min_var, width=5).grid(row=0, column=1, padx=2)
        ttk.Label(settings_frame, text="~").grid(row=0, column=2)
        self.short_max_var = tk.IntVar(value=get_wait_value(wait_times, "short", 1, 3))
        ttk.Entry(settings_frame, textvariable=self.short_max_var, width=5).grid(row=0, column=3, padx=2)

        # Medium 대기 시간
        ttk.Label(settings_frame, text="Medium:").grid(row=0, column=4, sticky="w", padx=5)
        self.medium_min_var = tk.IntVar(value=get_wait_value(wait_times, "medium", 0, 3))
        ttk.Entry(settings_frame, textvariable=self.medium_min_var, width=5).grid(row=0, column=5, padx=2)
        ttk.Label(settings_frame, text="~").grid(row=0, column=6)
        self.medium_max_var = tk.IntVar(value=get_wait_value(wait_times, "medium", 1, 7))
        ttk.Entry(settings_frame, textvariable=self.medium_max_var, width=5).grid(row=0, column=7, padx=2)

        # Long 대기 시간
        ttk.Label(settings_frame, text="Long:").grid(row=1, column=0, sticky="w", padx=5, pady=5)
        self.long_min_var = tk.IntVar(value=get_wait_value(wait_times, "long", 0, 8))
        ttk.Entry(settings_frame, textvariable=self.long_min_var, width=5).grid(row=1, column=1, padx=2)
        ttk.Label(settings_frame, text="~").grid(row=1, column=2)
        self.long_max_var = tk.IntVar(value=get_wait_value(wait_times, "long", 1, 12))
        ttk.Entry(settings_frame, textvariable=self.long_max_var, width=5).grid(row=1, column=3, padx=2)

        ttk.Label(settings_frame, text="영상 간격(분):").grid(row=1, column=4, sticky="w", padx=5)
        self.interval_var = tk.IntVar(value=self.config_manager.get_upload_interval())
        ttk.Entry(settings_frame, textvariable=self.interval_var, width=5).grid(row=1, column=5, padx=5)

        ttk.Button(settings_frame, text="시간 설정 저장", command=self.save_time_settings).grid(row=1, column=6, columnspan=2,
                                                                                          padx=5)

        # 계정 추가/수정
        add_frame = ttk.LabelFrame(scrollable_frame, text="계정 추가/수정", padding=10)
        add_frame.pack(fill="x", padx=10, pady=5)

        ttk.Label(add_frame, text="이메일:").grid(row=0, column=0, sticky="w", padx=5, pady=2)
        self.email_entry = ttk.Entry(add_frame, width=40)
        self.email_entry.grid(row=0, column=1, columnspan=3, padx=5, pady=2, sticky="ew")

        ttk.Label(add_frame, text="비밀번호:").grid(row=1, column=0, sticky="w", padx=5, pady=2)
        self.password_entry = ttk.Entry(add_frame, width=40, show="*")
        self.password_entry.grid(row=1, column=1, columnspan=3, padx=5, pady=2, sticky="ew")

        ttk.Label(add_frame, text="제목 템플릿:").grid(row=2, column=0, sticky="w", padx=5, pady=2)
        self.title_template_entry = ttk.Entry(add_frame, width=40)
        self.title_template_entry.grid(row=2, column=1, columnspan=3, padx=5, pady=2, sticky="ew")
        self.title_template_entry.insert(0, "요즘 인기 많은 [영상명] 추천 TOP10 (가격,평점,비교)")

        ttk.Label(add_frame, text="설명 템플릿:").grid(row=3, column=0, sticky="w", padx=5, pady=2)
        self.desc_template_entry = ttk.Entry(add_frame, width=40)
        self.desc_template_entry.grid(row=3, column=1, columnspan=3, padx=5, pady=2, sticky="ew")
        self.desc_template_entry.insert(0, "요즘 제일 잘팔리는 [영상명]!!❤❤")

        ttk.Label(add_frame, text="태그 템플릿:").grid(row=4, column=0, sticky="w", padx=5, pady=2)
        self.tags_template_entry = ttk.Entry(add_frame, width=40)
        self.tags_template_entry.grid(row=4, column=1, columnspan=3, padx=5, pady=2, sticky="ew")
        self.tags_template_entry.insert(0, "[영상명],[영상명] 가격,[영상명] 추천,[영상명] 후기,[영상명] 비교,[영상명] TOP10")

        ttk.Button(add_frame, text="계정 추가", command=self.add_account, width=12).grid(row=0, column=4, padx=5)
        ttk.Button(add_frame, text="수정 완료", command=self.edit_account, width=12).grid(row=1, column=4, padx=5)
        ttk.Button(add_frame, text="입력 초기화", command=self.clear_inputs, width=12).grid(row=2, column=4, padx=5)

        info_label = ttk.Label(add_frame, text="💡 [영상명]은 폴더명으로 자동 치환됩니다", foreground="blue")
        info_label.grid(row=5, column=1, columnspan=3, sticky="w", padx=5, pady=2)

        # 계정 목록
        list_frame = ttk.LabelFrame(scrollable_frame, text="등록된 계정 목록", padding=10)
        list_frame.pack(fill="x", padx=10, pady=5)

        columns = ("email", "videos")
        self.tree = ttk.Treeview(list_frame, columns=columns, show="headings", height=5)
        self.tree.heading("email", text="이메일")
        self.tree.heading("videos", text="남은 발행량")
        self.tree.column("email", width=500)
        self.tree.column("videos", width=200)
        self.tree.pack(side="left", fill="x", expand=True)
        self.tree.bind("<Double-1>", self.on_account_double_click)

        scrollbar_tree = ttk.Scrollbar(list_frame, orient="vertical", command=self.tree.yview)
        scrollbar_tree.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=scrollbar_tree.set)

        # 버튼
        button_frame = ttk.Frame(scrollable_frame, padding=10)
        button_frame.pack(fill="x", padx=10, pady=5)

        ttk.Button(button_frame, text="선택 계정 삭제", command=self.remove_account).pack(side="left", padx=5)
        ttk.Button(button_frame, text="로그인 테스트", command=self.test_login).pack(side="left", padx=5)
        ttk.Button(button_frame, text="발행량 새로고침", command=self.refresh_account_list).pack(side="left", padx=5)

        # 예약 시간 설정
        schedule_frame = ttk.LabelFrame(scrollable_frame, text="업로드 예약", padding=10)
        schedule_frame.pack(fill="x", padx=10, pady=5)

        ttk.Label(schedule_frame, text="시작 시간:").pack(side="left", padx=5)
        self.hour_var = tk.StringVar(value="00")
        ttk.Combobox(schedule_frame, textvariable=self.hour_var, values=[f"{i:02d}" for i in range(24)], width=5).pack(
            side="left", padx=2)
        ttk.Label(schedule_frame, text="시").pack(side="left")

        self.minute_var = tk.StringVar(value="00")
        ttk.Combobox(schedule_frame, textvariable=self.minute_var, values=[f"{i:02d}" for i in range(60)],
                     width=5).pack(side="left", padx=2)
        ttk.Label(schedule_frame, text="분").pack(side="left", padx=5)

        ttk.Button(schedule_frame, text="예약 설정", command=self.set_schedule, width=15).pack(side="left", padx=5)
        ttk.Button(schedule_frame, text="즉시 시작", command=self.start_upload_now, width=15).pack(side="left", padx=5)
        ttk.Button(schedule_frame, text="예약 취소", command=self.cancel_schedule, width=15).pack(side="left", padx=5)

        self.stop_button = ttk.Button(schedule_frame, text="중지", command=self.stop_upload, width=15, state="disabled")
        self.stop_button.pack(side="left", padx=5)

        self.schedule_label = ttk.Label(schedule_frame, text="예약 없음", foreground="gray")
        self.schedule_label.pack(side="left", padx=10)

        # 로그
        log_frame = ttk.LabelFrame(scrollable_frame, text="로그", padding=10)
        log_frame.pack(fill="both", expand=True, padx=10, pady=5)

        self.log_text = scrolledtext.ScrolledText(log_frame, height=10, width=100)
        self.log_text.pack(fill="both", expand=True)

        self.logger = Logger(self.log_text)

        # 스크롤 영역 업데이트
        scrollable_frame.update_idletasks()
        main_canvas.configure(scrollregion=main_canvas.bbox("all"))

    def browse_path(self):
        """폴더 선택"""
        path = filedialog.askdirectory(initialdir=self.path_var.get())
        if path:
            self.path_var.set(path)

    def save_path(self):
        """경로 저장"""
        self.config_manager.set_base_path(self.path_var.get())
        self.logger.log("✓ 기본 경로가 저장되었습니다.")

    def save_time_settings(self):
        """시간 설정 저장"""
        self.config_manager.set_wait_times(
            self.short_min_var.get(), self.short_max_var.get(),
            self.medium_min_var.get(), self.medium_max_var.get(),
            self.long_min_var.get(), self.long_max_var.get()
        )
        self.config_manager.set_upload_interval(self.interval_var.get())
        self.logger.log("✓ 시간 설정이 저장되었습니다.")

    def add_account(self):
        """계정 추가"""
        email = self.email_entry.get().strip()
        password = self.password_entry.get().strip()
        title_template = self.title_template_entry.get().strip()
        desc_template = self.desc_template_entry.get().strip()
        tags_template = self.tags_template_entry.get().strip()

        if not email or not password:
            messagebox.showwarning("경고", "이메일과 비밀번호를 모두 입력하세요.")
            return

        if not title_template:
            messagebox.showwarning("경고", "제목 템플릿을 입력하세요.")
            return

        if self.config_manager.add_account(email, password, title_template, desc_template, tags_template):
            self.logger.log(f"✓ 계정 추가: {email}")
            self.clear_inputs()
            self.refresh_account_list()
        else:
            messagebox.showwarning("경고", "이미 등록된 계정입니다.")

    def edit_account(self):
        """계정 수정"""
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("경고", "수정할 계정을 선택하세요.")
            return

        item = self.tree.item(selected[0])
        old_email = item["values"][0]

        email = self.email_entry.get().strip()
        password = self.password_entry.get().strip()
        title_template = self.title_template_entry.get().strip()
        desc_template = self.desc_template_entry.get().strip()
        tags_template = self.tags_template_entry.get().strip()

        if not email or not password or not title_template:
            messagebox.showwarning("경고", "모든 필수 항목을 입력하세요.")
            return

        if self.config_manager.update_account(old_email, email, password, title_template, desc_template, tags_template):
            self.logger.log(f"✓ 계정 수정: {old_email} → {email}")
            messagebox.showinfo("완료", f"계정 정보가 저장되었습니다.\n\n이메일: {email}")
            self.clear_inputs()
            self.refresh_account_list()
        else:
            messagebox.showerror("오류", "계정 수정에 실패했습니다.")

    def clear_inputs(self):
        """입력란 초기화"""
        self.email_entry.delete(0, tk.END)
        self.password_entry.delete(0, tk.END)

    def on_account_double_click(self, event):
        """계정 더블클릭 시 입력란에 채우기"""
        selected = self.tree.selection()
        if not selected:
            return

        item = self.tree.item(selected[0])
        email = item["values"][0]

        for account in self.config_manager.get_accounts():
            if account["email"] == email:
                self.email_entry.delete(0, tk.END)
                self.email_entry.insert(0, account["email"])

                self.password_entry.delete(0, tk.END)
                self.password_entry.insert(0, account["password"])

                self.title_template_entry.delete(0, tk.END)
                self.title_template_entry.insert(0, account.get("title_template", ""))

                self.desc_template_entry.delete(0, tk.END)
                self.desc_template_entry.insert(0, account.get("description_template", ""))

                self.tags_template_entry.delete(0, tk.END)
                self.tags_template_entry.insert(0, account.get("tags_template", ""))
                break

    def remove_account(self):
        """계정 삭제"""
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("경고", "삭제할 계정을 선택하세요.")
            return

        item = self.tree.item(selected[0])
        email = item["values"][0]

        if messagebox.askyesno("확인", f"{email} 계정을 삭제하시겠습니까?"):
            self.config_manager.remove_account(email)
            self.logger.log(f"✓ 계정 삭제: {email}")
            self.refresh_account_list()

    def get_video_count(self, email):
        """계정의 남은/총 영상 개수"""
        base_path = self.config_manager.get_base_path()
        folder_name = email.replace(".", "")
        output_path = os.path.join(base_path, folder_name, "output")

        if not os.path.exists(output_path):
            return "0/0"

        total = 0
        remaining = 0

        for folder_name in os.listdir(output_path):
            folder_path = os.path.join(output_path, folder_name)
            if os.path.isdir(folder_path):
                total += 1
                if not folder_name.startswith("(완료)"):
                    remaining += 1

        return f"{remaining}/{total}"

    def refresh_account_list(self):
        """계정 목록 새로고침"""
        for item in self.tree.get_children():
            self.tree.delete(item)

        for account in self.config_manager.get_accounts():
            email = account["email"]
            video_count = self.get_video_count(email)
            self.tree.insert("", "end", values=(email, video_count))

    def test_login(self):
        """선택 계정 로그인 테스트"""
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("경고", "테스트할 계정을 선택하세요.")
            return

        item = self.tree.item(selected[0])
        email = item["values"][0]

        for account in self.config_manager.get_accounts():
            if account["email"] == email:
                self.logger.log(f"로그인 테스트 시작: {email}")
                threading.Thread(target=self._test_login_thread, args=(account,), daemon=True).start()
                break

    def _test_login_thread(self, account):
        """로그인 테스트 스레드"""
        email = account["email"]
        password = account["password"]
        base_path = self.config_manager.get_base_path()

        folder_name = email.replace(".", "")
        profile_path = os.path.join(base_path, folder_name, "chrome_profile")
        os.makedirs(profile_path, exist_ok=True)

        wait_times = self.config_manager.get_wait_times()
        uploader = YouTubeUploader(profile_path, self.logger, wait_times)

        success = uploader.login_if_needed(email, password)

        if success:
            self.logger.log(f"✓ 로그인 테스트 성공: {email}")
        else:
            self.logger.log(f"❌ 로그인 테스트 실패: {email}")

        uploader.close()

    def set_schedule(self):
        """예약 설정"""
        hour = int(self.hour_var.get())
        minute = int(self.minute_var.get())

        now = datetime.now()
        scheduled = now.replace(hour=hour, minute=minute, second=0, microsecond=0)

        if scheduled <= now:
            scheduled += timedelta(days=1)

        self.scheduled_time = scheduled
        self.scheduler_running = True

        self.schedule_label.config(text=f"예약: {scheduled.strftime('%Y-%m-%d %H:%M')}", foreground="green")
        self.logger.log(f"✓ 업로드 예약: {scheduled.strftime('%Y-%m-%d %H:%M')}")

    def cancel_schedule(self):
        """예약 취소"""
        self.scheduled_time = None
        self.scheduler_running = False
        self.schedule_label.config(text="예약 없음", foreground="gray")
        self.logger.log("✓ 예약이 취소되었습니다.")

    def stop_upload(self):
        """업로드 중지"""
        if messagebox.askyesno("확인", "업로드를 중지하시겠습니까?"):
            self.stop_requested = True
            self.logger.log("⚠ 사용자가 업로드 중지를 요청했습니다. 현재 영상 완료 후 중지됩니다...")

    def start_upload_now(self):
        """즉시 시작"""
        if self.upload_running:
            messagebox.showwarning("경고", "이미 업로드가 진행 중입니다.")
            return

        accounts = self.config_manager.get_accounts()
        if not accounts:
            messagebox.showwarning("경고", "등록된 계정이 없습니다.")
            return

        base_path = self.config_manager.get_base_path()
        if not os.path.exists(base_path):
            messagebox.showerror("오류", f"기본 경로가 존재하지 않습니다:\n{base_path}")
            return

        if messagebox.askyesno("확인", f"{len(accounts)}개 계정의 영상을 즉시 업로드하시겠습니까?"):
            threading.Thread(target=self._start_upload_thread, daemon=True).start()

    def _start_upload_thread(self):
        """업로드 실행 스레드"""
        # 중복 실행 방지
        if self.upload_running:
            self.logger.log("⚠ 이미 업로드가 진행 중입니다.")
            return

        self.upload_running = True  # 실행 중 플래그 설정

        try:
            self.logger.log("\n" + "=" * 70)
            self.logger.log("업로드 시작 준비 중...")
            self.logger.log("=" * 70)

            # 업로드 시작 전 발행량 자동 체크
            self.logger.log("📊 발행량 확인 중...")
            self.root.after(0, self.refresh_account_list)
            time.sleep(1)  # GUI 업데이트 대기

            accounts = self.config_manager.get_accounts()
            base_path = self.config_manager.get_base_path()

            # 각 계정별 발행량 확인 및 로그 출력
            total_videos = 0
            for account in accounts:
                email = account["email"]
                video_count = self.get_video_count(email)
                remaining = int(video_count.split('/')[0])
                total_videos += remaining
                self.logger.log(f"  - {email}: {video_count} 개")

            self.logger.log(f"✓ 총 업로드 예정 영상: {total_videos}개")
            self.logger.log("=" * 70)

            if total_videos == 0:
                self.logger.log("⚠ 업로드할 영상이 없습니다. 작업을 종료합니다.")
                return

            wait_times = self.config_manager.get_wait_times()
            upload_interval = self.config_manager.get_upload_interval()

            core = YouTubeUploaderCore(self, base_path, wait_times, upload_interval)
            core.process_all_accounts(accounts)

            if self.scheduler_running:
                self.cancel_schedule()

        finally:
            self.upload_running = False  # 실행 완료 후 플래그 해제

    def start_timer(self):
        """1분 타이머 시작"""
        self.check_schedule()
        self.root.after(60000, self.start_timer)

    def check_schedule(self):
        """예약 시간 체크"""
        if self.scheduler_running and self.scheduled_time and not self.upload_running:
            now = datetime.now()
            if now >= self.scheduled_time:
                self.logger.log("⏰ 예약 시간 도달! 업로드를 시작합니다.")
                threading.Thread(target=self._start_upload_thread, daemon=True).start()


class YouTubeUploaderCore:
    """유튜브 업로더 코어 로직"""

    def __init__(self, gui, base_path, wait_times, upload_interval):
        self.gui = gui
        self.base_path = base_path
        self.wait_times = wait_times
        self.upload_interval = upload_interval

    def email_to_folder_name(self, email):
        """이메일을 폴더명으로 변환 (점 제거)"""
        return email.replace(".", "")

    def get_video_folders(self, account_email):
        """계정의 영상 폴더 목록"""
        folder_name = self.email_to_folder_name(account_email)
        output_path = os.path.join(self.base_path, folder_name, "output")
        if not os.path.exists(output_path):
            return []

        folders = []
        for folder_name in os.listdir(output_path):
            folder_path = os.path.join(output_path, folder_name)
            if os.path.isdir(folder_path) and not folder_name.startswith("(완료)"):
                folders.append(folder_path)
        return folders

    def rename_completed_folder(self, folder_path):
        """완료된 폴더 이름 변경"""
        parent = os.path.dirname(folder_path)
        folder_name = os.path.basename(folder_path)
        new_path = os.path.join(parent, f"(완료){folder_name}")
        try:
            os.rename(folder_path, new_path)
            self.gui.logger.log(f"  ✓ 폴더명 변경: (완료){folder_name}")
        except Exception as e:
            self.gui.logger.log(f"  ⚠ 폴더명 변경 실패: {e}")

    def process_all_accounts(self, accounts):
        """모든 계정 처리 - 각 영상마다 브라우저 재시작"""
        total_success = 0
        total_failed = 0

        for account in accounts:
            email = account["email"]
            password = account["password"]
            title_template = account.get("title_template", "[영상명]")
            desc_template = account.get("description_template", "")
            tags_template = account.get("tags_template", "[영상명]")

            self.gui.logger.log(f"\n{'=' * 70}")
            self.gui.logger.log(f"계정 처리 시작: {email}")
            self.gui.logger.log(f"템플릿 - 제목: {title_template}")
            self.gui.logger.log(f"{'=' * 70}")

            video_folders = self.get_video_folders(email)
            if not video_folders:
                self.gui.logger.log(f"⚠ {email}: 업로드할 영상이 없습니다.")
                continue

            self.gui.logger.log(f"✓ {len(video_folders)}개의 영상 폴더 발견")

            folder_name = self.email_to_folder_name(email)
            profile_path = os.path.join(self.base_path, folder_name, "chrome_profile")
            os.makedirs(profile_path, exist_ok=True)

            for idx, folder_path in enumerate(video_folders, 1):
                folder_name = os.path.basename(folder_path)
                self.gui.logger.log(f"\n[{idx}/{len(video_folders)}] 처리 중: {folder_name}")

                video_file = os.path.join(folder_path, f"{folder_name}.mp4")
                thumbnail_file = os.path.join(folder_path, "thumbnail.png")
                comment_file = os.path.join(folder_path, "comment.txt")

                if not os.path.exists(video_file):
                    self.gui.logger.log(f"  ❌ 영상 파일 없음")
                    total_failed += 1
                    continue

                comment_text = ""
                if os.path.exists(comment_file):
                    try:
                        with open(comment_file, 'r', encoding='utf-8') as f:
                            comment_text = f.read().strip()
                    except:
                        pass

                title = title_template.replace("[영상명]", folder_name)
                tags = tags_template.replace("[영상명]", folder_name)
                description = desc_template.replace("[영상명]", folder_name)
                if comment_text:
                    description = f"{description}\n\n{comment_text}"

                # 각 영상마다 브라우저 새로 시작
                uploader = None
                try:
                    self.gui.logger.log(f"  🌐 브라우저 시작 중...")
                    uploader = YouTubeUploader(profile_path, self.gui.logger, self.wait_times)

                    # 로그인
                    if not uploader.login_if_needed(email, password):
                        self.gui.logger.log(f"  ❌ 로그인 실패")
                        total_failed += 1
                        continue

                    # 업로드
                    video_url = uploader.upload_video(
                        video_file,
                        thumbnail_file if os.path.exists(thumbnail_file) else None,
                        title,
                        description,
                        tags
                    )

                    # 업로드 성공은 YouTube 영상 URL이 확실히 확인된 경우에만 인정한다.
                    if not isinstance(video_url, str) or not video_url.startswith((
                            "http://www.youtube.com/watch?v=",
                            "https://www.youtube.com/watch?v=",
                            "http://youtube.com/watch?v=",
                            "https://youtube.com/watch?v=",
                            "http://youtu.be/",
                            "https://youtu.be/"
                    )):
                        self.gui.logger.log("  ❌ 업로드 확정 실패: 유효한 YouTube 영상 URL을 확인하지 못했습니다.")
                        total_failed += 1
                    else:
                        if comment_text:
                            wait_time = random.uniform(self.wait_times["medium"][0], self.wait_times["medium"][1])
                            time.sleep(wait_time)
                            uploader.add_pinned_comment(video_url, comment_text)

                        self.rename_completed_folder(folder_path)
                        total_success += 1

                        # 발행량 업데이트
                        self.gui.root.after(0, self.gui.refresh_account_list)

                except Exception as e:
                    self.gui.logger.log(f"  ❌ 업로드 실패: {e}")
                    total_failed += 1

                finally:
                    # 브라우저 종료
                    if uploader:
                        try:
                            self.gui.logger.log(f"  🔚 브라우저 종료 중...")
                            uploader.close()
                        except Exception as e:
                            self.gui.logger.log(f"  ⚠ 브라우저 종료 중 오류: {e}")

                # 영상 간격 대기
                if idx < len(video_folders):
                    wait_minutes = self.upload_interval
                    self.gui.logger.log(f"다음 영상까지 {wait_minutes}분 대기...")
                    time.sleep(wait_minutes * 60)

        self.gui.logger.log("\n" + "=" * 70)
        self.gui.logger.log("전체 작업 완료!")
        self.gui.logger.log(f"성공: {total_success}개 ✓ / 실패: {total_failed}개 ✗")
        self.gui.logger.log("=" * 70)


class YouTubeUploader:
    def __init__(self, profile_path, logger, wait_times):
        """Chrome 브라우저 초기화"""
        self.logger = logger
        self.wait_times = wait_times
        options = webdriver.ChromeOptions()
        options.add_argument(f"--user-data-dir={profile_path}")
        options.add_argument("--start-maximized")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option('useAutomationExtension', False)

        self.driver = webdriver.Chrome(options=options)
        self.wait = WebDriverWait(self.driver, 30)

    def get_random_wait(self, wait_type):
        """대기 시간 랜덤 생성"""
        wait_range = self.wait_times.get(wait_type, [2, 5])
        return random.uniform(wait_range[0], wait_range[1])

    def login_if_needed(self, email, password):
        """자동 로그인"""
        self.logger.log(f"YouTube Studio 접속 중... ({email})")
        self.driver.get("https://studio.youtube.com")
        time.sleep(self.get_random_wait("long"))

        try:
            self.driver.find_element(By.XPATH, "//ytcp-icon-button[@id='upload-icon']")
            self.logger.log(f"✓ 이미 로그인됨: {email}")
            return True
        except:
            pass

        self.logger.log(f"로그인 시작: {email}")

        try:
            #email_input = self.wait.until(EC.presence_of_element_located((By.XPATH, "//input[@type='email']")))
            email_input = self.wait.until(EC.presence_of_element_located((By.XPATH, "//input[@id='identifierId']")))
            email_input.clear()
            email_input.send_keys(email)
            time.sleep(self.get_random_wait("short"))

            try:
                next_button = self.driver.find_element(By.XPATH, "//button[@id='identifierNext']")
                next_button.click()
            except:
                next_button = self.driver.find_element(By.XPATH, "//button[.//span[contains(text(), '다음')]]")
                next_button.click()

            time.sleep(self.get_random_wait("long"))

            password_input = self.wait.until(EC.presence_of_element_located((By.XPATH, "//input[@type='password']")))
            password_input.clear()
            password_input.send_keys(password)
            time.sleep(self.get_random_wait("short"))

            try:
                next_button = self.driver.find_element(By.XPATH, "//button[@id='passwordNext']")
                next_button.click()
            except:
                next_button = self.driver.find_element(By.XPATH, "//button[.//span[contains(text(), '다음')]]")
                next_button.click()

            time.sleep(self.get_random_wait("long"))

            max_wait = 60
            waited = 0
            while waited < max_wait:
                try:
                    self.driver.find_element(By.XPATH, "//ytcp-icon-button[@id='upload-icon']")
                    self.logger.log("✓ 로그인 성공!")
                    return True
                except:
                    current_url = self.driver.current_url
                    if "challenge" in current_url or "signin/v2/challenge" in current_url or "authzen" in current_url:
                        if waited == 0:
                            self.logger.log("⚠ 2단계 인증 필요 - 수동으로 인증해주세요")
                    time.sleep(2)
                    waited += 2

            self.logger.log("❌ 로그인 시간 초과")
            return False

        except Exception as e:
            self.logger.log(f"❌ 로그인 실패: {e}")
            return False

    def upload_video(self, video_path, thumbnail_path, title, description, tags):
        """영상 업로드"""
        self.logger.log(f"  업로드 시작: {os.path.basename(video_path)}")

        self.driver.get("https://studio.youtube.com")
        time.sleep(self.get_random_wait("medium"))

        try:
            create_button = self.wait.until(
                EC.element_to_be_clickable((By.XPATH, "//ytcp-icon-button[@id='upload-icon']")))
            create_button.click()
            time.sleep(self.get_random_wait("short"))
        except Exception as e:
            self.logger.log(f"  ❌ 업로드 창 열기 실패: {e}")
            return False

        try:
            file_input = self.wait.until(EC.presence_of_element_located((By.XPATH, "//input[@type='file']")))
            file_input.send_keys(os.path.abspath(video_path))
            self.logger.log(f"  ✓ 영상 선택")
            time.sleep(self.get_random_wait("long"))
        except Exception as e:
            self.logger.log(f"  ❌ 업로드 실패: {e}")
            return False

        try:
            title_input = self.wait.until(
                EC.presence_of_element_located((By.XPATH, "//div[@id='textbox' and @aria-label]")))
            title_input.click()
            time.sleep(0.3)
            title_input.send_keys(Keys.CONTROL + "a")
            time.sleep(0.2)
            title_input.send_keys(Keys.BACKSPACE)
            time.sleep(0.3)
            self.driver.execute_script("arguments[0].textContent = '';", title_input)
            time.sleep(0.3)
            title_input.click()
            time.sleep(0.2)
            title_input.send_keys(title)
            self.logger.log(f"  ✓ 제목 입력")
            time.sleep(self.get_random_wait("short"))
        except Exception as e:
            self.logger.log(f"  ❌ 제목 입력 실패: {e}")
            return False

        try:
            description_inputs = self.driver.find_elements(By.XPATH, "//div[@id='textbox']")
            if len(description_inputs) > 1:
                description_input = description_inputs[1]
                description_input.click()
                time.sleep(0.3)
                description_input.send_keys(Keys.CONTROL + "a")
                time.sleep(0.2)
                description_input.send_keys(Keys.BACKSPACE)
                time.sleep(0.3)
                self.driver.execute_script("arguments[0].textContent = '';", description_input)
                time.sleep(0.3)
                description_input.click()
                time.sleep(0.2)
                description_input.send_keys(description)
                self.logger.log(f"  ✓ 설명 입력")
                time.sleep(self.get_random_wait("short"))
        except Exception as e:
            self.logger.log(f"  ⚠ 설명 입력 실패: {e}")

        try:
            not_for_kids = self.wait.until(EC.element_to_be_clickable((By.NAME, "VIDEO_MADE_FOR_KIDS_NOT_MFK")))
            not_for_kids.click()
            self.logger.log(f"  ✓ 아동용 아닙니다")
            time.sleep(self.get_random_wait("short"))
        except Exception as e:
            self.logger.log(f"  ❌ 아동용 설정 실패: {e}")
            return False

        if thumbnail_path and os.path.exists(thumbnail_path):
            try:
                time.sleep(self.get_random_wait("medium"))
                thumbnail_input = self.driver.find_element(By.XPATH, "//input[@id='file-loader']")
                thumbnail_input.send_keys(os.path.abspath(thumbnail_path))
                self.logger.log("  ✓ 썸네일 업로드")
                time.sleep(self.get_random_wait("long"))
            except Exception as e:
                self.logger.log(f"  ⚠ 썸네일 실패: {e}")

        try:
            more_button = self.driver.find_element(By.XPATH, "//ytcp-button[@id='toggle-button']")
            if more_button:
                more_button.click()
                time.sleep(self.get_random_wait("short"))
        except:
            pass

        if tags:
            try:
                tags_input = self.driver.find_element(By.XPATH, "//input[@aria-label='태그']")
                tags_input.send_keys(tags)
                self.logger.log(f"  ✓ 태그 입력")
                time.sleep(self.get_random_wait("short"))
            except Exception as e:
                self.logger.log(f"  ⚠ 태그 실패: {e}")

        for i in range(3):
            try:
                next_button = self.wait.until(
                    EC.element_to_be_clickable((By.XPATH, "//ytcp-button[@id='next-button']")))
                next_button.click()
                time.sleep(self.get_random_wait("medium"))
            except:
                pass

        try:
            public_radio = self.wait.until(EC.element_to_be_clickable((By.NAME, "PUBLIC")))
            public_radio.click()
            self.logger.log(f"  ✓ 즉시 공개")
            time.sleep(self.get_random_wait("short"))
        except Exception as e:
            self.logger.log(f"  ❌ 공개 설정 실패: {e}")
            return False

        try:
            publish_button = self.wait.until(EC.element_to_be_clickable((By.XPATH, "//ytcp-button[@id='done-button']")))
            publish_button.click()
            time.sleep(self.get_random_wait("long"))
        except Exception as e:
            self.logger.log(f"  ❌ 게시 버튼 처리 실패: {e}")
            return False

        video_link_selectors = [
            "//a[contains(@class, 'style-scope ytcp-video-share-dialog')]",
            "//a[contains(@href, 'youtube.com/watch?v=')]",
            "//a[contains(@href, 'youtu.be/')]",
        ]
        for selector in video_link_selectors:
            try:
                video_link = self.wait.until(EC.presence_of_element_located((By.XPATH, selector)))
                video_url = (video_link.get_attribute('href') or "").strip()
                if video_url.startswith(("http://", "https://")) and (
                        "youtube.com/watch?v=" in video_url or "youtu.be/" in video_url):
                    self.logger.log(f"  ✓ 업로드 완료 확인: {video_url}")
                    return video_url
            except Exception:
                continue

        self.logger.log("  ❌ 업로드 확정 실패: 게시 후 영상 URL을 확인할 수 없습니다.")
        return False

    def add_pinned_comment(self, video_url, comment_text):
        """고정 댓글 추가"""
        if not comment_text:
            return

        self.logger.log(f"  고정 댓글 추가 중...")
        self.driver.get(video_url)
        time.sleep(self.get_random_wait("long"))

        try:
            self.driver.execute_script("window.scrollTo(0, 800);")
            time.sleep(self.get_random_wait("medium"))

            placeholder_xpaths = [
                "//ytd-comments//div[@id='placeholder-area']",
                "//div[@id='placeholder-area' and contains(@class, 'ytd-comment-simplebox-renderer')]",
                "//yt-formatted-string[@id='simplebox-placeholder' and @role='textbox']",
                "//div[@id='placeholder-area']",
            ]
            for xp in placeholder_xpaths:
                try:
                    placeholder = self.driver.find_element(By.XPATH, xp)
                    try:
                        placeholder.click()
                    except:
                        self.driver.execute_script("arguments[0].click();", placeholder)
                    time.sleep(self.get_random_wait("medium"))
                    break
                except:
                    pass

            success = self.driver.execute_script("""
                const inputXPs = [
                    "//ytd-comments//div[@id='contenteditable-root' and @contenteditable='true']",
                    "//ytd-commentbox//div[@id='contenteditable-root' and @contenteditable='true']",
                    "//ytd-comment-simplebox-renderer//div[@id='contenteditable-root' and @contenteditable='true']",
                    "//div[@id='contenteditable-root' and @contenteditable='true']",
                ];
                let editor = null;
                for (const xp of inputXPs) {
                    const result = document.evaluate(xp, document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null);
                    editor = result.singleNodeValue;
                    if (editor) break;
                }
                if (editor) {
                    editor.focus();
                    document.execCommand('selectAll', false, null);
                    document.execCommand('insertText', false, arguments[0]);
                    if (!editor.innerText.trim()) {
                        editor.textContent = arguments[0];
                        editor.dispatchEvent(new InputEvent('input', {bubbles:true}));
                        editor.dispatchEvent(new Event('change', {bubbles:true}));
                    }
                    return true;
                }
                return false;
            """, comment_text)

            if not success:
                raise RuntimeError("댓글 입력 실패")

            time.sleep(self.get_random_wait("medium"))

            submitted = self.driver.execute_script("""
                const submitXPs = [
                    "//ytd-comments//ytd-commentbox//*[@id='submit-button']//button",
                    "//ytd-commentbox//ytd-button-renderer[@id='submit-button']//button[@aria-label='댓글']",
                    "//ytd-button-renderer[@id='submit-button']//button[@aria-label='댓글']",
                    "//ytd-button-renderer[@id='submit-button']//button[.//span[normalize-space()='댓글']]",
                    "//ytd-comment-simplebox-renderer//*[@id='submit-button']//button",
                    "//ytd-commentbox//*[@id='submit-button']//button",
                    "//*[@id='submit-button']//button",
                ];
                for (const xp of submitXPs) {
                    const result = document.evaluate(xp, document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null);
                    const btn = result.singleNodeValue;
                    if (btn) {
                        btn.click();
                        return true;
                    }
                }
                return false;
            """)

            if not submitted:
                raise RuntimeError("댓글 게시 실패")

            time.sleep(self.get_random_wait("long"))

            try:
                self.driver.refresh()
                time.sleep(self.get_random_wait("long"))
                self.driver.execute_script("window.scrollTo(0, 800);")
                time.sleep(self.get_random_wait("medium"))

                more_button_xpaths = [
                    "(//ytd-comment-thread-renderer)[1]//button[@id='button' and @aria-label='작업 메뉴']",
                    "(//ytd-comment-thread-renderer)[1]//yt-icon-button[@id='button']",
                    "(//ytd-comment-thread-renderer)[1]//*[@id='button' and (@aria-label='작업 메뉴' or self::button or self::yt-icon-button)]",
                ]
                more_button = None
                for xp in more_button_xpaths:
                    try:
                        more_button = self.wait.until(EC.element_to_be_clickable((By.XPATH, xp)))
                        break
                    except:
                        pass

                if not more_button:
                    raise RuntimeError("작업 메뉴 버튼 찾기 실패")

                try:
                    more_button.click()
                except:
                    self.driver.execute_script("arguments[0].click();", more_button)
                time.sleep(self.get_random_wait("short"))

                pin_button_xpaths = [
                    "//tp-yt-paper-listbox//ytd-menu-navigation-item-renderer[.//yt-formatted-string[normalize-space()='고정']]",
                    "//ytd-menu-popup-renderer//ytd-menu-navigation-item-renderer[.//yt-formatted-string[normalize-space()='고정']]",
                    "//tp-yt-paper-listbox//ytd-menu-navigation-item-renderer[contains(., '고정')]",
                    "//ytd-menu-navigation-item-renderer[contains(., '고정')]",
                ]
                pin_button = None
                for xp in pin_button_xpaths:
                    try:
                        pin_button = self.wait.until(EC.element_to_be_clickable((By.XPATH, xp)))
                        break
                    except:
                        pass

                if not pin_button:
                    raise RuntimeError("고정 버튼 찾기 실패")

                try:
                    pin_button.click()
                except:
                    self.driver.execute_script("arguments[0].click();", pin_button)
                time.sleep(self.get_random_wait("short"))

                try:
                    confirm_button = self.driver.find_element(By.XPATH,
                                                              "//yt-button-renderer[@id='confirm-button']//button")
                    confirm_button.click()
                    time.sleep(self.get_random_wait("short"))
                except:
                    pass

                self.logger.log("  ✓ 댓글 고정 완료")
            except Exception as e:
                self.logger.log(f"  ⚠ 댓글 고정 실패 (댓글은 작성됨)")

        except Exception as e:
            self.logger.log(f"  ❌ 댓글 추가 실패: {e}")

    def close(self):
        """브라우저 종료"""
        try:
            self.driver.quit()
        except:
            pass


def main():
    """메인 실행"""
    root = tk.Tk()
    app = YouTubeUploaderGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()