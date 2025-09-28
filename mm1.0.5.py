import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
from tkcalendar import DateEntry
import sqlite3, datetime, os

DB_FILE = "expense.db"

def to_myanmar_num(n):
    return str(n).translate(str.maketrans("0123456789","၀၁၂၃၄၅၆၇၈၉"))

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
        cur.execute("SELECT COUNT(*) FROM users")
        if cur.fetchone()[0]==0:
            cur.execute("INSERT INTO users(username,password) VALUES(?,?)", ("admin","1234"))
            self.conn.commit()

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
    def close_month_by_date(self, user_id, year, month):
        cur = self.conn.cursor()
        cur.execute("""
            SELECT SUM(amount) FROM expenses
            WHERE user_id=? AND strftime('%Y', date)=? AND strftime('%m', date)=?
        """, (user_id, str(year), f"{month:02d}"))
        total = cur.fetchone()[0] or 0
        cur.execute("""
            INSERT INTO month_summary(user_id, year, month, total) VALUES(?,?,?,?)
        """,(user_id, year, month, total))
        self.conn.commit()
        return total

    def get_month_summaries(self, user_id):
        cur = self.conn.cursor()
        cur.execute("""
            SELECT id, year, month, total FROM month_summary
            WHERE user_id=? ORDER BY year DESC, month DESC
        """,(user_id,))
        return cur.fetchall()

    def get_expenses_by_month(self, user_id, year, month):
        cur = self.conn.cursor()
        cur.execute("""
            SELECT id,date,description,amount FROM expenses
            WHERE user_id=? AND strftime('%Y', date)=? AND strftime('%m', date)=?
            ORDER BY date ASC
        """,(user_id,str(year),f"{month:02d}"))
        return cur.fetchall()

# ---------------- App ----------------
class ExpenseApp:
    def __init__(self, root, db, user_id):
        self.root = root
        self.db = db
        self.user_id = user_id
        self.root.title("ငွေအသုံးစာရင်းမှတ်တမ်း")
        self.root.geometry("950x600")

        self.tab_control = ttk.Notebook(self.root)
        self.tab_control.pack(fill=tk.BOTH, expand=True)

        self.daily_tab = ttk.Frame(self.tab_control)
        self.summary_tab = ttk.Frame(self.tab_control)

        self.tab_control.add(self.daily_tab, text="နေ့စွဲအလိုက်စာရင်း")
        self.tab_control.add(self.summary_tab, text="လချုပ်စာရင်း")

        self._build_daily_ui()
        self._build_summary_ui()
        self.refresh_daily()
        self.refresh_summary()

    # ---------------- Daily Tab ----------------
    def _build_daily_ui(self):
        top_frame = tk.Frame(self.daily_tab)
        top_frame.pack(pady=5, fill=tk.X)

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

        self.tree = ttk.Treeview(self.daily_tab, columns=("id","date","desc","amount"), show="headings")
        self.tree.heading("date",text="နေ့စွဲ/အချိန်")
        self.tree.heading("desc",text="အသုံးအကြောင်းအရာ")
        self.tree.heading("amount",text="ပမာဏ")
        self.tree.column("id", width=0, stretch=False)
        self.tree.pack(fill=tk.BOTH, expand=True,pady=5)

        self.tree.bind("<Double-1>", self.on_double_click)

        self.total_var = tk.StringVar()
        tk.Label(self.daily_tab,textvariable=self.total_var,font=("Arial",14)).pack(pady=2)

        self.notice_var = tk.StringVar()
        tk.Label(self.daily_tab,textvariable=self.notice_var,fg="blue",font=("Arial",11,"italic")).pack(pady=2)

        # Summary tab မှ double-click → monthly detail
        self.export_btn = tk.Button(self.summary_tab, text="Export Selected Month", command=self.export_selected_month)
        self.export_btn.pack(pady=5)

        def export_selected_month(self):
            sel = self.summary_tree.selection()
            if not sel:
                messagebox.showwarning("အမှား","လရွေးပါ")
                return
            row = self.summary_tree.item(sel)
            sid, year, month, total = row['values']
            self.export_month(year, month)

    def new_entry(self):
        dt_str = f"{self.date_entry.get_date().strftime('%Y-%m-%d')} {self.time_entry.get()}"
        desc = self.desc_entry.get()
        amount = self.amount_entry.get()
        try:
            amt = float(amount)
            self.db.add_expense(self.user_id, dt_str, desc, amt)
            self.refresh_daily()
            self.desc_entry.delete(0,tk.END)
            self.amount_entry.delete(0,tk.END)
            self.notice_var.set(f"{to_myanmar_num(int(amt))} ကျပ် အသစ်ထည့်ပြီးပါပြီ ✔")
        except ValueError:
            messagebox.showerror("အမှား","ပမာဏမှန်မှန်ရေးပါ")

    def on_double_click(self,event):
        selected = self.tree.selection()
        if not selected: return
        item = self.tree.item(selected)
        exp_id, date, desc, amount = item["values"]
        if exp_id=="": return
        try:
            amount_en = float(str(amount).translate(str.maketrans("၀၁၂၃၄၅၆၇၈၉","0123456789")))
        except:
            amount_en = amount
        new_desc = simpledialog.askstring("ပြင်မယ်","အသုံးအကြောင်းအရာ:",initialvalue=desc)
        new_amount = simpledialog.askstring("ပြင်မယ်","ပမာဏ:",initialvalue=str(int(amount_en)))
        if new_desc and new_amount:
            try:
                amt = float(new_amount)
                self.db.update_expense(exp_id,new_desc,amt)
                self.refresh_daily()
                self.notice_var.set(f"{to_myanmar_num(int(amt))} ကျပ် ပြင်ပြီးပါပြီ ✔")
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
            self.refresh_daily()
            self.notice_var.set("Row ဖျက်ပြီးပါပြီ ✔")

    def refresh_daily(self):
        self.tree.delete(*self.tree.get_children())
        expenses = self.db.get_expenses(self.user_id)
        prev_date = None
        daily_total = 0
        for exp_id, date_str, desc, amount in expenses:
            dt_obj = datetime.datetime.strptime(date_str,"%Y-%m-%d %H:%M")
            dt_disp = dt_obj.strftime("%d/%m/%y %H:%M")
            amt_myan = to_myanmar_num(int(amount))
            if prev_date and prev_date != dt_obj.date():
                self.tree.insert("",tk.END,values=("",f"စုစုပေါင်း {to_myanmar_num(daily_total)} ကျပ်","",""))
                self.tree.insert("",tk.END,values=("", "--------","--------",""))
                daily_total=0
            self.tree.insert("",tk.END,values=(exp_id,dt_disp,desc,amt_myan))
            daily_total+=int(amount)
            prev_date = dt_obj.date()
        if prev_date:
            self.tree.insert("",tk.END,values=("",f"စုစုပေါင်း {to_myanmar_num(daily_total)} ကျပ်","",""))
        total_all = self.db.get_total(self.user_id)
        self.total_var.set(f"စုစုပေါင်း: {to_myanmar_num(int(total_all))} ကျပ်")

    # ---------------- Month-end ----------------
    def close_month_ui(self):
        year = simpledialog.askinteger("လချုပ်", "နှစ်ထည့်ပါ (YYYY):", initialvalue=datetime.date.today().year)
        month = simpledialog.askinteger("လချုပ်", "လထည့်ပါ (1-12):", initialvalue=datetime.date.today().month)
        if year and month:
            total = self.db.close_month_by_date(self.user_id, year, month)
            messagebox.showinfo("လချုပ်ပြီးပါပြီ",
                                f"{month}/{year} လ စုစုပေါင်း: {to_myanmar_num(int(total))} ကျပ်")
            # Refresh daily tab to show only next month (optional)
            self.refresh_daily()
            self.refresh_summary()

    # ---------------- Summary Tab ----------------
    def _build_summary_ui(self):
        self.summary_tree = ttk.Treeview(self.summary_tab, columns=("id","year","month","total"), show="headings")
        self.summary_tree.heading("year",text="နှစ်")
        self.summary_tree.heading("month",text="လ")
        self.summary_tree.heading("total",text="စုစုပေါင်း")
        self.summary_tree.column("id", width=0, stretch=False)
        self.summary_tree.pack(fill=tk.BOTH, expand=True,pady=5)

        self.summary_tree.bind("<Double-1>", self.on_summary_double_click)

        self.summary_total_var = tk.StringVar()
        tk.Label(self.summary_tab,textvariable=self.summary_total_var,font=("Arial",14)).pack(pady=2)

    def refresh_summary(self):
        self.summary_tree.delete(*self.summary_tree.get_children())
        summaries = self.db.get_month_summaries(self.user_id)
        total_all = 0
        for sid, year, month, total in summaries:
            self.summary_tree.insert("",tk.END,values=(sid,year,month,to_myanmar_num(int(total))))
            total_all += total
        self.summary_total_var.set(f"စုစုပေါင်း လချုပ်: {to_myanmar_num(int(total_all))} ကျပ်")

    def on_summary_double_click(self,event):
        sel = self.summary_tree.selection()
        if not sel: return
        row = self.summary_tree.item(sel)
        sid, year, month, total = row['values']
        expenses = self.db.get_expenses_by_month(self.user_id, year, month)
        # Switch to daily tab to display selected month
        self.tab_control.select(self.daily_tab)
        self.tree.delete(*self.tree.get_children())
        prev_date = None
        daily_total = 0
        for exp_id, date_str, desc, amount in expenses:
            dt_obj = datetime.datetime.strptime(date_str,"%Y-%m-%d %H:%M")
            dt_disp = dt_obj.strftime("%d/%m/%y %H:%M")
            amt_myan = to_myanmar_num(int(amount))
            if prev_date and prev_date != dt_obj.date():
                self.tree.insert("",tk.END,values=("",f"စုစုပေါင်း {to_myanmar_num(daily_total)} ကျပ်","",""))
                self.tree.insert("",tk.END,values=("", "--------","--------",""))
                daily_total=0
            self.tree.insert("",tk.END,values=(exp_id,dt_disp,desc,amt_myan))
            daily_total+=int(amount)
            prev_date = dt_obj.date()
        if prev_date:
            self.tree.insert("",tk.END,values=("",f"စုစုပေါင်း {to_myanmar_num(daily_total)} ကျပ်","",""))

# ---------------- Login ----------------
class LoginWindow:
    def __init__(self, root, db):
        self.root = root
        self.db = db
        self.root.title("Login")
        self.root.geometry("300x150")

        tk.Label(root,text="Username").pack(pady=5)
        self.user_ent = tk.Entry(root)
        self.user_ent.pack(pady=5)

        tk.Label(root,text="Password").pack(pady=5)
        self.pass_ent = tk.Entry(root,show="*")
        self.pass_ent.pack(pady=5)

        self.show_var = tk.BooleanVar()
        tk.Checkbutton(root,text="Show Password",variable=self.show_var,command=self.toggle_password).pack()

        tk.Button(root,text="Login",command=self.try_login).pack(pady=10)

    def toggle_password(self):
        self.pass_ent.config(show="" if self.show_var.get() else "*")

    def try_login(self):
        u = self.user_ent.get()
        p = self.pass_ent.get()
        user_id = self.db.verify_user(u,p)
        if user_id:
            self.root.destroy()
            main = tk.Tk()
            ExpenseApp(main,self.db,user_id)
            main.mainloop()
        else:
            messagebox.showerror("အမှား","Username / Password မှားနေပါတယ်")

    def format_amount(num):
        """Format amount with comma and Myanmar numbers"""
        s = f"{int(num):,}"  # comma every thousand
        return to_myanmar_num(s)

    def export_month(self, year, month, filename=None):
        """Export selected month to txt file with formatted columns"""
        expenses = self.db.get_expenses_by_month(self.user_id, year, month)
        if not expenses:
            messagebox.showinfo("Info", f"{month}/{year} လတွင် အချက်အလက်မရှိပါ။")
            return

        if not filename:
            filename = filedialog.asksaveasfilename(defaultextension=".txt",
                                                    filetypes=[("Text files","*.txt")])
            if not filename:
                return

        lines = []
        prev_date = None
        daily_total = 0
        for exp_id, date_str, desc, amount in expenses:
            dt_obj = datetime.datetime.strptime(date_str,"%Y-%m-%d %H:%M")
            dt_disp = dt_obj.strftime("%d/%m/%y %H:%M")
            amt_fmt = format_amount(amount)
            if prev_date and prev_date != dt_obj.date():
                lines.append(f"စုစုပေါင်း {format_amount(daily_total)} ကျပ်\n")
                lines.append("-"*40 + "\n")
                daily_total = 0
            lines.append(f"{dt_disp} | {desc} | {amt_fmt}\n")
            daily_total += int(amount)
            prev_date = dt_obj.date()
        if prev_date:
            lines.append(f"စုစုပေါင်း {format_amount(daily_total)} ကျပ်\n")

        # Overall month total
        month_total = sum([amount for _,_,_,amount in expenses])
        lines.append(f"\nလစုစုပေါင်း: {format_amount(month_total)} ကျပ်\n")

        with open(filename,"w",encoding="utf-8") as f:
            f.writelines(lines)

        messagebox.showinfo("Exported", f"{filename} သို့ export လုပ်ပြီးပါပြီ")

# ---------------- Main ----------------
if __name__=="__main__":
    db = Database()
    root = tk.Tk()
    LoginWindow(root, db)
    root.mainloop()
