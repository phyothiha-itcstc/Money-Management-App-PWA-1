import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
from tkcalendar import DateEntry
import sqlite3, datetime, os

DB_FILE = "expense.db"

# ---------------- Myanmar number ----------------
def to_myanmar_num(n):
    return str(n).translate(str.maketrans("0123456789","၀၁၂၃၄၅၆၇၈၉"))

def format_amount(n):
    """Format number with thousand separator"""
    try:
        return f"{int(round(float(n))):,}"
    except:
        return str(n)

# ---------------- Database ----------------
class Database:
    def __init__(self, path=DB_FILE):
        self.conn = sqlite3.connect(path)
        self._create_tables()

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
        # Default admin
        cur.execute("SELECT COUNT(*) FROM users")
        if cur.fetchone()[0]==0:
            cur.execute("INSERT INTO users(username,password) VALUES(?,?)", ("admin","1234"))
            self.conn.commit()

    class Database:
        ...
        # inside class Database:
    def create_user(self, username, password):
        """
        Create a new user. Returns (ok, err_message_or_None).
        NOTE: This stores plain-text passwords (same as your current login logic).
        """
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
            # username is UNIQUE per your schema
            return False, "ဤ Username နာမည်ရှိပြီးသား ဖြစ်နေပါသည်"


    def verify_user(self, username, password):
        cur = self.conn.cursor()
        cur.execute("SELECT id FROM users WHERE username=? AND password=?", (username,password))
        row = cur.fetchone()
        if row:
            return row[0]
        return None

    # Expense functions
    def add_expense(self, user_id, date_str, desc, amount):
        cur = self.conn.cursor()
        cur.execute("INSERT INTO expenses(user_id,date,description,amount) VALUES(?,?,?,?)",
                    (user_id,date_str,desc,amount))
        self.conn.commit()

    def update_expense(self, exp_id, desc, amount):
        cur = self.conn.cursor()
        cur.execute("UPDATE expenses SET description=?, amount=? WHERE id=?", (desc,amount,exp_id))
        self.conn.commit()

    def delete_expense(self, exp_id):
        cur = self.conn.cursor()
        cur.execute("DELETE FROM expenses WHERE id=?", (exp_id,))
        self.conn.commit()

    def get_expenses(self, user_id):
        cur = self.conn.cursor()
        cur.execute("SELECT id,date,description,amount FROM expenses WHERE user_id=? ORDER BY date ASC", (user_id,))
        return cur.fetchall()

    def get_total(self, user_id):
        cur = self.conn.cursor()
        cur.execute("SELECT SUM(amount) FROM expenses WHERE user_id=?", (user_id,))
        return cur.fetchone()[0] or 0

    # Month-end functions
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
        """
        No DB rows are needed to 'start' a month—expenses are free-form.
        This method exists for symmetry and future features (e.g., carry-over).
        """
        return True  # placeholder "success"

    def get_month_summary(self, user_id):
        cur = self.conn.cursor()
        cur.execute("SELECT id,year,month,total FROM month_summary WHERE user_id=? ORDER BY year DESC, month DESC", (user_id,))
        return cur.fetchall()

    def get_expenses_by_month(self, user_id, year:int, month:int):
        cur = self.conn.cursor()
        cur.execute("""SELECT id,date,description,amount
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
        self.root.geometry("950x600")

        self._build_ui()
        self.refresh()
        self.refresh_summary()

    def _build_ui(self):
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

        tk.Label(top_frame,text="အသုံးအကြောင်းအရာ").grid(row=0,column=4,padx=5)
        self.desc_entry = tk.Entry(top_frame,width=20)
        self.desc_entry.grid(row=0,column=5,padx=5)

        tk.Label(top_frame,text="ပမာဏ").grid(row=0,column=6,padx=5)
        self.amount_entry = tk.Entry(top_frame,width=10)
        self.amount_entry.grid(row=0,column=7,padx=5)

        tk.Button(top_frame,text="အသစ်ထည့်မယ်",command=self.new_entry).grid(row=0,column=8,padx=5)
        tk.Button(top_frame,text="ဖျက်မယ်",command=self.delete_entry).grid(row=0,column=9,padx=5)
        tk.Button(top_frame,text="လချုပ်",command=self.close_month_ui).grid(row=0,column=10,padx=5)

        # Treeview
        self.tree = ttk.Treeview(self.daily_tab, columns=("id","date","desc","amount"), show="headings")
        self.tree.heading("date",text="နေ့စွဲ/အချိန်")
        self.tree.heading("desc",text="အသုံးအကြောင်းအရာ")
        self.tree.heading("amount",text="ပမာဏ",anchor="e")
        self.tree.column("id", width=0, stretch=False)
        self.tree.column("amount", anchor="e")
        self.tree.pack(fill=tk.BOTH, expand=True,pady=5)

        self.tree.bind("<Double-1>",self.on_double_click)

        self.total_var = tk.StringVar()
        tk.Label(self.daily_tab,textvariable=self.total_var,font=("Arial",14)).pack(pady=2)

        self.notice_var = tk.StringVar()
        tk.Label(self.daily_tab,textvariable=self.notice_var,fg="blue",font=("Arial",11,"italic")).pack(pady=2)

        # ---------------- Summary Tab ----------------
        self.summary_tree = ttk.Treeview(self.summary_tab, columns=("id","month","total"), show="headings")
        self.summary_tree.heading("month",text="လ/နှစ်")
        self.summary_tree.heading("total",text="စုစုပေါင်း", anchor="e")
        self.summary_tree.column("id", width=0, stretch=False)
        self.summary_tree.column("total", anchor="e")
        self.summary_tree.pack(fill=tk.BOTH, expand=True,pady=5)
        self.summary_tree.bind("<Double-1>", self.show_month_details)

        self.export_btn = tk.Button(self.summary_tab, text="Export Selected Month", command=self.export_selected_month)
        self.export_btn.pack(pady=5)

    # ---------------- Entry Functions ----------------
    def new_entry(self):
        dt_str = f"{self.date_entry.get_date().strftime('%Y-%m-%d')} {self.time_entry.get()}"
        desc = self.desc_entry.get().strip()
        amount = self.amount_entry.get().strip()
        if not desc:
            messagebox.showwarning("အမှား","အသုံးအကြောင်းအရာ ထည့်ပါ")
            return
        try:
            amt = float(amount)
            self.db.add_expense(self.user_id, dt_str, desc, amt)
            self.refresh()
            self.desc_entry.delete(0,tk.END)
            self.amount_entry.delete(0,tk.END)
            self.notice_var.set(f"{to_myanmar_num(int(round(amt)))} ကျပ် အသစ်ထည့်ပြီးပါပြီ ✔")
        except ValueError:
            messagebox.showerror("အမှား","ပမာဏမှန်မှန်ရေးပါ")

    def on_double_click(self,event):
        selected = self.tree.selection()
        if not selected: return
        item = self.tree.item(selected)
        exp_id, date, desc, amount = item["values"]
        if exp_id=="": return
        try:
            amount_en = int(str(amount).translate(str.maketrans("၀၁၂၃၄၅၆၇၈၉","0123456789")).replace(",",""))
        except:
            amount_en = amount
        new_desc = simpledialog.askstring("ပြင်မယ်","အသုံးအကြောင်းအရာ:",initialvalue=desc)
        new_amount = simpledialog.askstring("ပြင်မယ်","ပမာဏ:",initialvalue=amount_en)
        if new_desc is None or new_amount is None:
            return
        new_desc = new_desc.strip()
        if not new_desc:
            messagebox.showerror("အမှား","အသုံးအကြောင်းအရာ မလွတ်ခွင့်")
            return
        try:
            amt = float(new_amount)
            self.db.update_expense(exp_id,new_desc,amt)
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
        exp_id = item["values"][0]
        if exp_id=="": 
            messagebox.showwarning("အမှား","စုစုပေါင်း / separator row ကို ဖျက်၍ မရပါ")
            return
        if messagebox.askyesno("ဖျက်မည်","အမှန်ပေါက် ဖျက်မည်လား?"):
            self.db.delete_expense(exp_id)
            self.refresh()
            self.notice_var.set("Row ဖျက်ပြီးပါပြီ ✔")

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        expenses = self.db.get_expenses(self.user_id)
        prev_date = None
        daily_total = 0
        for exp_id, date_str, desc, amount in expenses:
            dt_obj = datetime.datetime.strptime(date_str,"%Y-%m-%d %H:%M")
            dt_disp = dt_obj.strftime("%d/%m/%y %H:%M")
            amt_myan = f"{format_amount(amount)}"
            if prev_date and prev_date != dt_obj.date():
                self.tree.insert("",tk.END,values=("",f"စုစုပေါင်း {format_amount(daily_total)} ကျပ်","",""))
                self.tree.insert("",tk.END,values=("", "--------","--------",""))
                daily_total=0
            self.tree.insert("",tk.END,values=(exp_id,dt_disp,desc,amt_myan))
            try:
                daily_total+=int(round(float(amount)))
            except:
                pass
            prev_date = dt_obj.date()
        # final total
        if prev_date:
            self.tree.insert("",tk.END,values=("",f"စုစုပေါင်း {format_amount(daily_total)} ကျပ်","",""))
        total_all = self.db.get_total(self.user_id)
        self.total_var.set(f"စုစုပေါင်း: {format_amount(total_all)} ကျပ်")

    # ---------------- Month-end ----------------
    def close_month_ui(self):
        expenses = self.db.get_expenses(self.user_id)
        if not expenses:
            messagebox.showwarning("အကြောင်းကြားချက်","မည်သည့် entry မရှိသေးပါ။")
            return

        # Determine month from the *latest* expense (safer when you have multiple months logged)
        last_date = datetime.datetime.strptime(expenses[-1][1], "%Y-%m-%d %H:%M").date()
        month_to_close = last_date.month
        year_to_close = last_date.year

        total = self.db.close_month(self.user_id, year_to_close, month_to_close)
        messagebox.showinfo("လချုပ်ပြီးပါပြီ", f"{month_to_close}/{year_to_close} လ စုစုပေါင်း: {format_amount(total)} ကျပ်")

        # start next month
        next_month = month_to_close + 1 if month_to_close < 12 else 1
        next_year = year_to_close if month_to_close < 12 else year_to_close + 1
        self.db.start_new_month(self.user_id, next_year, next_month)

        self.refresh()
        self.refresh_summary()

        # >>> NEW: open a fresh window dedicated to the new month <<<
        self.open_new_month_window(next_year, next_month)

    # ---------------- Month Summary ----------------
    def refresh_summary(self):
        self.summary_tree.delete(*self.summary_tree.get_children())
        summaries = self.db.get_month_summary(self.user_id)
        for sid, year, month, total in summaries:
            self.summary_tree.insert("",tk.END,values=(sid,f"{month}/{year}", format_amount(total)))

    def show_month_details(self,event):
        selected = self.summary_tree.selection()
        if not selected: return
        item = self.summary_tree.item(selected)
        sid, month_year, total = item["values"]
        month, year = map(int, month_year.split("/"))
        details = self.db.get_expenses_by_month(self.user_id, year, month)

        # Show details in new window
        win = tk.Toplevel(self.root)
        win.title(f"{month}/{year} အသေးစိတ်")
        tree = ttk.Treeview(win, columns=("date","desc","amount"), show="headings")
        tree.heading("date",text="နေ့စွဲ/အချိန်")
        tree.heading("desc",text="အသုံးအကြောင်းအရာ")
        tree.heading("amount",text="ပမာဏ",anchor="e")
        tree.column("amount",anchor="e")
        tree.pack(fill=tk.BOTH,expand=True)

        daily_total=0
        prev_date=None
        for exp_id, date_str, desc, amount in details:
            dt_obj = datetime.datetime.strptime(date_str,"%Y-%m-%d %H:%M")
            dt_disp = dt_obj.strftime("%d/%m/%y %H:%M")
            amt_disp = format_amount(amount)
            if prev_date and prev_date != dt_obj.date():
                tree.insert("",tk.END,values=(f"စုစုပေါင်း {format_amount(daily_total)} ကျပ်","",""))
                tree.insert("",tk.END,values=("--------","--------","--------"))
                daily_total=0
            tree.insert("",tk.END,values=(dt_disp,desc,amt_disp))
            try:
                daily_total+=int(round(float(amount)))
            except:
                pass
            prev_date=dt_obj.date()
        if prev_date:
            tree.insert("",tk.END,values=(f"စုစုပေါင်း {format_amount(daily_total)} ကျပ်","",""))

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
            f.write("နေ့စွဲ/အချိန်\tအသုံးအကြောင်းအရာ\tပမာဏ\n")
            daily_total=0
            prev_date=None
            for exp_id, date_str, desc, amount in details:
                dt_obj = datetime.datetime.strptime(date_str,"%Y-%m-%d %H:%M")
                dt_disp = dt_obj.strftime("%d/%m/%y %H:%M")
                amt_disp = format_amount(amount)
                if prev_date and prev_date != dt_obj.date():
                    f.write(f"စုစုပေါင်း {format_amount(daily_total)} ကျပ်\n")
                    f.write("--------\t--------\t--------\n")
                    daily_total=0
                f.write(f"{dt_disp}\t{desc}\t{amt_disp}\n")
                try:
                    daily_total+=int(round(float(amount)))
                except:
                    pass
                prev_date=dt_obj.date()
            if prev_date:
                f.write(f"စုစုပေါင်း {format_amount(daily_total)} ကျပ်\n")
            f.write(f"\nလစုစုပေါင်း: {format_amount(total)} ကျပ်\n")
        messagebox.showinfo("Export","Export အပြီး ✔")

    # ---------------- NEW: New Month Window ----------------
    def open_new_month_window(self, year:int, month:int):
        """Open a dedicated window to add/view entries for the next month."""
        win = tk.Toplevel(self.root)
        win.title(f"လအသစ် စတင်ရန် — {month}/{year}")
        win.geometry("700x480")

        # Top controls
        top = tk.Frame(win)
        top.pack(pady=6)

        tk.Label(top, text="နေ့စွဲ").grid(row=0,column=0,padx=5)
        date_ent = DateEntry(top,width=12,background="darkblue",foreground="white",borderwidth=2)
        # default to 1st day of that month at 09:00
        default_date = datetime.date(year, month, 1)
        date_ent.set_date(default_date)
        date_ent.grid(row=0,column=1,padx=5)

        tk.Label(top,text="အချိန်").grid(row=0,column=2,padx=5)
        time_box = ttk.Combobox(top,width=6,values=[f"{h:02d}:{m:02d}" for h in range(24) for m in (0,30)])
        time_box.set("09:00")
        time_box.grid(row=0,column=3,padx=5)

        tk.Label(top,text="အသုံးအကြောင်းအရာ").grid(row=0,column=4,padx=5)
        desc_ent = tk.Entry(top,width=22)
        desc_ent.grid(row=0,column=5,padx=5)

        tk.Label(top,text="ပမာဏ").grid(row=0,column=6,padx=5)
        amount_ent = tk.Entry(top,width=10)
        amount_ent.grid(row=0,column=7,padx=5)

        # Tree
        tree = ttk.Treeview(win, columns=("id","date","desc","amount"), show="headings")
        tree.heading("date",text="နေ့စွဲ/အချိန်")
        tree.heading("desc",text="အသုံးအကြောင်းအရာ")
        tree.heading("amount",text="ပမာဏ",anchor="e")
        tree.column("id", width=0, stretch=False)
        tree.column("amount", anchor="e")
        tree.pack(fill=tk.BOTH, expand=True, pady=6)

        # Local helpers
        def refresh_month_tree():
            tree.delete(*tree.get_children())
            rows = self.db.get_expenses_by_month(self.user_id, year, month)
            prev_d=None
            daily=0
            for exp_id, date_str, desc, amount in rows:
                dt = datetime.datetime.strptime(date_str,"%Y-%m-%d %H:%M")
                if prev_d and prev_d != dt.date():
                    tree.insert("",tk.END,values=("",f"စုစုပေါင်း {format_amount(daily)} ကျပ်","",""))
                    tree.insert("",tk.END,values=("", "--------","--------",""))
                    daily=0
                tree.insert("",tk.END,values=(exp_id, dt.strftime("%d/%m/%y %H:%M"), desc, format_amount(amount)))
                try:
                    daily += int(round(float(amount)))
                except:
                    pass
                prev_d = dt.date()
            if prev_d:
                tree.insert("",tk.END,values=("",f"စုစုပေါင်း {format_amount(daily)} ကျပ်","",""))

        def add_here():
            d = date_ent.get_date().strftime("%Y-%m-%d")
            t = time_box.get()
            desc = desc_ent.get().strip()
            amt = amount_ent.get().strip()
            if not desc:
                messagebox.showwarning("အမှား","အသုံးအကြောင်းအရာ ထည့်ပါ", parent=win)
                return
            try:
                val = float(amt)
            except:
                messagebox.showerror("အမှား","ပမာဏမှန်မှန်ရေးပါ", parent=win)
                return
            self.db.add_expense(self.user_id, f"{d} {t}", desc, val)
            # refresh both windows
            refresh_month_tree()
            self.refresh()
            self.refresh_summary()
            desc_ent.delete(0,tk.END)
            amount_ent.delete(0,tk.END)

        def delete_here():
            sel = tree.selection()
            if not sel:
                messagebox.showwarning("အမှား","ဖျက်မည့် row ရွေးပါ", parent=win)
                return
            exp_id = tree.item(sel)["values"][0]
            if exp_id=="":
                messagebox.showwarning("အမှား","စုစုပေါင်း / separator ကို မဖျက်ရ", parent=win)
                return
            if messagebox.askyesno("ဖျက်မည်","အမှန်ပေါက် ဖျက်မည်လား?", parent=win):
                self.db.delete_expense(exp_id)
                refresh_month_tree()
                self.refresh()
                self.refresh_summary()

        btns = tk.Frame(win)
        btns.pack(pady=4)
        tk.Button(btns, text="အသစ်ထည့်မယ်", command=add_here).grid(row=0,column=0,padx=6)
        tk.Button(btns, text="ရွေးထားသော Row ကို ဖျက်မယ်", command=delete_here).grid(row=0,column=1,padx=6)

        # initial fill
        refresh_month_tree()

# ---------------- Login ----------------
class LoginWindow:
    def __init__(self, root, db):
        self.root = root
        self.db = db
        self.root.title("Login")
        self.root.geometry("300x200")

        tk.Label(root,text="Username").pack(pady=5)
        self.user_ent = tk.Entry(root)
        self.user_ent.pack(pady=5)

        tk.Label(root,text="Password").pack(pady=5)
        self.pass_ent = tk.Entry(root,show="*")
        self.pass_ent.pack(pady=5)

        self.show_var = tk.BooleanVar()
        tk.Checkbutton(root,text="Show Password",variable=self.show_var,
                       command=self.toggle_password).pack()

        # ⬇️ Button frame with Login + Sign Up
        btns = tk.Frame(root)
        btns.pack(pady=10)
        tk.Button(btns,text="Login",width=10,command=self.try_login).grid(row=0,column=0,padx=5)
        tk.Button(btns,text="Sign Up",width=10,command=self.open_signup).grid(row=0,column=1,padx=5)

    def open_signup(self):
        win = tk.Toplevel(self.root)
        win.title("Sign Up")
        # window size ကို ခန့်သတ်ထားပြီး အနည်းဆုံးအရွယ်အစား သတ်မှတ်
        win.geometry("380x300+100+100")
        win.minsize(360, 280)
        win.resizable(True, False)  # အနိမ့်အမြင့်ပြောင်းလိုင်ရာ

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

        # ခလုတ်ကို အောက်ဘက်လေးမှာ အပြည့်ထိုင်အောင် sticky="ew" နဲ့ columnspan=2 သုံး
        ttk.Button(frm, text="Create Account", command=do_signup)\
            .grid(row=4, column=0, columnspan=2, sticky="ew", pady=(6,0))

        # column 1 (input column) ကို ဖြန့်အားပေး — Entry တွေ ကျယ်နိုင်အောင်
        frm.columnconfigure(1, weight=1)

        # UX: Enter နှိပ်ရင် Create Account အလုပ်လုပ်စေ
        win.bind("<Return>", lambda e: do_signup())

        # Focus
        u_ent.focus_set()
        win.grab_set()  # modal like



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
