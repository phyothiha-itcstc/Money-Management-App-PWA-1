import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
from tkcalendar import DateEntry
import sqlite3, datetime
from collections import defaultdict
import tkinter.font as tkfont

DB_FILE = "expense.db"

# ---------------- Helpers ----------------
def to_myanmar_num(n):
    return str(n).translate(str.maketrans("0123456789","၀၁၂၃၄၅၆၇၈၉"))

def format_amount(n):
    """Format number with thousand separator"""
    try:
        return f"{int(round(float(n))):,}"
    except:
        return str(n)

def date_no_zeroes(d: datetime.date) -> str:
    """'29-9-2025' (no leading zeros)"""
    return f"{d.day}-{d.month}-{d.year}"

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
        self.root.geometry("1250x680")

        # Active month (UI)
        today = datetime.date.today()
        self.current_year = today.year
        self.current_month = today.month

        # Track last updated row (to bold)
        self._last_kind = None   # "E" or "I"
        self._last_id = None

        # Fonts (Pyidaungsu for consistent numerals)
        try:
            pyidaungsu = "Pyidaungsu"
            self.number_font = tkfont.Font(family=pyidaungsu, size=11)
            self.number_font_bold = tkfont.Font(family=pyidaungsu, size=11, weight="bold")
            self.row_font = tkfont.Font(family=pyidaungsu, size=11)
            self.heading_font = tkfont.Font(family=pyidaungsu, size=11, weight="bold")
        except tk.TclError:
            self.number_font = tkfont.Font(size=11)
            self.number_font_bold = tkfont.Font(size=11, weight="bold")
            self.row_font = tkfont.Font(size=11)
            self.heading_font = tkfont.Font(size=11, weight="bold")

        self._build_ui()
        self.refresh()
        self.refresh_summary()

    def _build_ui(self):
        # Treeview style
        style = ttk.Style()
        style.configure("Treeview", font=self.row_font)
        style.configure("Treeview.Heading", font=self.heading_font)

        tab_control = ttk.Notebook(self.root)
        self.daily_tab = ttk.Frame(tab_control)
        self.summary_tab = ttk.Frame(tab_control)
        tab_control.add(self.daily_tab, text="နေ့စဉ်အသုံး")
        tab_control.add(self.summary_tab, text="လစဉ်အသုံး")
        tab_control.pack(expand=1, fill="both")

        # ---------------- Daily Tab ----------------
        top_frame = tk.Frame(self.daily_tab)
        top_frame.pack(pady=5)

        tk.Label(top_frame, text="နေ့စွဲ").grid(row=0,column=0,padx=5)
        self.date_entry = DateEntry(top_frame,width=12,background="darkblue",foreground="white",borderwidth=2)
        self.date_entry.set_date(datetime.date.today())
        self.date_entry.grid(row=0,column=1,padx=5)

        tk.Label(top_frame,text="အချိန်").grid(row=0,column=2,padx=5)
        self.time_entry = ttk.Combobox(top_frame,width=6,
                        values=[f"{h:02d}:{m:02d}" for h in range(24) for m in (0,30)])
        self.time_entry.set(datetime.datetime.now().strftime("%H:%M"))
        self.time_entry.grid(row=0,column=3,padx=5)

        tk.Label(top_frame,text="အကြောင်းအရာ").grid(row=0,column=4,padx=5)
        self.desc_entry = tk.Entry(top_frame,width=22)
        self.desc_entry.grid(row=0,column=5,padx=5)

        tk.Label(top_frame,text="ပမာဏ").grid(row=0,column=6,padx=5)
        self.amount_entry = tk.Entry(top_frame,width=12)
        self.amount_entry.grid(row=0,column=7,padx=5)

        # NEW: Optional Note box
        tk.Label(top_frame,text="မှတ်ချက်").grid(row=0,column=8,padx=5)
        self.note_entry = tk.Entry(top_frame,width=22)
        self.note_entry.grid(row=0,column=9,padx=5)

        tk.Button(top_frame,text="အသစ်ထည့်မယ်",command=self.new_entry).grid(row=0,column=10,padx=5)
        tk.Button(top_frame,text="Income",command=self.add_income).grid(row=0,column=11,padx=5)
        tk.Button(top_frame,text="ဖျက်မယ်",command=self.delete_entry).grid(row=0,column=12,padx=5)
        tk.Button(top_frame,text="လချုပ်",command=self.close_month_ui).grid(row=0,column=13,padx=5)

        # Treeview (Daily)
        cols = ("id","no","date","time","desc","income","expense","balance","note")
        self.tree = ttk.Treeview(self.daily_tab, columns=cols, show="headings")
        self.tree.heading("no",text="စဉ်")
        self.tree.heading("date",text="ရက်စွဲ")
        self.tree.heading("time",text="အချိန်")
        self.tree.heading("desc",text="အကြောင်းအရာ")
        self.tree.heading("income",text="ဝင်ငွေ")
        self.tree.heading("expense",text="သုံးငွေ")
        self.tree.heading("balance",text="လက်ကျန်ငွေ")
        self.tree.heading("note",text="မှတ်ချက်")
        # sizing & alignment
        self.tree.column("id", width=0, stretch=False)
        self.tree.column("no", width=56, anchor="center")
        self.tree.column("date", width=120, anchor="center")
        self.tree.column("time", width=90, anchor="center")
        self.tree.column("desc", width=320, anchor="w")
        self.tree.column("income", width=130, anchor="e")
        self.tree.column("expense", width=130, anchor="e")
        self.tree.column("balance", width=150, anchor="e")
        self.tree.column("note", width=200, anchor="w")
        self.tree.pack(fill=tk.BOTH, expand=True,pady=5)

        # tags for styling
        self.tree.tag_configure("sep", foreground="#666666", font=("Pyidaungsu",10,"italic"))
        self.tree.tag_configure("bold", font=self.number_font_bold)

        self.tree.bind("<Double-1>",self.on_double_click)

        self.total_var = tk.StringVar()
        tk.Label(self.daily_tab,textvariable=self.total_var,font=("Pyidaungsu",14)).pack(pady=2)

        self.notice_var = tk.StringVar()
        tk.Label(self.daily_tab,textvariable=self.notice_var,fg="blue",font=("Pyidaungsu",11,"italic")).pack(pady=2)

        # ---------------- Summary Tab ----------------
        self.summary_tree = ttk.Treeview(self.summary_tab, columns=("id","month","total"), show="headings")
        self.summary_tree.heading("month",text="လ/နှစ်")
        self.summary_tree.heading("total",text="စုစုပေါင်း", anchor="e")
        self.summary_tree.column("id", width=0, stretch=False)
        self.summary_tree.column("total", anchor="e", width=160)
        self.summary_tree.pack(fill=tk.BOTH, expand=True,pady=5)
        self.summary_tree.bind("<Double-1>", self.show_month_details)

        self.export_btn = tk.Button(self.summary_tab, text="Export Selected Month", command=self.export_selected_month)
        self.export_btn.pack(pady=5)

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
        continuous monthly balance that carries across days,
        and a daily total row whose Desc shows 'D-M-YYYY Total Expenses'.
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
                    dt.strftime("%d-%m-%Y"),
                    dt.strftime("%H:%M"),
                    desc_text or "Income",
                    format_amount(amt),
                    "",
                    format_amount(balance),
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
                    dt.strftime("%d-%m-%Y"),
                    dt.strftime("%H:%M"),
                    desc,
                    "",
                    format_amount(amt),
                    format_amount(balance),
                    note or ""
                ]
                tags = ["bold"] if (self._last_kind=="E" and self._last_id==rid and tree_widget is self.tree) else []
                tree_widget.insert("", tk.END, values=values, tags=tuple(tags))
                perday_no += 1

            # Daily total row (Desc shows date + label), then a separator
            if inc_by_day.get(d, []) or exp_by_day.get(d, []):
                desc_total = f"{date_no_zeroes(d)} Total Expenses"
                tree_widget.insert(
                    "",
                    tk.END,
                    values=["", "", "", "", desc_total, "", format_amount(day_exp_total), format_amount(balance), ""],
                    tags=("sep",),
                )
                tree_widget.insert(
                    "",
                    tk.END,
                    values=["", "", "", "", "--------", "", "--------", "--------", ""],
                    tags=("sep",),
                )

            if continuous_balance:
                running_balance = balance

    # ---------------- Entry Functions ----------------
    def new_entry(self):
        dt_str = self._compose_dt()
        desc = self.desc_entry.get().strip()
        amount = self.amount_entry.get().strip()
        note = self.note_entry.get().strip()
        if not desc:
            messagebox.showwarning("အမှား","အသုံးအကြောင်းအရာ ထည့်ပါ")
            return
        try:
            amt = float(amount.replace(",",""))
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
        amount = self.amount_entry.get().strip()
        note = self.note_entry.get().strip()
        if not desc:
            messagebox.showwarning("အမှား","Income အတွက် အကြောင်းအရာ ထည့်ပါ")
            return
        try:
            amt = float(amount.replace(",",""))
            new_id = self.db.add_income(self.user_id, dt_str, amt, desc=desc, note=note)
            self._last_kind, self._last_id = "I", new_id
            self.refresh()
            self.desc_entry.delete(0,tk.END)
            self.amount_entry.delete(0,tk.END)
            self.note_entry.delete(0,tk.END)
            self.notice_var.set(f"Income ({desc}) {to_myanmar_num(int(round(amt)))} ကျပ် ထည့်ပြီးပါပြီ ✔")
        except ValueError:
            messagebox.showerror("အမှား","Income ပမာဏမှန်မှန်ရေးပါ")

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
                initial_amount = int(str(income_cell).replace(",",""))
            except:
                initial_amount = income_cell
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
                amt = float(new_amount.replace(",",""))
                self.db.update_income(int(real_id), amt, desc=new_desc, note=new_note.strip())
                self._last_kind, self._last_id = "I", int(real_id)
                self.refresh()
                self.notice_var.set(f"Income ကို ({new_desc}) {to_myanmar_num(int(round(amt)))} ကျပ် ပြင်ပြီးပါပြီ ✔")
            except ValueError:
                messagebox.showerror("အမှား","ပမာဏမှန်မှန်ရေးပါ")
        else:
            # edit expense: description + amount + note
            try:
                initial_amount = int(str(expense_cell).replace(",",""))
            except:
                initial_amount = expense_cell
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
                amt = float(new_amount.replace(",",""))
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
        if messagebox.askyesno("ဖျက်မည်","အမှန်ပေါက် ဖျက်မည်လား?"):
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
        total_all = self.db.get_total(self.user_id)     # original behavior (expenses only)
        self.total_var.set(f"စုစုပေါင်း: {format_amount(total_all)} ကျပ်")

    # ---------------- Month-end ----------------
    def close_month_ui(self):
        month_rows = self.db.get_expenses_by_month(self.user_id, self.current_year, self.current_month)
        if not month_rows:
            messagebox.showwarning("အကြောင်းကြားချက်","ယခု ပြသနေသော လအတွက် expense entry မရှိသေးပါ။")
            return

        total = self.db.close_month(self.user_id, self.current_year, self.current_month)
        messagebox.showinfo("လချုပ်ပြီးပါပြီ",
                            f"{self.current_month}/{self.current_year} လ စုစုပေါင်း (သုံးငွေ): {format_amount(total)} ကျပ်")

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
        self.notice_var.set("လအသစ် စတင်ပြီးပါပြီ ✔  ယခင်လစာရင်းကို 'လစဉ်အသုံး' မှာကြည့်နိုင်ပါတယ်။")

    # ---------------- Monthly Summary ----------------
    def refresh_summary(self):
        self.summary_tree.delete(*self.summary_tree.get_children())
        summaries = self.db.get_month_summary(self.user_id)
        for sid, year, month, total in summaries:
            self.summary_tree.insert("",tk.END,values=(sid,f"{month}/{year}", format_amount(total)))

    def show_month_details(self,event):
        selected = self.summary_tree.selection()
        if not selected: return
        item = self.summary_tree.item(selected)
        sid, month_year, _ = item["values"]
        month, year = map(int, month_year.split("/"))

        # Window with same table structure as Daily; continuous monthly balance
        win = tk.Toplevel(self.root)
        win.title(f"{month}/{year} လ — အသေးစိတ် (ဝင်ငွေ/သုံးငွေ/လက်ကျန်)")
        cols = ("id","no","date","time","desc","income","expense","balance","note")
        tree = ttk.Treeview(win, columns=cols, show="headings")
        for cid, text, anchor, width in [
            ("no","စဉ်","center",56),
            ("date","ရက်စွဲ","center",120),
            ("time","အချိန်","center",90),
            ("desc","အကြောင်းအရာ","w",320),
            ("income","ဝင်ငွေ","e",130),
            ("expense","သုံးငွေ","e",130),
            ("balance","လက်ကျန်ငွေ","e",150),
            ("note","မှတ်ချက်","w",200),
        ]:
            tree.heading(cid, text=text)
            tree.column(cid, anchor=anchor, width=width)
        tree.column("id", width=0, stretch=False)
        tree.pack(fill=tk.BOTH, expand=True)

        tree.tag_configure("sep", foreground="#666666", font=("Pyidaungsu",10,"italic"))

        # render content with carryover balance
        self._render_table_like_daily(tree, year, month, continuous_balance=True)

    def export_selected_month(self):
        selected = self.summary_tree.selection()
        if not selected: 
            messagebox.showwarning("အကြောင်းကြားချက်","Export လုပ်မည့် month ရွေးပါ")
            return
        item = self.summary_tree.item(selected)
        sid, month_year, total = item["values"]
        month, year = map(int, month_year.split("/"))
        details = self.db.get_expenses_by_month(self.user_id, year, month)

        filepath = filedialog.asksaveasfilename(defaultextension=".txt",filetypes=[("Text Files","*.txt")])
        if not filepath: return
        with open(filepath,"w",encoding="utf-8") as f:
            f.write(f"Month: {month}/{year}\n")
            f.write("နေ့စွဲ/အချိန်\tအသုံးအကြောင်းအရာ\tပမာဏ\tမှတ်ချက်\n")
            daily_total=0
            prev_date=None
            for row in details:
                if len(row)==5:
                    exp_id, date_str, desc, amount, note = row
                else:
                    exp_id, date_str, desc, amount = row
                    note = ""
                dt_obj = datetime.datetime.strptime(date_str,"%Y-%m-%d %H:%M")
                dt_disp = dt_obj.strftime("%d/%m/%y %H:%M")
                amt_disp = format_amount(amount)
                if prev_date and prev_date != dt_obj.date():
                    f.write(f"{date_no_zeroes(prev_date)} Total Expenses\t\t{format_amount(daily_total)}\n")
                    f.write("--------\t--------\t--------\t--------\n")
                    daily_total=0
                f.write(f"{dt_disp}\t{desc}\t{amt_disp}\t{note}\n")
                try:
                    daily_total+=int(round(float(amount)))
                except:
                    pass
                prev_date=dt_obj.date()
            if prev_date:
                f.write(f"{date_no_zeroes(prev_date)} Total Expenses\t\t{format_amount(daily_total)}\n")
            f.write(f"\nလစုစုပေါင်း (သုံးငွေ): {format_amount(total)} ကျပ်\n")
        messagebox.showinfo("Export","Export အပြီး ✔")

# ---------------- Login ----------------
class LoginWindow:
    def __init__(self, root, db):
        self.root = root
        self.db = db
        self.root.title("Login")
        self.root.geometry("300x200")

        tk.Label(root,text="Username", font=("Pyidaungsu",11)).pack(pady=5)
        self.user_ent = tk.Entry(root, font=("Pyidaungsu",11))
        self.user_ent.pack(pady=5)

        tk.Label(root,text="Password", font=("Pyidaungsu",11)).pack(pady=5)
        self.pass_ent = tk.Entry(root,show="*", font=("Pyidaungsu",11))
        self.pass_ent.pack(pady=5)

        self.show_var = tk.BooleanVar()
        tk.Checkbutton(root,text="Show Password",variable=self.show_var,
                       command=self.toggle_password).pack()

        # Buttons
        btns = tk.Frame(root)
        btns.pack(pady=10)
        tk.Button(btns,text="Login",width=10,command=self.try_login).grid(row=0,column=0,padx=5)
        tk.Button(btns,text="Sign Up",width=10,command=self.open_signup).grid(row=0,column=1,padx=5)

    def open_signup(self):
        win = tk.Toplevel(self.root)
        win.title("Sign Up")
        win.geometry("380x300+100+100")
        win.minsize(360, 280)
        win.resizable(True, False)

        frm = ttk.Frame(win, padding=12)
        frm.pack(fill="both", expand=True)

        ttk.Label(frm, text="New Username").grid(row=0, column=0, sticky="w", pady=(0,4))
        u_ent = ttk.Entry(frm, width=28)
        u_ent.grid(row=0, column=1, sticky="ew", pady=(0,4))

        ttk.Label(frm, text="Password").grid(row=1, column=0, sticky="w", pady=4)
        p_ent = ttk.Entry(frm, show="*")
        p_ent.grid(row=1, column=1, sticky="ew", pady=4)

        ttk.Label(frm, text="Confirm Password").grid(row=2, column=0, sticky="w", pady=4)
        c_ent = ttk.Entry(frm, show="*")
        c_ent.grid(row=2, column=1, sticky="ew", pady=4)

        show_var = tk.BooleanVar()
        def toggle_show():
            ch = "" if show_var.get() else "*"
            p_ent.config(show=ch)
            c_ent.config(show=ch)
        ttk.Checkbutton(frm, text="Show Passwords", variable=show_var,
                        command=toggle_show).grid(row=3, column=1, sticky="w", pady=(2,10))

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

        ttk.Button(frm, text="Create Account", command=do_signup)\
            .grid(row=4, column=0, columnspan=2, sticky="ew", pady=(6,0))
        frm.columnconfigure(1, weight=1)
        win.bind("<Return>", lambda e: do_signup())
        u_ent.focus_set()
        win.grab_set()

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
