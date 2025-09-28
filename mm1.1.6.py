import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
from tkcalendar import DateEntry
import sqlite3, datetime, os
from collections import defaultdict
import tkinter.font as tkfont

DB_FILE = "expense.db"

# ---------------- Helpers ----------------
MM_DIGITS = "၀၁၂၃၄၅၆၇၈၉"
EN_DIGITS = "0123456789"

def to_myanmar_num(n):
    return str(n).translate(str.maketrans(EN_DIGITS, MM_DIGITS))

def mmize(s: str) -> str:
    """Translate ASCII digits in any string to Myanmar digits."""
    if s is None:
        return ""
    return str(s).translate(str.maketrans(EN_DIGITS, MM_DIGITS))

def en_number_string(s: str) -> str:
    """Normalize user input numbers: accept Myanmar digits and commas."""
    if s is None:
        return ""
    s = str(s)
    trans = str.maketrans(MM_DIGITS + ",", EN_DIGITS + ",")
    return s.translate(trans).replace(",", "").strip()

def format_amount(n):
    """Format number with thousand separator (ASCII digits)."""
    try:
        return f"{int(round(float(n))):,}"
    except:
        return str(n)

def format_amount_mm(n):
    """Thousand separator then Myanmar digits."""
    return mmize(format_amount(n))

def date_no_zeroes(d: datetime.date) -> str:
    """'29-9-2025' (no leading zeros, ASCII)"""
    return f"{d.day}-{d.month}-{d.year}"

def pick_myanmar_font():
    """Pick a Myanmar-capable Tk font if available (for on-screen widgets)."""
    candidates = ("Pyidaungsu", "Noto Sans Myanmar UI", "Noto Sans Myanmar",
                  "Myanmar Text", "Myanmar MN")
    for fam in candidates:
        try:
            _ = tkfont.Font(family=fam, size=11)  # probe
            return fam
        except tk.TclError:
            continue
    return None  # fallback to default

def find_myanmar_ttf():
    """
    Try to locate a Myanmar-capable TTF/OTF on common paths for PDF embedding.
    Returns a full path or None.
    """
    candidates_names = [
        "pyidaungsu", "noto sans myanmar", "myanmar text", "myanmar mn", "noto sans myanmar ui"
    ]
    search_dirs = []
    # Windows
    if os.name == "nt":
        search_dirs += [r"C:\Windows\Fonts"]
    # macOS
    search_dirs += ["/Library/Fonts", "/System/Library/Fonts", os.path.expanduser("~/Library/Fonts")]
    # Linux common
    search_dirs += ["/usr/share/fonts", "/usr/local/share/fonts", os.path.expanduser("~/.fonts")]

    seen = set()
    for base in search_dirs:
        if not os.path.isdir(base):
            continue
        for root, _, files in os.walk(base):
            for fn in files:
                ext = os.path.splitext(fn)[1].lower()
                if ext not in (".ttf", ".otf"): 
                    continue
                low = fn.lower()
                if any(name in low for name in candidates_names):
                    full = os.path.join(root, fn)
                    if full not in seen:
                        return full
    return None

# ---------------- Database ----------------
class Database:
    def __init__(self, path=DB_FILE):
        self.conn = sqlite3.connect(path)
        self._create_tables()

    def _col_exists(self, table, colname):
        cur = self.conn.cursor()
        cur.execute(f"PRAGMA table_info({table})")
        return any(r[1] == colname for r in cur.fetchall())

    def _create_tables(self):
        cur = self.conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE,
                password TEXT
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                date TEXT,
                description TEXT,
                amount REAL
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS incomes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                date TEXT,
                description TEXT,
                amount REAL
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS month_summary (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                year INTEGER,
                month INTEGER,
                total REAL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        self.conn.commit()

        # ---- Schema migration: add 'note' columns if missing ----
        if not self._col_exists("expenses", "note"):
            cur.execute("ALTER TABLE expenses ADD COLUMN note TEXT DEFAULT ''")
        if not self._col_exists("incomes", "note"):
            cur.execute("ALTER TABLE incomes ADD COLUMN note TEXT DEFAULT ''")
        self.conn.commit()

        # Default admin
        cur.execute("SELECT COUNT(*) FROM users")
        if cur.fetchone()[0] == 0:
            cur.execute("INSERT INTO users(username,password) VALUES(?,?)", ("admin","1234"))
            self.conn.commit()

    # ---- Sign Up API ----
    def create_user(self, username, password):
        u = (username or "").strip()
        p = (password or "")
        if not u or not p:
            return False, "Username / Password ထည့်ပါ"
        cur = self.conn.cursor()
        try:
            cur.execute("INSERT INTO users(username, password) VALUES(?, ?)", (u, p))
            self.conn.commit()
            return True, None
        except sqlite3.IntegrityError:
            return False, "ဤ Username နာမည်ရှိပြီးသား ဖြစ်နေပါသည်"

    def verify_user(self, username, password):
        cur = self.conn.cursor()
        cur.execute("SELECT id FROM users WHERE username=? AND password=?", (username,password))
        row = cur.fetchone()
        return row[0] if row else None

    # Expense functions
    def add_expense(self, user_id, date_str, desc, amount, note=""):
        cur = self.conn.cursor()
        cur.execute("INSERT INTO expenses(user_id,date,description,amount,note) VALUES(?,?,?,?,?)",
                    (user_id,date_str,desc,amount,note))
        self.conn.commit()
        return cur.lastrowid

    def update_expense(self, exp_id, desc, amount, note=""):
        cur = self.conn.cursor()
        cur.execute("UPDATE expenses SET description=?, amount=?, note=? WHERE id=?",
                    (desc,amount,note,exp_id))
        self.conn.commit()

    def delete_expense(self, exp_id):
        cur = self.conn.cursor()
        cur.execute("DELETE FROM expenses WHERE id=?", (exp_id,))
        self.conn.commit()

    def get_expenses(self, user_id):
        cur = self.conn.cursor()
        cur.execute("SELECT id,date,description,amount,note FROM expenses WHERE user_id=? ORDER BY date ASC", (user_id,))
        return cur.fetchall()

    def get_total(self, user_id):
        cur = self.conn.cursor()
        cur.execute("SELECT SUM(amount) FROM expenses WHERE user_id=?", (user_id,))
        return cur.fetchone()[0] or 0

    # NEW: month-to-date total (expenses)
    def get_total_expenses_by_month(self, user_id, year: int, month: int):
        cur = self.conn.cursor()
        cur.execute("""
            SELECT SUM(amount) FROM expenses
            WHERE user_id=? AND strftime('%Y',date)=? AND strftime('%m',date)=?
        """, (user_id, str(year), f"{month:02d}"))
        return cur.fetchone()[0] or 0

    # Income functions
    def add_income(self, user_id, date_str, amount, desc="Income", note=""):
        cur = self.conn.cursor()
        cur.execute("INSERT INTO incomes(user_id,date,description,amount,note) VALUES(?,?,?,?,?)",
                    (user_id, date_str, desc, amount, note))
        self.conn.commit()
        return cur.lastrowid

    def update_income(self, inc_id, amount, desc="Income", note=""):
        cur = self.conn.cursor()
        cur.execute("UPDATE incomes SET description=?, amount=?, note=? WHERE id=?",
                    (desc, amount, note, inc_id))
        self.conn.commit()

    def delete_income(self, inc_id):
        cur = self.conn.cursor()
        cur.execute("DELETE FROM incomes WHERE id=?", (inc_id,))
        self.conn.commit()

    def get_incomes_by_month(self, user_id, year:int, month:int):
        cur = self.conn.cursor()
        cur.execute("""SELECT id,date,description,amount,note
                       FROM incomes
                       WHERE user_id=? AND strftime('%Y',date)=? AND strftime('%m',date)=?
                       ORDER BY date ASC""",
                    (user_id, str(year), f"{month:02d}"))
        return cur.fetchall()

    # Month-end functions (expenses only, unchanged behavior)
    def close_month(self, user_id, year:int, month:int):
        cur = self.conn.cursor()
        cur.execute("""
            SELECT SUM(amount) FROM expenses
            WHERE user_id=? AND strftime('%Y', date)=? AND strftime('%m', date)=?
        """, (user_id, str(year), f"{month:02d}"))
        total = cur.fetchone()[0] or 0
        cur.execute("""
            INSERT INTO month_summary(user_id,year,month,total) VALUES(?,?,?,?)
        """,(user_id,year,month,total))
        self.conn.commit()
        return total

    def start_new_month(self, user_id, year:int, month:int):
        return True

    def get_month_summary(self, user_id):
        cur = self.conn.cursor()
        cur.execute("""SELECT id,year,month,total
                       FROM month_summary
                       WHERE user_id=?
                       ORDER BY year DESC, month DESC""", (user_id,))
        return cur.fetchall()

    def get_expenses_by_month(self, user_id, year:int, month:int):
        cur = self.conn.cursor()
        cur.execute("""SELECT id,date,description,amount,note
                       FROM expenses
                       WHERE user_id=? AND strftime('%Y',date)=? AND strftime('%m',date)=?
                       ORDER BY date ASC""",
                    (user_id,str(year),f"{month:02d}"))
        return cur.fetchall()

# ---------------- App ----------------
class ExpenseApp:
    def __init__(self, root, db, user_id):
        self.root = root
        self.db = db
        self.user_id = user_id
        self.root.title("ငွေအသုံးစာရင်းမှတ်တမ်း")

        # nicer base background + theme
        self.root.configure(bg="#eef2f7")
        self._init_style()

        # window size
        self.root.geometry("1280x720")
        self.root.minsize(1100, 640)

        # Active month (UI)
        today = datetime.date.today()
        self.current_year = today.year
        self.current_month = today.month

        # Track last updated row (to bold)
        self._last_kind = None   # "E" or "I"
        self._last_id = None

        # Fonts (Myanmar-capable for consistent numerals)
        fam = pick_myanmar_font()
        try:
            if fam:
                self.number_font = tkfont.Font(family=fam, size=11)
                self.number_font_bold = tkfont.Font(family=fam, size=11, weight="bold")
                self.row_font = tkfont.Font(family=fam, size=11)
                self.heading_font = tkfont.Font(family=fam, size=11, weight="bold")
            else:
                raise tk.TclError
        except tk.TclError:
            self.number_font = tkfont.Font(size=11)
            self.number_font_bold = tkfont.Font(size=11, weight="bold")
            self.row_font = tkfont.Font(size=11)
            self.heading_font = tkfont.Font(size=11, weight="bold")

        self._build_ui()
        self.refresh()
        self.refresh_summary()

        # ---- App-wide bottom status bar ----
        self._build_status_bar(self.root)

    def _init_style(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except:
            pass
        # Accent button
        style.configure("Accent.TButton", padding=(12, 8), background="#0ea5e9",
                        foreground="white", font=("Pyidaungsu", 11, "bold"))
        style.map("Accent.TButton", background=[("active", "#0284c7")])
        # Normal button
        style.configure("TButton", padding=(10, 7), font=("Pyidaungsu", 11))
        # Card frame
        style.configure("Card.TFrame", background="#ffffff")
        style.configure("Subtle.TFrame", background="#eef2f7")
        # Treeview fonts (Myanmar-capable)
        fam = pick_myanmar_font() or "TkDefaultFont"
        style.configure("Treeview", font=(fam, 11))
        style.configure("Treeview.Heading", font=(fam, 11, "bold"))
        # Footer bar styles
        style.configure("Footer.TFrame", background="#0f172a")
        style.configure("Footer.TLabel", background="#0f172a", foreground="#e5e7eb", font=("Pyidaungsu", 10))

    def _build_status_bar(self, parent):
        """Persistent bottom bar with app info."""
        self.statusbar = ttk.Frame(parent, style="Footer.TFrame")
        self.statusbar.pack(side="bottom", fill="x")
        text = "Developed by: Ko Phyo (NaYaKha), Updated at 28/09/2025, Version 1.1.6/"
        ttk.Label(self.statusbar, text=text, style="Footer.TLabel", anchor="center")\
            .pack(pady=2, fill="x")

    def _build_ui(self):
        # outer container
        outer = ttk.Frame(self.root, style="Subtle.TFrame", padding=8)
        outer.pack(fill="both", expand=True)

        tab_control = ttk.Notebook(outer)
        self.daily_tab = ttk.Frame(tab_control, style="Subtle.TFrame")
        self.summary_tab = ttk.Frame(tab_control, style="Subtle.TFrame")
        tab_control.add(self.daily_tab, text="နေ့စဉ်အသုံး")
        tab_control.add(self.summary_tab, text="လစဉ်အသုံး")
        tab_control.pack(expand=1, fill="both")

        # ---------------- Daily Tab ----------------
        # form card
        form_card = ttk.Frame(self.daily_tab, style="Card.TFrame", padding=12)
        form_card.pack(fill="x", padx=8, pady=(8, 4))

        for i in range(8):
            form_card.columnconfigure(i, weight=1)

        # Row 0: Date, Time, Amount
        ttk.Label(form_card, text="နေ့စွဲ", font=self.heading_font).grid(row=0, column=0, sticky="w", padx=4, pady=4)
        self.date_entry = DateEntry(form_card, width=12, background="darkblue", foreground="white", borderwidth=2)
        self.date_entry.set_date(datetime.date.today())
        self.date_entry.grid(row=0, column=1, sticky="we", padx=4, pady=4)

        ttk.Label(form_card, text="အချိန်", font=self.heading_font).grid(row=0, column=2, sticky="w", padx=4, pady=4)
        self.time_entry = ttk.Combobox(form_card, width=6,
                        values=[f"{h:02d}:{m:02d}" for h in range(24) for m in (0,30)])
        self.time_entry.set(datetime.datetime.now().strftime("%H:%M"))
        self.time_entry.grid(row=0, column=3, sticky="we", padx=4, pady=4)

        ttk.Label(form_card, text="ပမာဏ", font=self.heading_font).grid(row=0, column=4, sticky="w", padx=4, pady=4)
        self.amount_entry = ttk.Entry(form_card, font=self.number_font)
        self.amount_entry.grid(row=0, column=5, sticky="we", padx=4, pady=4)

        # Row 1: Desc (span 3), Note (span 3)
        ttk.Label(form_card, text="အကြောင်းအရာ", font=self.heading_font).grid(row=1, column=0, sticky="w", padx=4, pady=4)
        self.desc_entry = ttk.Entry(form_card, font=self.row_font)
        self.desc_entry.grid(row=1, column=1, columnspan=3, sticky="we", padx=4, pady=4)

        ttk.Label(form_card, text="မှတ်ချက်", font=self.heading_font).grid(row=1, column=4, sticky="w", padx=4, pady=4)
        self.note_entry = ttk.Entry(form_card, font=self.row_font)
        self.note_entry.grid(row=1, column=5, columnspan=3, sticky="we", padx=4, pady=4)

        # Row 2: Buttons bar
        btn_bar = ttk.Frame(form_card, style="Subtle.TFrame")
        btn_bar.grid(row=2, column=0, columnspan=8, sticky="we", pady=(6, 2))
        for i in range(4): btn_bar.columnconfigure(i, weight=1)

        ttk.Button(btn_bar, text="သုံးငွေမှတ်မယ်", style="Accent.TButton", command=self.new_entry)\
            .grid(row=0, column=0, sticky="we", padx=4)
        ttk.Button(btn_bar, text="ဝင်ငွေမှတ်မယ်", style="Accent.TButton", command=self.add_income)\
            .grid(row=0, column=1, sticky="we", padx=4)
        ttk.Button(btn_bar, text="ဖျက်မယ်", command=self.delete_entry)\
            .grid(row=0, column=2, sticky="we", padx=4)
        ttk.Button(btn_bar, text="လချုပ်စာရင်း ချုပ်မယ်", command=self.close_month_ui)\
            .grid(row=0, column=3, sticky="we", padx=4)

        # Treeview card
        tree_card = ttk.Frame(self.daily_tab, style="Card.TFrame", padding=(8, 6))
        tree_card.pack(fill="both", expand=True, padx=8, pady=(4, 8))

        cols = ("id","no","date","time","desc","income","expense","balance","note")
        self.tree = ttk.Treeview(tree_card, columns=cols, show="headings")
        # headings (center where asked)
        self.tree.heading("no", text="စဉ်", anchor="center")
        self.tree.heading("date", text="ရက်စွဲ", anchor="center")
        self.tree.heading("time", text="အချိန်", anchor="center")
        self.tree.heading("desc", text="အကြောင်းအရာ", anchor="center")
        self.tree.heading("income", text="ဝင်ငွေ", anchor="center")
        self.tree.heading("expense", text="သုံးငွေ", anchor="center")
        self.tree.heading("balance", text="လက်ကျန်ငွေ", anchor="center")
        self.tree.heading("note", text="မှတ်ချက်", anchor="center")

        # sizing & alignment (note column centered)
        self.tree.column("id", width=0, stretch=False)
        self.tree.column("no", width=66, anchor="center")
        self.tree.column("date", width=120, anchor="center")
        self.tree.column("time", width=92, anchor="center")
        self.tree.column("desc", width=360, anchor="w")
        self.tree.column("income", width=130, anchor="e")
        self.tree.column("expense", width=130, anchor="e")
        self.tree.column("balance", width=150, anchor="e")
        self.tree.column("note", width=240, anchor="center")

        self.tree.pack(fill=tk.BOTH, expand=True)

        # tags for styling
        self.tree.tag_configure("sep", foreground="#64748b", font=self.row_font)
        self.tree.tag_configure("bold", font=self.number_font_bold)

        self.tree.bind("<Double-1>",self.on_double_click)

        # footer status (inside Daily tab)
        footer = ttk.Frame(self.daily_tab, style="Subtle.TFrame")
        footer.pack(fill="x", padx=8, pady=(0, 8))
        self.total_var = tk.StringVar()
        ttk.Label(footer, textvariable=self.total_var, font=("Pyidaungsu", 13, "bold")).pack(side="left")
        self.notice_var = tk.StringVar()
        ttk.Label(footer, textvariable=self.notice_var, foreground="#0ea5e9",
                  font=("Pyidaungsu", 11, "italic")).pack(side="right")

        # ---------------- Summary Tab ----------------
        sum_card = ttk.Frame(self.summary_tab, style="Card.TFrame", padding=(8, 6))
        sum_card.pack(fill="both", expand=True, padx=8, pady=8)

        self.summary_tree = ttk.Treeview(sum_card, columns=("id","month","total"), show="headings")
        self.summary_tree.heading("month",text="လ/နှစ်", anchor="center")
        self.summary_tree.heading("total",text="စုစုပေါင်း", anchor="center")
        self.summary_tree.column("id", width=0, stretch=False)
        self.summary_tree.column("month", anchor="center", width=160)
        self.summary_tree.column("total", anchor="e", width=180)
        self.summary_tree.pack(fill=tk.BOTH, expand=True)
        self.summary_tree.bind("<Double-1>", self.show_month_details)

        # Export buttons
        exp_btn_bar = ttk.Frame(self.summary_tab, style="Subtle.TFrame")
        exp_btn_bar.pack(pady=(0,10))
        ttk.Button(exp_btn_bar, text="Export TXT", style="Accent.TButton",
                   command=self.export_selected_month_txt).grid(row=0, column=0, padx=6)
        ttk.Button(exp_btn_bar, text="Export PDF", style="Accent.TButton",
                   command=self.export_selected_month_pdf).grid(row=0, column=1, padx=6)

    # ---------------- Helpers ----------------
    def _compose_dt(self):
        return f"{self.date_entry.get_date().strftime('%Y-%m-%d')} {self.time_entry.get()}"

    def _group_month_data(self, year:int, month:int):
        """Return dicts of incomes/expenses grouped by date, sorted by time."""
        exps = self.db.get_expenses_by_month(self.user_id, year, month)
        incs = self.db.get_incomes_by_month(self.user_id, year, month)

        exp_by_day, inc_by_day = defaultdict(list), defaultdict(list)
        for row in exps:
            if len(row) == 5:
                exp_id, date_str, desc, amount, note = row
            else:
                exp_id, date_str, desc, amount = row
                note = ""
            dt = datetime.datetime.strptime(date_str,"%Y-%m-%d %H:%M")
            exp_by_day[dt.date()].append(("E", exp_id, dt, desc, float(amount), note))
        for row in incs:
            if len(row) == 5:
                inc_id, date_str, desc, amount, note = row
            else:
                inc_id, date_str, desc, amount = row
                note = ""
            dt = datetime.datetime.strptime(date_str,"%Y-%m-%d %H:%M")
            inc_by_day[dt.date()].append(("I", inc_id, dt, desc, float(amount), note))

        for d in exp_by_day: exp_by_day[d].sort(key=lambda r: r[2])
        for d in inc_by_day: inc_by_day[d].sort(key=lambda r: r[2])
        all_days = sorted(set(exp_by_day.keys()) | set(inc_by_day.keys()))
        return exp_by_day, inc_by_day, all_days

    def _render_table_like_daily(self, tree_widget, year:int, month:int, continuous_balance=True):
        """
        Render with incomes first, then expenses, per-day numbering (restart at 1),
        monthly carryover balance, and a date-prefixed daily total row.
        Uses Myanmar digits in all numbers.
        """
        tree_widget.delete(*tree_widget.get_children())
        exp_by_day, inc_by_day, all_days = self._group_month_data(year, month)

        running_balance = 0  # monthly carryover
        for d in all_days:
            perday_no = 1
            balance = running_balance if continuous_balance else 0

            # incomes first
            for _, rid, dt, desc_text, amt, note in inc_by_day.get(d, []):
                balance += amt
                rowkey = f"I-{rid}"
                values = [
                    rowkey,
                    to_myanmar_num(perday_no),
                    mmize(dt.strftime("%d-%m-%Y")),
                    mmize(dt.strftime("%H:%M")),
                    desc_text or "Income",
                    format_amount_mm(amt),
                    "",
                    format_amount_mm(balance),
                    note or ""
                ]
                tags = ["bold"] if (self._last_kind=="I" and self._last_id==rid and tree_widget is self.tree) else []
                tree_widget.insert("", tk.END, values=values, tags=tuple(tags))
                perday_no += 1

            # expenses next
            day_exp_total = 0
            for _, rid, dt, desc, amt, note in exp_by_day.get(d, []):
                balance -= amt
                day_exp_total += amt
                rowkey = f"E-{rid}"
                values = [
                    rowkey,
                    to_myanmar_num(perday_no),
                    mmize(dt.strftime("%d-%m-%Y")),
                    mmize(dt.strftime("%H:%M")),
                    desc,
                    "",
                    format_amount_mm(amt),
                    format_amount_mm(balance),
                    note or ""
                ]
                tags = ["bold"] if (self._last_kind=="E" and self._last_id==rid and tree_widget is self.tree) else []
                tree_widget.insert("", tk.END, values=values, tags=tuple(tags))
                perday_no += 1

            # --- Daily total row (single-message in Desc only, no numeric columns) ---
            if inc_by_day.get(d, []) or exp_by_day.get(d, []):
                # '28-9-2025 Total Expenses: 25,000 Kyats' (numbers in Myanmar digits)
                desc_total_full = f"{mmize(date_no_zeroes(d))} Total Expenses: {format_amount_mm(day_exp_total)} Kyats"
                tree_widget.insert(
                    "",
                    tk.END,
                    values=["", "", "", "", desc_total_full, "", "", "", ""],
                    tags=("sep",),
                )
                # optional separator
                tree_widget.insert(
                    "",
                    tk.END,
                    values=["", "", "", "", "--------", "", "", "", ""],
                    tags=("sep",),
                )

            if continuous_balance:
                running_balance = balance

    # ---------------- Entry Functions ----------------
    def new_entry(self):
        dt_str = self._compose_dt()
        desc = self.desc_entry.get().strip()
        amount = en_number_string(self.amount_entry.get())
        note = self.note_entry.get().strip()
        if not desc:
            messagebox.showwarning("အမှား","သုံးငွေအကြောင်းအရာ ထည့်ပါ")
            return
        try:
            amt = float(amount)
            new_id = self.db.add_expense(self.user_id, dt_str, desc, amt, note)
            self._last_kind, self._last_id = "E", new_id
            self.refresh()
            self.desc_entry.delete(0,tk.END)
            self.amount_entry.delete(0,tk.END)
            self.note_entry.delete(0,tk.END)
            self.notice_var.set(f"{to_myanmar_num(int(round(amt)))} ကျပ် အသစ်ထည့်ပြီးပါပြီ ✔")
        except ValueError:
            messagebox.showerror("အမှား","ပမာဏမှန်မှန်ရေးပါ")

    def add_income(self):
        """Add income with description + optional note."""
        dt_str = self._compose_dt()
        desc = self.desc_entry.get().strip()
        amount = en_number_string(self.amount_entry.get())
        note = self.note_entry.get().strip()
        if not desc:
            messagebox.showwarning("အမှား","ဝင်ငွေ အတွက် အကြောင်းအရာထည့်ပါ")
            return
        try:
            amt = float(amount)
            new_id = self.db.add_income(self.user_id, dt_str, amt, desc=desc, note=note)
            self._last_kind, self._last_id = "I", new_id
            self.refresh()
            self.desc_entry.delete(0,tk.END)
            self.amount_entry.delete(0,tk.END)
            self.note_entry.delete(0,tk.END)
            self.notice_var.set(f"Income ({desc}) {to_myanmar_num(int(round(amt)))} ကျပ် ထည့်ပြီးပါပြီ ✔")
        except ValueError:
            messagebox.showerror("အမှား","ဝင်ငွေ ပမာဏမှန်မှန်ရေးပါ")

    def on_double_click(self,event):
        selected = self.tree.selection()
        if not selected: return
        item = self.tree.item(selected)
        row_id = item["values"][0]  # "E-5" or "I-3" or ""
        if not row_id:
            return  # daily totals / seps

        kind, real_id = row_id.split("-", 1)
        desc = item["values"][4]
        income_cell = item["values"][5]
        expense_cell = item["values"][6]
        note_cell = item["values"][8] if len(item["values"]) >= 9 else ""

        if kind == "I":
            # edit income: description + amount + note
            try:
                initial_amount = int(en_number_string(income_cell))
            except:
                initial_amount = en_number_string(income_cell)
            new_desc = simpledialog.askstring("Income ပြင်မယ်","အကြောင်းအရာ:",initialvalue=desc, parent=self.root)
            if new_desc is None: return
            new_desc = new_desc.strip()
            if not new_desc:
                messagebox.showerror("အမှား","အကြောင်းအရာ မလွတ်ခွင့်")
                return
            new_amount = simpledialog.askstring("Income ပြင်မယ်","Income ပမာဏ:",initialvalue=initial_amount, parent=self.root)
            if new_amount is None: return
            new_note = simpledialog.askstring("Income ပြင်မယ်","မှတ်ချက် (optional):",initialvalue=note_cell or "", parent=self.root)
            if new_note is None: new_note = note_cell or ""
            try:
                amt = float(en_number_string(new_amount))
                self.db.update_income(int(real_id), amt, desc=new_desc, note=new_note.strip())
                self._last_kind, self._last_id = "I", int(real_id)
                self.refresh()
                self.notice_var.set(f"Income ကို ({new_desc}) {to_myanmar_num(int(round(amt)))} ကျပ် ပြင်ပြီးပါပြီ ✔")
            except ValueError:
                messagebox.showerror("အမှား","ပမာဏမှန်မှန်ရေးပါ")
        else:
            # edit expense: description + amount + note
            try:
                initial_amount = int(en_number_string(expense_cell))
            except:
                initial_amount = en_number_string(expense_cell)
            new_desc = simpledialog.askstring("ပြင်မယ်","အသုံးအကြောင်းအရာ:",initialvalue=desc, parent=self.root)
            if new_desc is None: return
            new_amount = simpledialog.askstring("ပြင်မယ်","ပမာဏ:",initialvalue=initial_amount, parent=self.root)
            if new_amount is None: return
            new_note = simpledialog.askstring("ပြင်မယ်","မှတ်ချက် (optional):",initialvalue=note_cell or "", parent=self.root)
            if new_note is None: new_note = note_cell or ""
            new_desc = new_desc.strip()
            if not new_desc:
                messagebox.showerror("အမှား","အသုံးအကြောင်းအရာ မလွတ်ခွင့်")
                return
            try:
                amt = float(en_number_string(new_amount))
                self.db.update_expense(int(real_id), new_desc, amt, note=new_note.strip())
                self._last_kind, self._last_id = "E", int(real_id)
                self.refresh()
                self.notice_var.set(f"{to_myanmar_num(int(round(amt)))} ကျပ် ပြင်ပြီးပါပြီ ✔")
            except ValueError:
                messagebox.showerror("အမှား","ပမာဏမှန်မှန်ရေးပါ")

    def delete_entry(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("အမှား","ဖျက်လိုသည့် row ရွေးပါ")
            return
        item = self.tree.item(selected)
        row_id = item["values"][0]
        if not row_id:
            messagebox.showwarning("အမှား","စုစုပေါင်း / separator row ကို ဖျက်၍ မရပါ")
            return
        kind, real_id = row_id.split("-", 1)
        if messagebox.askyesno("ဖျက်မည်","အမှန်တကယ် ဖျက်မည်လား?"):
            if kind == "I":
                self.db.delete_income(int(real_id))
            else:
                self.db.delete_expense(int(real_id))
            self.refresh()
            self.notice_var.set("Row ဖျက်ပြီးပါပြီ ✔")

    # ---------------- Rendering ----------------
    def refresh(self):
        """Daily tab: show ONLY active month with Income/Expense and a CONTINUOUS monthly balance that carries across days."""
        self._render_table_like_daily(self.tree, self.current_year, self.current_month, continuous_balance=True)
        # Month-to-date total (expenses only) — resets to 0 when month changes
        month_total = self.db.get_total_expenses_by_month(self.user_id, self.current_year, self.current_month)
        self.total_var.set(f"စုစုပေါင်း: {format_amount_mm(month_total)} ကျပ်")

    # ---------------- Month-end ----------------
    def close_month_ui(self):
        month_rows = self.db.get_expenses_by_month(self.user_id, self.current_year, self.current_month)
        if not month_rows:
            messagebox.showwarning("အကြောင်းကြားချက်","ယခု ပြသနေသော လအတွက် expense entry မရှိသေးပါ။")
            return

        total = self.db.close_month(self.user_id, self.current_year, self.current_month)
        messagebox.showinfo("လချုပ် ချုပ်ပြီးပါပြီ",
                            f"{to_myanmar_num(self.current_month)}/{to_myanmar_num(self.current_year)} လ စုစုပေါင်း (သုံးငွေ): {format_amount_mm(total)} ကျပ်")

        if self.current_month < 12:
            self.current_month += 1
        else:
            self.current_month = 1
            self.current_year += 1

        try:
            self.date_entry.set_date(datetime.date(self.current_year, self.current_month, 1))
        except Exception:
            pass

        self._last_kind = self._last_id = None
        self.refresh()
        self.refresh_summary()
        self.notice_var.set("လအသစ်အတွက်စာရင်း စတင်မှတ်နိုင်ပါပြီ ✔  ယခင်လစာရင်းကို 'လစဉ်အသုံး' မှာကြည့်နိုင်ပါတယ်။")

    # ---------------- Monthly Summary ----------------
    def refresh_summary(self):
        self.summary_tree.delete(*self.summary_tree.get_children())
        summaries = self.db.get_month_summary(self.user_id)
        for sid, year, month, total in summaries:
            mm_label = f"{to_myanmar_num(month)}/{to_myanmar_num(year)}"
            self.summary_tree.insert("",tk.END,values=(sid, mm_label, format_amount_mm(total)))

    def show_month_details(self,event):
        selected = self.summary_tree.selection()
        if not selected: return
        item = self.summary_tree.item(selected)
        sid, month_year, _ = item["values"]
        # month_year is already mm digits like "၉/၂၀၂၅" — convert back for query
        parts = str(month_year).split("/")
        month = int(parts[0].translate(str.maketrans(MM_DIGITS, EN_DIGITS)))
        year = int(parts[1].translate(str.maketrans(MM_DIGITS, EN_DIGITS)))

        # Window with same table structure as Daily; continuous monthly balance
        win = tk.Toplevel(self.root)
        win.title(f"{month}/{year} အတွက် အသေးစိတ် (ဝင်ငွေ/သုံးငွေ/လက်ကျန်)")
        win.geometry("1100x620")
        cols = ("id","no","date","time","desc","income","expense","balance","note")
        tree = ttk.Treeview(win, columns=cols, show="headings")
        for cid, text, anchor, width in [
            ("no","စဉ်","center",66),
            ("date","ရက်စွဲ","center",120),
            ("time","အချိန်","center",92),
            ("desc","အကြောင်းအရာ","center",360),
            ("income","ဝင်ငွေ","center",130),
            ("expense","သုံးငွေ","center",130),
            ("balance","လက်ကျန်ငွေ","center",150),
            ("note","မှတ်ချက်","center",240),
        ]:
            tree.heading(cid, text=text, anchor=anchor)
            tree.column(cid, anchor=("center" if cid=="note" else anchor), width=width)
        tree.column("id", width=0, stretch=False)
        tree.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        tree.tag_configure("sep", foreground="#64748b", font=("Pyidaungsu",10,"italic"))

        self._render_table_like_daily(tree, year, month, continuous_balance=True)

    # ---------------- Export (TXT) ----------------
    def export_selected_month_txt(self):
        selected = self.summary_tree.selection()
        if not selected: 
            messagebox.showwarning("အကြောင်းကြားချက်","Export လုပ်မည့် လကိုရွေးပါ")
            return
        item = self.summary_tree.item(selected)
        sid, month_year, _ = item["values"]
        # month_year is Myanmar digits; convert back
        parts = str(month_year).split("/")
        month = int(parts[0].translate(str.maketrans(MM_DIGITS, EN_DIGITS)))
        year = int(parts[1].translate(str.maketrans(MM_DIGITS, EN_DIGITS)))

        exp_by_day, inc_by_day, all_days = self._group_month_data(year, month)

        filepath = filedialog.asksaveasfilename(defaultextension=".txt",filetypes=[("Text Files","*.txt")])
        if not filepath: return

        with open(filepath,"w",encoding="utf-8") as f:
            f.write("စဉ်\tရက်စွဲ\tအချိန်\tအကြောင်းအရာ\tဝင်ငွေ\tသုံးငွေ\tလက်ကျန်ငွေ\tမှတ်ချက်\n")

            running_balance = 0
            for d in all_days:
                perday_no = 1
                balance = running_balance
                day_exp_total = 0

                # incomes
                for _, rid, dt, desc_text, amt, note in inc_by_day.get(d, []):
                    balance += amt
                    f.write(
                        f"{to_myanmar_num(perday_no)}\t"
                        f"{mmize(dt.strftime('%d-%m-%Y'))}\t"
                        f"{mmize(dt.strftime('%H:%M'))}\t"
                        f"{desc_text or 'Income'}\t"
                        f"{format_amount_mm(amt)}\t\t"
                        f"{format_amount_mm(balance)}\t"
                        f"{note or ''}\n"
                    )
                    perday_no += 1

                # expenses
                for _, rid, dt, desc, amt, note in exp_by_day.get(d, []):
                    balance -= amt
                    day_exp_total += amt
                    f.write(
                        f"{to_myanmar_num(perday_no)}\t"
                        f"{mmize(dt.strftime('%d-%m-%Y'))}\t"
                        f"{mmize(dt.strftime('%H:%M'))}\t"
                        f"{desc}\t\t"
                        f"{format_amount_mm(amt)}\t"
                        f"{format_amount_mm(balance)}\t"
                        f"{note or ''}\n"
                    )
                    perday_no += 1

                # daily total row (Desc only)
                if inc_by_day.get(d, []) or exp_by_day.get(d, []):
                    desc_total_full = f"{mmize(date_no_zeroes(d))} Total Expenses: {format_amount_mm(day_exp_total)} Kyats"
                    # Only desc col filled; others blank
                    f.write(f"\t\t\t{desc_total_full}\t\t\t\t\n")
                    # separator line
                    f.write("\t\t\t--------\t\t\t\t\n")

                running_balance = balance

        messagebox.showinfo("Export","TXT Export ပြီးပါပြီ ✔")

    # ---------------- Export (PDF) ----------------
    def export_selected_month_pdf(self):
        # Lazy import / graceful error if reportlab is missing
        try:
            from reportlab.lib import colors
            from reportlab.lib.pagesizes import A4, landscape
            from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
            from reportlab.pdfbase import pdfmetrics
            from reportlab.pdfbase.ttfonts import TTFont
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        except ImportError:
            messagebox.showerror(
                "ReportLab မရှိပါ",
                "PDF ထုတ်/export လုပ်ရန် 'reportlab' library လိုအပ်ပါတယ်:\n\npip install reportlab"
            )
            return

        selected = self.summary_tree.selection()
        if not selected: 
            messagebox.showwarning("အကြောင်းကြားချက်","Export ပြုလုပ်မည့် လကိုရွေးခြယ်ပါ")
            return
        item = self.summary_tree.item(selected)
        sid, month_year, _ = item["values"]
        parts = str(month_year).split("/")
        month = int(parts[0].translate(str.maketrans(MM_DIGITS, EN_DIGITS)))
        year = int(parts[1].translate(str.maketrans(MM_DIGITS, EN_DIGITS)))

        exp_by_day, inc_by_day, all_days = self._group_month_data(year, month)

        # Choose / load a Myanmar Unicode font for PDF
        font_path = find_myanmar_ttf()
        if not font_path:
            if messagebox.askyesno("Myanmar Font မတွေ့ပါ", "PDF အတွက် Myanmar font တစ်ခု (TTF/OTF) ကိုရွေးချယ်သွင်းလိုပါသလား?"):
                chosen = filedialog.askopenfilename(filetypes=[("Font Files","*.ttf *.otf")])
                if chosen and os.path.exists(chosen):
                    font_path = chosen

        font_name = "Helvetica"
        if font_path:
            try:
                pdfmetrics.registerFont(TTFont("MMFont", font_path))
                font_name = "MMFont"
            except Exception as e:
                messagebox.showwarning("Font Register ပြဿနာ", f"Font ကို register မလုပ်နိုင်ပါ: {e}\nHelvetica ဖြင့် ဆက်လုပ်ပါမည်။")

        # Build table data
        header = ["စဉ်","ရက်စွဲ","အချိန်","အကြောင်းအရာ","ဝင်ငွေ","သုံးငွေ","လက်ကျန်ငွေ","မှတ်ချက်"]
        data = [header]
        running_balance = 0
        for d in all_days:
            perday_no = 1
            balance = running_balance
            day_exp_total = 0

            # incomes
            for _, rid, dt, desc_text, amt, note in inc_by_day.get(d, []):
                balance += amt
                row = [
                    to_myanmar_num(perday_no),
                    mmize(dt.strftime("%d-%m-%Y")),
                    mmize(dt.strftime("%H:%M")),
                    desc_text or "Income",
                    format_amount_mm(amt),
                    "",
                    format_amount_mm(balance),
                    note or ""
                ]
                data.append(row)
                perday_no += 1

            # expenses
            for _, rid, dt, desc, amt, note in exp_by_day.get(d, []):
                balance -= amt
                day_exp_total += amt
                row = [
                    to_myanmar_num(perday_no),
                    mmize(dt.strftime("%d-%m-%Y")),
                    mmize(dt.strftime("%H:%M")),
                    desc,
                    "",
                    format_amount_mm(amt),
                    format_amount_mm(balance),
                    note or ""
                ]
                data.append(row)
                perday_no += 1

            # daily totals (Desc only) + separator
            if inc_by_day.get(d, []) or exp_by_day.get(d, []):
                desc_total_full = f"{mmize(date_no_zeroes(d))} သုံးငွေစုစုပေါင်း  {format_amount_mm(day_exp_total)} Kyats"
                data.append(["", "", "", desc_total_full, "", "", "", ""])
                data.append(["", "", "", "--------", "", "", "", ""])
            running_balance = balance

        # File path
        filepath = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF Files","*.pdf")])
        if not filepath:
            return

        # Create PDF
        from reportlab.lib.enums import TA_LEFT
        doc = SimpleDocTemplate(filepath, pagesize=landscape(A4), leftMargin=18, rightMargin=18, topMargin=18, bottomMargin=18)
        elements = []

        # Title
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle("mm-title", parent=styles["Heading2"], fontName=font_name, alignment=TA_LEFT, leading=16)
        title = Paragraph(f"{to_myanmar_num(month)}/{to_myanmar_num(year)}အတွက်ဝင်ငွေ/သုံးငွေစာရင်းချုပ်", title_style)
        elements.append(title)
        elements.append(Spacer(1, 8))

        # Table with styles
        col_widths = [35, 80, 60, 320, 95, 95, 110, 160]
        from reportlab.platypus import Table, TableStyle
        tbl = Table(data, repeatRows=1, colWidths=col_widths)
        ts = TableStyle([
            ('FONT', (0,0), (-1,-1), font_name),
            ('FONTSIZE', (0,0), (-1,-1), 9),
            ('ALIGN', (0,0), (2,0), 'CENTER'),
            ('ALIGN', (3,0), (3,0), 'CENTER'),
            ('ALIGN', (4,0), (6,0), 'CENTER'),
            ('ALIGN', (7,0), (7,0), 'CENTER'),

            ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#e5e7eb')),
            ('TEXTCOLOR', (0,0), (-1,0), colors.HexColor('#111827')),
            ('LINEBELOW', (0,0), (-1,0), 0.8, colors.HexColor('#9ca3af')),

            # Body alignment
            ('ALIGN', (0,1), (2,-1), 'CENTER'),  # စဉ်, ရက်, အချိန်
            ('ALIGN', (3,1), (3,-1), 'LEFT'),    # အကြောင်းအရာ
            ('ALIGN', (4,1), (6,-1), 'RIGHT'),   # ဝင်ငွေ/သုံးငွေ/လက်ကျန်
            ('ALIGN', (7,1), (7,-1), 'CENTER'),  # မှတ်ချက်

            # Grid
            ('INNERGRID', (0,0), (-1,-1), 0.25, colors.HexColor('#d1d5db')),
            ('BOX', (0,0), (-1,-1), 0.5, colors.HexColor('#9ca3af')),
        ])

        # Style separator rows
        for r in range(1, len(data)):
            if len(data[r]) >= 4 and str(data[r][3]) == "--------":
                ts.add('TEXTCOLOR', (0,r), (-1,r), colors.HexColor('#6b7280'))
                ts.add('ITALIC', (0,r), (-1,r))

        tbl.setStyle(ts)
        elements.append(tbl)

        try:
            doc.build(elements)
            messagebox.showinfo("Export", "PDF Export အပြီး ✔")
        except Exception as e:
            messagebox.showerror("PDF Export မအောင်မြင်ပါ", f"PDF ဖိုင် မရေးနိုင်ပါ: {e}")

# ---------------- Login ----------------
class LoginWindow:
    def __init__(self, root, db):
        self.root = root
        self.db = db
        self.root.title("Login")
        self.root.configure(bg="#eef2f7")
        self._init_style()

        # center window
        self.root.geometry("460x460")
        self.root.minsize(420, 400)

        # Centering container
        container = ttk.Frame(self.root, style="Subtle.TFrame")
        container.pack(expand=True)

        # Card
        card = ttk.Frame(container, style="Card.TFrame", padding=18)
        card.grid(row=0, column=0, padx=20, pady=20, sticky="nsew")

        title = ttk.Label(card, text="ငွေအသုံးစာရင်းမှတ်တမ်း", font=("Pyidaungsu", 16, "bold"))
        subtitle = ttk.Label(card, text="Welcome back! Sign in to continue.",
                             foreground="#64748b", font=("Pyidaungsu", 10))
        title.grid(row=0, column=0, columnspan=2, sticky="w")
        subtitle.grid(row=1, column=0, columnspan=2, sticky="w", pady=(0,6))
        ttk.Separator(card, orient="horizontal").grid(row=2, column=0, columnspan=2, sticky="we", pady=(6,12))

        ttk.Label(card, text="Username", font=("Pyidaungsu", 11)).grid(row=3, column=0, sticky="w", pady=4)
        self.user_ent = ttk.Entry(card, font=("Pyidaungsu", 11), width=28)
        self.user_ent.grid(row=3, column=1, sticky="we", pady=4)

        ttk.Label(card, text="Password", font=("Pyidaungsu", 11)).grid(row=4, column=0, sticky="w", pady=4)
        pw_row = ttk.Frame(card)
        pw_row.grid(row=4, column=1, sticky="we")
        pw_row.columnconfigure(0, weight=1)
        self.pass_ent = ttk.Entry(pw_row, show="*", font=("Pyidaungsu", 11))
        self.pass_ent.grid(row=0, column=0, sticky="we")
        self.show_var = tk.BooleanVar()
        ttk.Checkbutton(pw_row, text="Show", variable=self.show_var,
                        command=self.toggle_password).grid(row=0, column=1, padx=(6,0))

        btn_row = ttk.Frame(card)
        btn_row.grid(row=5, column=0, columnspan=2, sticky="we", pady=(12,0))
        btn_row.columnconfigure(0, weight=1)
        btn_row.columnconfigure(1, weight=1)
        ttk.Button(btn_row, text="Login", style="Accent.TButton", command=self.try_login)\
            .grid(row=0, column=0, sticky="we", padx=(0,6))
        ttk.Button(btn_row, text="Create Account", command=self.open_signup)\
            .grid(row=0, column=1, sticky="we", padx=(6,0))

        # shortcuts
        self.user_ent.focus_set()
        self.root.bind("<Return>", lambda e: self.try_login())

        # ---- Bottom status bar on Login window ----
        self._build_status_bar(self.root)

    def _init_style(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except:
            pass
        style.configure("Accent.TButton", padding=(12, 8), background="#0ea5e9",
                        foreground="white", font=("Pyidaungsu", 11, "bold"))
        style.map("Accent.TButton", background=[("active", "#0284c7")])
        style.configure("TButton", padding=(10, 7), font=("Pyidaungsu", 11))
        style.configure("Card.TFrame", background="#ffffff")
        style.configure("Subtle.TFrame", background="#eef2f7")
        # Footer styles (shared with app)
        style.configure("Footer.TFrame", background="#0f172a")
        style.configure("Footer.TLabel", background="#0f172a", foreground="#e5e7eb", font=("Pyidaungsu", 10))

    def _build_status_bar(self, parent):
        bar = ttk.Frame(parent, style="Footer.TFrame")
        bar.pack(side="bottom", fill="x")
        text = "Developed by: Ko Phyo (NaYaKha), Updated at 28/09/2025, Version 1.1.6/"
        ttk.Label(bar, text=text, style="Footer.TLabel", anchor="center").pack(pady=2, fill="x")

    def open_signup(self):
        win = tk.Toplevel(self.root)
        win.title("Create Account")
        win.configure(bg="#eef2f7")
        win.geometry("480x470")
        win.minsize(420, 420)
        win.transient(self.root)
        win.grab_set()

        container = ttk.Frame(win, style="Subtle.TFrame")
        container.pack(expand=True)

        card = ttk.Frame(container, style="Card.TFrame", padding=18)
        card.grid(row=0, column=0, padx=20, pady=20, sticky="nsew")

        ttk.Label(card, text="Create your account", font=("Pyidaungsu", 16, "bold")).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Separator(card).grid(row=1, column=0, columnspan=2, sticky="we", pady=(8,12))

        ttk.Label(card, text="New Username", font=("Pyidaungsu", 11)).grid(row=2, column=0, sticky="w", pady=4)
        u_ent = ttk.Entry(card, width=28, font=("Pyidaungsu", 11))
        u_ent.grid(row=2, column=1, sticky="we", pady=4)

        ttk.Label(card, text="Password", font=("Pyidaungsu", 11)).grid(row=3, column=0, sticky="w", pady=4)
        p_ent = ttk.Entry(card, show="*", font=("Pyidaungsu", 11))
        p_ent.grid(row=3, column=1, sticky="we", pady=4)

        ttk.Label(card, text="Confirm Password", font=("Pyidaungsu", 11)).grid(row=4, column=0, sticky="w", pady=4)
        c_ent = ttk.Entry(card, show="*", font=("Pyidaungsu", 11))
        c_ent.grid(row=4, column=1, sticky="we", pady=4)

        show_var = tk.BooleanVar()
        def toggle_show():
            ch = "" if show_var.get() else "*"
            p_ent.config(show=ch)
            c_ent.config(show=ch)
        ttk.Checkbutton(card, text="Show Passwords", variable=show_var, command=toggle_show)\
            .grid(row=5, column=1, sticky="w", pady=(0,8))

        def do_signup():
            u = u_ent.get().strip()
            p = p_ent.get().strip()
            c = c_ent.get().strip()
            if not u or not p:
                messagebox.showerror("အမှား","Username / Password ထည့်ပါ", parent=win)
                return
            if p != c:
                messagebox.showerror("အမှား","Confirm Password မတူပါ", parent=win)
                return
            ok, err = self.db.create_user(u, p)
            if ok:
                messagebox.showinfo("အောင်မြင်","Account တင်ပြီးပါပြီ! Login ပြန်ဝင်ပါ", parent=win)
                win.destroy()
                self.user_ent.delete(0, tk.END)
                self.pass_ent.delete(0, tk.END)
                self.user_ent.insert(0, u)
                self.pass_ent.insert(0, p)
                self.user_ent.focus_set()
            else:
                messagebox.showerror("အမှား", err or "အကောင့်မတင်နိုင်ပါ", parent=win)

        btn_row = ttk.Frame(card)
        btn_row.grid(row=6, column=0, columnspan=2, sticky="we", pady=(8,0))
        btn_row.columnconfigure(0, weight=1)
        ttk.Button(btn_row, text="Create Account", style="Accent.TButton", command=do_signup).grid(row=0, column=0, sticky="we")

        # UX
        win.bind("<Return>", lambda e: do_signup())
        u_ent.focus_set()

    def toggle_password(self):
        self.pass_ent.config(show="" if self.show_var.get() else "*")

    def try_login(self):
        u = self.user_ent.get().strip()
        p = self.pass_ent.get().strip()
        user_id = self.db.verify_user(u,p)
        if user_id:
            self.root.destroy()
            main = tk.Tk()
            ExpenseApp(main,self.db,user_id)
            main.mainloop()
        else:
            messagebox.showerror("အမှား","Username / Password မှားနေပါတယ်")

# ---------------- Main ----------------
if __name__=="__main__":
    db = Database()
    root = tk.Tk()
    LoginWindow(root, db)
    root.mainloop()
